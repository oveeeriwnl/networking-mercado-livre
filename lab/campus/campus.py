"""Bootstrap local do campus IOL no WSL. show e check funcionam sem Docker."""
import argparse
from contextlib import contextmanager
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile

if __package__:
    from .gns3 import campus_design
else:
    from gns3 import campus_design

HERE = Path(__file__).resolve().parent
STATE = Path(os.environ.get("CAMPUS_STATE_DIR", Path.home() / ".local/state/ml-campus"))
RT = STATE / "runtime"
TOPO = RT / "campus.clab.yml"
CLAB = "ghcr.io/srl-labs/clab:0.79.0"
DOCKER = ("docker", "--host", "unix:///var/run/docker.sock")
WINPS = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
PARTS = {"core-01": "core", "access-01": "access", "access-02": "access", "r1": "router"}


def ensure(test, message):
    if not test:
        raise ValueError(message)


def run(*args):
    return subprocess.check_output(args, text=True, timeout=45, stdin=subprocess.DEVNULL).strip()


def connect_images():
    return {role: os.environ.get(env, default) for role, env, default in [
        ("switch", "CAMPUS_IOL_L2", "vrnetlab/cisco_iol:L2-17.12.01"),
        ("router", "CAMPUS_IOL_L3", "vrnetlab/cisco_iol:17.12.01")]}


def read(gns3_enabled=True):
    s = json.loads((HERE / "scenario.json").read_text(encoding="utf-8"))
    ensure(s["name"] == "ml-campus" and s["mgmt"]["network"] == "ml-campus-mgmt", "nome de lab ou bridge fora do escopo")
    gns3 = os.environ.get("CAMPUS_GNS3_PROFILE") if gns3_enabled else None
    if gns3_enabled and gns3 is None and any(k.startswith("CAMPUS_GNS3_") for k in os.environ):
        raise ValueError("Informe CAMPUS_GNS3_PROFILE para selecionar o cenário GNS3.")
    if gns3 is not None:
        s = campus_design(s, gns3)
    nodes = {n["id"]:n for n in s["nodes"]}
    ensure(len(s["nodes"]) == 4 and {k:n["role"] for k,n in nodes.items()} == PARTS, "papéis/IDs inválidos")
    mgmt = ipaddress.ip_network(s["mgmt"]["subnet"])
    trans = ipaddress.ip_network(s["transit"]["subnet"])
    lo = ipaddress.ip_interface(s["loopback"]["prefix"])
    ensure(mgmt.is_private and not mgmt.overlaps(trans) and lo.network.prefixlen == 32 and
           str(lo.ip) == s["loopback"]["address"] and s["loopback"]["node"] == "r1" and
           lo.ip not in trans and lo.ip not in mgmt, "prefixos inválidos")
    vids = {int(x) for x in s["vlans"]}
    transit = s["transit"]["vlan"]
    ensure(vids == {10,20,50} and 2 <= transit <= 1001 and transit not in vids, "VLANs inválidas")
    fields = [("ip", mgmt), ("transit_ip", trans)]
    if gns3 is None:
        fields.append(("mgmt_ipv6", ipaddress.ip_network(s["mgmt"]["ipv6_subnet"])))
    for field, subnet in fields:
        ips = [ipaddress.ip_address(n[field]) for n in nodes.values()]
        ensure(len(set(ips)) == 4 and all(i in subnet and i not in (subnet.network_address,subnet.broadcast_address) for i in ips), "endereços inválidos")
    ports, peers = set(), set()
    for n in nodes.values():
        if gns3 is not None:
            continue  # O gerador GNS3 já validou as portas e resolve o perfil dos quatro IDs.
        ensure(n["kind"] == "cisco_iol" and n["mgmt_interface"] == "Ethernet0/0" and n["port"] == 22, "perfil de gerência inválido")
        ensure(n["type"].lower() == ("iol" if n["role"] == "router" else "l2"), "tipo IOL incorreto")
    for link in s["links"]:
        a,b = link["a"],link["b"]
        ensure(a == "core-01" and b in PARTS and b != a and b not in peers,"enlace duplicado/inválido")
        peers.add(b)
        ensure(set(link["allowed_vlans"]) == ({transit} if b == "r1" else vids | {transit}), "VLANs do enlace incompatíveis")
        for side in ("a","b"):
            dev, p = link[side], link[side + "_port"]
            if gns3 is None:
                ensure(re.fullmatch(r"Ethernet(?:0/[1-3]|[1-9]/[0-3])", p), "porta inválida ou de gerência")
            ensure(p != nodes[dev]["mgmt_interface"] and (dev,p) not in ports, "porta de gerência ou repetida")
            ports.add((dev,p))
    ensure(peers == {"access-01","access-02","r1"}, "grafo incompleto")
    return s


def topology(s, images):
    nodes = {n["id"]: {"kind": n["kind"], "type": n["type"],
             "image": images["router" if n["role"]=="router" else "switch"],
             "startup-config": f"input/{n['id']}.cfg","mgmt-ipv4": n["ip"],"mgmt-ipv6":n["mgmt_ipv6"]}
             for n in s["nodes"]}
    links = [{"endpoints":[f"{l['a']}:{l['a_port']}",f"{l['b']}:{l['b_port']}"]} for l in s["links"]]
    return {"name":s["name"],"mgmt":{"network":s["mgmt"]["network"],"ipv4-subnet":s["mgmt"]["subnet"],
            "ipv6-subnet":s["mgmt"]["ipv6_subnet"],"external-access":False,
            "driver-opts":{"com.docker.network.bridge.enable_ip_masquerade":"false"}},"topology":{"defaults":{"image-pull-policy":"Never",
            "restart-policy":"no"},"nodes":nodes,"links":links}}


def bootstrap(s, node_id, password):
    idx = {n["id"]:n for n in s["nodes"]}
    n, router = idx[node_id], idx["r1"]
    l2 = n["role"] != "router"
    m, v, lo = s["mgmt"], s["transit"], s["loopback"]
    mgmask = ipaddress.ip_network(m["subnet"]).netmask
    mask = ipaddress.ip_network(v["subnet"]).netmask
    transit = v["vlan"]
    prefix4 = ipaddress.ip_network(m["subnet"])
    bound4 = f"{prefix4.network_address} {prefix4.hostmask}"
    gns3 = s.get("runtime") == "gns3"
    cfg = [f"hostname {n['name']}", "no aaa new-model", "no ip domain lookup"]
    if gns3:
        cfg += ["ip domain-name campus.lab", f"username mlops privilege 15 secret {password}", "ip routing",
                f"ip vrf {m['vrf']}", " rd 65000:99", "exit",
                "ip access-list standard CAMPUS-VTY", f" permit {bound4}", "exit"]
        if l2:
            cfg += ["vtp mode transparent", f"vlan {m['vlan']}", " name CAMPUS_GERENCIA", "exit"]
        cfg.append(f"interface {n['mgmt_interface']}")
        if l2:
            cfg += [" switchport", " switchport mode access", f" switchport access vlan {m['vlan']}",
                    " no shutdown", "exit", f"interface Vlan{m['vlan']}"]
        cfg += [f" ip vrf forwarding {m['vrf']}", f" ip address {n['ip']} {mgmask}", " no shutdown", "exit"]
    else:
        cfg += ["ip domain name campus.lab", f"username mlops privilege 15 algorithm-type scrypt secret {password}",
                "ip routing", f"vrf definition {m['vrf']}", " address-family ipv4", " exit-address-family",
                " address-family ipv6", " exit-address-family", "exit", "ip access-list extended CAMPUS-MGMT4",
                f" permit ip {bound4} {bound4}", " deny ip any any", "exit", "ipv6 access-list CAMPUS-MGMT6",
                f" permit ipv6 {m['ipv6_subnet']} {m['ipv6_subnet']}", " permit icmp any any nd-ns",
                " permit icmp any any nd-na", " deny ipv6 any any", "exit", f"interface {n['mgmt_interface']}"]
        if l2:
            cfg.append(" no switchport")
        cfg += [f" vrf forwarding {m['vrf']}", f" ip address {n['ip']} {mgmask}",
                f" ipv6 address {n['mgmt_ipv6']}/{ipaddress.ip_network(m['ipv6_subnet']).prefixlen}",
                " ip access-group CAMPUS-MGMT4 in", " ip access-group CAMPUS-MGMT4 out",
                " ipv6 traffic-filter CAMPUS-MGMT6 in", " ipv6 traffic-filter CAMPUS-MGMT6 out", " no shutdown", "exit"]
    if l2:
        if not gns3:
            cfg.append("vtp mode transparent")
        cfg += [f"vlan {transit}", f" name {v['name']}","exit",
                f"interface Vlan{transit}", f" ip address {n['transit_ip']} {mask}", " no shutdown","exit",
                f"ip route {lo['address']} 255.255.255.255 {router['transit_ip']}"]
    else:
        cfg += [f"interface {lo['interface']}", f" ip address {lo['address']} 255.255.255.255","exit"]
    for link in s["links"]:
        if node_id not in (link["a"], link["b"]):
            continue
        local, other = ("a","b") if node_id == link["a"] else ("b","a")
        port = link[local + "_port"]
        cfg += [f"interface {port}", f" description Para {idx[link[other]]['name']} {link[other+'_port']}"]
        if l2:
            permit = ",".join(map(str,link["allowed_vlans"]))
            cfg.append(" switchport")
            if s.get("trunk_encapsulation") != "fixed":
                cfg.append(" switchport trunk encapsulation dot1q")
            cfg += [" switchport mode trunk",
                    f" switchport trunk allowed vlan {permit}", " switchport nonegotiate"," no shutdown","exit"]
        else:
            cfg += [" no ip address"," no shutdown","exit", f"interface {port}.{transit}",f" encapsulation dot1Q {transit}",
                    f" ip address {n['transit_ip']} {mask}","exit"]
    cfg += ["ip ssh version 2","crypto key generate rsa general-keys label CAMPUS-SSH modulus 2048",
            "ip ssh rsa keypair-name CAMPUS-SSH"]
    for lines in ("0 4", "5 15"):
        cfg.append(f"line vty {lines}")
        if gns3:
            cfg.append(" access-class CAMPUS-VTY in vrf-also")
        cfg += [" login local", " transport input ssh", "exit"]
    cfg.append("end")
    return "\n".join(cfg) + "\n"


def docker(*args):
    return run(*DOCKER,*args)


def preflight(s, images):
    ensure(sys.platform == "linux" and Path("/var/run/docker.sock").is_socket(), "use o Docker Engine local em JuniperLab")
    ensure("desktop" not in docker("info","--format","{{.OperatingSystem}} {{.Name}}").lower(),"engine incorreto")
    prefix = [ipaddress.ip_network(p) for p in (s["mgmt"]["subnet"],s["mgmt"]["ipv6_subnet"],s["transit"]["subnet"],s["loopback"]["prefix"])]
    def check(net, who):
        if net in (None, "", "default"):
            return
        n=ipaddress.ip_network(net,strict=False)
        ensure(not n.prefixlen or not any(p.version == n.version and p.overlaps(n) for p in prefix), f"prefixo ocupado por {who}: {n}")
    for family in ("-4","-6"):
        for row in json.loads(run("ip","-j",family,"route","show","table","all")):
            check(row.get("dst"), "WSL")
    for line in run(WINPS,"-NoProfile","-NonInteractive","-Command","$ErrorActionPreference='Stop'; Get-NetRoute | Select-Object -ExpandProperty DestinationPrefix").splitlines():
        check(line.strip(), "Windows")
    for net in json.loads(docker("network","inspect",*docker("network","ls","-q").splitlines())):
        ensure(net["Name"] != s["mgmt"]["network"],"rede do mesmo nome já existe")
        for p in net["IPAM"].get("Config") or []:
            check(p.get("Subnet"), net["Name"])
    names = {"clab-"+s["name"]+"-"+n["id"] for n in s["nodes"]}
    ensure(not names.intersection(docker("ps","-a","--format","{{.Names}}").splitlines())
           and not docker("ps","-aq","--filter","label=containerlab="+s["name"]), "nomes/rótulos já ativos")
    ids, missing = {}, []
    for role, ref in {"executor":CLAB, **images}.items():
        ensure(re.fullmatch(r"[a-z0-9][A-Za-z0-9_./:@-]+", ref), "referência de imagem inválida")
        r = subprocess.run([*DOCKER,"image","inspect","--format","{{.Id}}",ref], text=True,capture_output=True)
        if r.returncode:
            missing.append(f"{role}={ref}")
        else:
            ids[role] = r.stdout.strip()
            print(f"{role}: {ref} {ids[role][:19]}")
    ensure(not missing, "Imagens locais ausentes: " + ", ".join(missing))
    ensure(ids["router"] != ids["switch"], "L2 e L3 precisam ser imagens distintas")
    print("Prefixos, nomes e referências locais conferidos.")
    return ids


def private():
    ensure(sys.platform == "linux" and STATE.is_absolute() and STATE == STATE.resolve()
           and not any((p/".git").exists() for p in [STATE,*STATE.parents]), "estado deve ser diretório Linux privado fora de Git")
    os.umask(0o077)
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    ensure(STATE.stat().st_uid == os.getuid() and STATE.stat().st_mode & 0o077 == 0,"confira modo 0700 e proprietário do estado")


@contextmanager
def locked():
    import fcntl
    private()
    with (STATE/".campus.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        yield


def write_inputs(directory, s):
    directory.mkdir(mode=0o700)
    for n in s["nodes"]:
        secret = secrets.token_hex(24)
        (directory/(n["id"]+".password")).write_text(secret+"\n")
        (directory/(n["id"]+".cfg")).write_text(bootstrap(s,n["id"],secret))


def prepare_console(s):
    dest = STATE/"console"
    ensure(not dest.exists(),"inputs de console já existem; preserve os arquivos existentes")
    with tempfile.TemporaryDirectory(dir=STATE) as stage:
        inputs = Path(stage)/"input"
        write_inputs(inputs,s)
        inputs.rename(dest)
    print(f"Quatro configurações privadas prontas em {dest}.")


def prepare(s, images, ids):
    design = {"schema":hashlib.sha256((HERE/"scenario.json").read_bytes()).hexdigest(),"images":ids}
    topo = json.dumps(topology(s,images),ensure_ascii=False,indent=2)+"\n" # JSON é um documento YAML válido.
    if RT.exists():
        ensure(not RT.is_symlink() and json.loads((RT/"design.json").read_text())==design and
               TOPO.read_text()==topo,"runtime anterior difere da topologia/imagens. Preserve-o antes da migração.")
        return
    with tempfile.TemporaryDirectory(dir=STATE) as staging:
        temp = Path(staging)/"runtime"
        temp.mkdir()
        write_inputs(temp/"input",s)
        (temp/"campus.clab.yml").write_text(topo)
        (temp/"design.json").write_text(json.dumps(design))
        temp.rename(RT)


def clab(action):
    subprocess.run([*DOCKER,"run","--pull=never","--rm","--privileged","--network","host","--pid","host",
                    "-v","/var/run/docker.sock:/var/run/docker.sock","-v","/var/run/netns:/var/run/netns",
                    "-v",f"{RT}:{RT}","-w",str(RT),CLAB,"containerlab",action,"-t",str(TOPO)],check=True)


def down(s):
    ensure(TOPO.is_file() and not TOPO.is_symlink(),"topologia privada do campus ausente")
    recorded = json.loads(TOPO.read_text())
    settings = recorded["topology"]["nodes"]
    ensure(recorded == topology(s,{"router":settings["r1"]["image"],"switch":settings["core-01"]["image"]}),
           "arquivo de topologia privada divergente; parada bloqueada")
    label = "label=containerlab="+s["name"]
    members = set(docker("ps","-a","--filter",label,"--format","{{.Names}}").splitlines())
    allowed = {"clab-"+s["name"]+"-"+n["id"] for n in s["nodes"]}
    clash = set(docker("ps","-a","--format","{{.Names}}").splitlines()) & allowed
    ensure(members and members <= allowed and clash == members,"conjunto de nós/proprietário ambíguo")
    for m in members:
        ensure(docker("inspect","--format",'{{index .Config.Labels "clab-topo-file"}}',m)==str(TOPO),"origem da topologia divergente")
    if s["mgmt"]["network"] in docker("network","ls","--format","{{.Name}}").splitlines():
        net = json.loads(docker("network","inspect",s["mgmt"]["network"]))[0]
        ensure(all(n["Name"] in members for n in (net.get("Containers") or {}).values()),"participante externo na rede")
    clab("destroy")


def enroll(s, node_id, console=False):
    n = next(n for n in s["nodes"] if n["id"] == node_id)
    secret = (STATE/"console" if console else RT/"input") / (node_id + ".password")
    ensure(secret.is_file() and not secret.is_symlink() and secret.stat().st_mode & 0o077 == 0,"credencial do bootstrap privado ausente")
    serial = input("Série observada no console deste nó: ").strip()
    ensure(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,79}", serial) and serial.lower() not in
           {"unknown","none","n/a","na","desconhecido","indisponivel"},"série explícita inválida")
    print("Cole apenas a Key Data hexadecimal da chave CAMPUS-SSH obtida no console local. Termine com Ctrl+D.")
    der = bytes.fromhex(sys.stdin.read(32768))
    pem = subprocess.run(["openssl","pkey","-pubin","-inform","DER","-pubout"],input=der,check=True,capture_output=True).stdout
    key = subprocess.run(["ssh-keygen","-i","-m","PKCS8","-f","/dev/stdin"],input=pem,check=True,capture_output=True).stdout.decode().strip()
    ensure(key.startswith("ssh-rsa "),"chave do console deve ser RSA")
    hostkeys = STATE / (node_id + ".known_hosts")
    entry = f"{n['ip']} {key}\n"
    manifest = STATE/"targets.json"
    for path in (manifest,hostkeys,secret):
        ensure(not path.is_symlink(), "cadastro ou credencial com link simbólico")
        if path.exists():
            ensure(path.is_file() and path.stat().st_uid == os.getuid() and path.stat().st_mode & 0o077 == 0,
                   "cadastro ou credencial fora das permissões privadas")
    targets = json.loads(manifest.read_text()) if manifest.exists() else {}
    profile = {"username":"mlops","password_file":str(secret),"known_hosts":str(hostkeys),"expected_serial":serial}
    ensure(not hostkeys.exists() or hostkeys.read_text()==entry,"pin anterior divergente: reconfirme o console")
    ensure(node_id not in targets or profile==targets[node_id],"cadastro anterior divergente: verifique a identidade")
    if not hostkeys.exists():
        with hostkeys.open("x") as out:
            out.write(entry)
    targets[node_id] = profile
    with tempfile.NamedTemporaryFile(mode="w",dir=STATE,delete=False) as out:
        json.dump(targets,out,indent=2)
    os.replace(out.name,manifest)
    subprocess.run(["ssh-keygen","-lf",str(hostkeys)],check=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("check","show","preflight","up","status","down","enroll","console-inputs"))
    parser.add_argument("node",nargs="?",choices=PARTS)
    parser.add_argument("--console",action="store_true",help="usar credencial de console-inputs ao matricular a caixa")
    args=parser.parse_args()
    ensure(not args.console or args.action == "enroll", "--console só se aplica a enroll")
    s, images = read(),connect_images()
    gns3 = s.get("runtime") == "gns3"
    if gns3:
        ensure(args.action in ("show", "check", "preflight", "console-inputs", "enroll"),
               "GNS3: este gerador só prepara a banca; inicialize o projeto pela GUI do GNS3")
        ensure(args.action != "enroll" or args.console, "GNS3: use enroll <id> --console")
    if args.action == "show":
        if args.node:
            print(bootstrap(s, args.node, "SENHA_PRIVADA_GERADA_NO_BOOTSTRAP"))
        else:
            print(json.dumps(s if gns3 else topology(s,images), indent=2))
    elif args.action == "preflight" and gns3:
        for n in s["nodes"]:
            print(f"{n['name']} [{n['platform']}] {n['mgmt_interface']} {n['ip']}:22")
        print(f"Gerência APP {s['mgmt']['app_ip']} em {s['mgmt']['subnet']}. "
              "Conferência offline do desenho; disponibilidade, rotas e IOS exigem a bancada.")
    elif args.action == "check":
        for n in s["nodes"]:
            cfg = bootstrap(s,n["id"],"EXEMPLO")
            ensure(not re.search(r"^vlan (?:10|20|50)$",cfg,re.M),"bootstrap criaria VLAN do formulário")
        print("Desenho válido: 4 nós, 3 enlaces, seis pontas distintas. Bootstrap não declara as VLANs 10/20/50.")
    elif args.action == "preflight":
        preflight(s,images)
    elif args.action == "status":
        print(docker("ps","-a","--filter","label=containerlab="+s["name"],"--format","table {{.Names}}\t{{.State}}\t{{.Image}}"))
    else:
        with locked():
            if args.action == "enroll":
                ensure(args.node,"informe o ID do nó")
                enroll(s,args.node,args.console)
            elif args.action == "console-inputs":
                prepare_console(s)
            elif args.action == "down":
                down(s)
            else:
                ids = preflight(s,images)
                prepare(s,images,ids)
                clab("deploy")


if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError,subprocess.SubprocessError,KeyError) as exc:
        sys.exit(f"Campus: {exc}")
