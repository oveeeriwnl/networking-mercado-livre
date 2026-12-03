"""Provisiona uma única VM cJunosEvolved local para a demonstração. Uso no WSL."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time

IMAGE = "cjunosevolved:25.2R1.8-EVO"
NAME = "ml-netconf-junos-proof"
LABEL = "br.lab.projeto"
OWNER = "netconf-junos-prova"
STATE = Path.home() / ".local/state/ml-netconf"
PRIVATE = STATE / "junos"
MANIFEST = STATE / "junos-targets.json"
HERE = Path(__file__).resolve().parent
CLIENT = PRIVATE / "client"
PIN = PRIVATE / "hostkey"
VENV = Path.home() / ".local/share/ml-netconf/venv/bin/python"

NET = """set -eu
ip link add eth0 type veth peer name prova
ip link set eth0 up
ip link set prova up
ip addr add 192.0.2.1/30 dev eth0
ip addr add 192.0.2.2/30 dev prova
ip link add eth4 type dummy
ip link set eth4 up
exec /entrypoint.sh"""


def call(args, **opts):
    return subprocess.run(args, capture_output=True, text=True, check=True, **opts).stdout.strip()


def private(path, contents):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as stream:
        stream.write(contents)
    os.replace(stream.name, path)


def inspect():
    names = call(["docker", "ps", "-a", "--format", "{{.Names}}"]).splitlines()
    if NAME not in names:
        return None
    node = json.loads(call(["docker", "inspect", NAME]))[0]
    host = node["HostConfig"]
    if (node["Config"]["Labels"].get(LABEL) != OWNER or node["Config"]["Image"] != IMAGE
            or host["Privileged"] or host["NetworkMode"] != "none" or node["Mounts"]
            or host["PortBindings"] or host["PidMode"] == "host"):
        raise ValueError("Nome reservado por container com identidade ou isolamento diferente.")
    return node


def check_resources():
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    if len(os.sched_getaffinity(0)) < 4 or available < 10 * 1024 * 1024:
        raise ValueError("A prova precisa da reserva de quatro CPUs e 10 GiB disponíveis.")
    if not all(Path(device).is_char_device() for device in ("/dev/kvm", "/dev/net/tun")):
        raise ValueError("O WSL precisa oferecer /dev/kvm e /dev/net/tun.")
    docker_root = call(["docker", "info", "--format", "{{.DockerRootDir}}"])
    storage = os.statvfs(docker_root)
    if storage.f_bavail * storage.f_frsize < 20 * 1024**3:
        raise ValueError("A área de dados do Docker precisa de 20 GiB livres para o boot.")


def start():
    node = inspect()
    if not node or not node["State"]["Running"]:
        check_resources()
    if not node:
        call(["docker", "image", "inspect", IMAGE])
        if not CLIENT.exists():
            call(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "operador-lab", "-f", str(CLIENT)])
        pub = CLIENT.with_suffix(".pub").read_text().strip()
        config = (
            "system { host-name ML-JUNOS-PROVA; root-authentication { ssh-ed25519 \"" + pub + "\"; }\n"
            "login { user operador { uid 2001; class super-user; authentication { ssh-ed25519 \"" + pub + "\"; } } }\n"
            "services { ssh { root-login deny; } netconf { ssh; } } }\n"
            "interfaces { re0:mgmt-0 { unit 0 { family inet { address 192.0.2.1/30; } } } }\n"
        )
        src = PRIVATE / "configdisk"
        src.mkdir(mode=0o700, exist_ok=True)
        private(src / "juniper.conf", config)
        call(["docker", "create", "--pull=never", "--name", NAME, "--network", "none",
              "--label", f"{LABEL}={OWNER}", "--security-opt", "no-new-privileges=true",
              "--cap-add", "NET_ADMIN", "--cpus", "4", "--memory", "10g", "--memory-swap", "10g",
              "--pids-limit", "768", "--ulimit", "memlock=-1:-1", "--device", "/dev/kvm",
              "--device", "/dev/net/tun", "-e", "CPTX_EVOVM_EXT_INTF=eth0", "-e", "CPTX_COSIM=BT",
              "-e", "CPTX_EVOVM_CPU=4", "-e", "CPTX_EVOVM_MEM_MB=8192", "--hostname", "ml-junos-prova",
              "--entrypoint", "/bin/bash", IMAGE, "-ec", NET])
        node = inspect()
    if not node["State"]["Running"]:
        if node["State"]["Status"] == "created":
            call(["docker", "cp", str(PRIVATE / "configdisk"), f"{NAME}:/home/evo/"])
        call(["docker", "start", NAME])
    print("Instância iniciada. Aguarde o boot de Junos antes de registrar.")


def netns():
    node = inspect()
    if not node or not node["State"]["Running"]:
        raise ValueError("Instância Junos de prova desligada.")
    return node["State"]["Pid"]


def relay_id():
    file = PRIVATE / "relay.json"
    if not file.exists():
        return None
    meta = json.loads(file.read_text())
    path = Path(f"/proc/{int(meta['pid'])}")
    if not path.is_dir():
        return None
    try:
        cmd = (path / "cmdline").read_bytes().split(b"\0")
        birth = (path / "stat").read_text().split()[21]
    except FileNotFoundError:
        return None
    script = meta.get("script", str(HERE / "proxy.py"))
    if os.fsencode(script) not in cmd or birth != meta["birth"]:
        return None
    return meta


def stop_relay():
    meta = relay_id()
    if meta:
        os.kill(meta["pid"], signal.SIGTERM)
        for _ in range(30):
            if not relay_id():
                break
            time.sleep(0.1)


def install_relay(pid):
    bridge = json.loads(call(["ip", "-j", "-4", "addr", "show", "dev", "mlnc-m"]))
    if not any(a["local"] == "198.18.68.1" and a["prefixlen"] == 29 for a in bridge[0]["addr_info"]):
        raise ValueError("Inicie a topologia Linux com a gerência privada mlnc-m.")
    meta = relay_id()
    if meta and meta["netns"] == os.stat(f"/proc/{pid}/ns/net").st_ino:
        if "script" not in meta:
            meta["script"] = str(HERE / "proxy.py")
            private(PRIVATE / "relay.json", json.dumps(meta))
        return
    stop_relay()
    with (PRIVATE / "relay.log").open("ab") as log:
        proc = subprocess.Popen(["/usr/bin/python3", "-B", str(HERE / "proxy.py"), str(pid)],
                                start_new_session=True, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
    time.sleep(0.3)
    if proc.poll() is not None:
        raise ValueError("Relay indisponível. Veja o arquivo privado junos/relay.log.")
    private(PRIVATE / "relay.json", json.dumps({"pid": proc.pid, "script": str(HERE / "proxy.py"),
            "birth":Path(f"/proc/{proc.pid}/stat").read_text().split()[21], "netns": os.stat(f"/proc/{pid}/ns/net").st_ino}))


def scan(prefix, address, port):
    output = call(prefix + ["ssh-keyscan", "-T", "4", "-p", str(port), "-t", "ed25519", address])
    keys = [l.split()[2] for l in output.splitlines() if " ssh-ed25519 " in l]
    if len(keys) != 1:
        raise ValueError("O servidor SSH ainda não forneceu a chave Ed25519.")
    return keys[0]


def register():
    pid = netns()
    prefix = ["nsenter", "-t", str(pid), "-n"]
    hostkey = scan(prefix, "192.0.2.1", 830)
    if scan(prefix, "176.1.1.1", 22) != hostkey:
        raise ValueError("Chaves divergentes nas duas interfaces privadas do guest.")
    if PIN.exists() and PIN.read_text().strip() != hostkey:
        raise ValueError("A chave do servidor mudou. Confira a identidade na console da instância.")
    if not PIN.exists():
        private(PIN, hostkey + "\n")
    install_relay(pid)
    # A leitura usa o mesmo endpoint e pin que o painel vai usar.
    op = [str(VENV), "-B", str(HERE / "prova.py"), "identidade"]
    identity = json.loads(call(op))
    profile = [{"profile":"junos-ptx-lab", "name":"PTX Junos", "serial":identity["serial"],
                "ip":"198.18.68.1", "port":1830, "username":"operador",
                "key_path":str(CLIENT), "hostkey":"ssh-ed25519 " + hostkey}]
    private(MANIFEST, json.dumps(profile, ensure_ascii=False, indent=2) + "\n")
    print("Registrado em", MANIFEST, "via 198.18.68.1:1830.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("acao", choices=("iniciar", "registrar", "status", "encerrar"))
    action = parser.parse_args().acao
    os.umask(0o077)
    for directory in (STATE, PRIVATE):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        st = directory.lstat()
        if directory.is_symlink() or st.st_uid != os.geteuid() or st.st_mode & 0o077:
            raise ValueError("O estado do painel deve ser privado e pertencer ao operador.")
    with (PRIVATE / "operacao.lock").open("a") as guard:
        fcntl.flock(guard.fileno(), fcntl.LOCK_EX)
        if action == "iniciar":
            start()
        elif action == "registrar":
            register()
        elif action == "status":
            node = inspect()
            print("Container:", node["State"]["Status"] if node else "ausente", "Relay ativo:", bool(relay_id()))
        else:
            stop_relay()
            if MANIFEST.exists():
                MANIFEST.unlink()
            node = inspect()
            if node and node["State"]["Running"]:
                call(["docker", "stop", "-t", "120", NAME])
            print("Prova desligada. A identidade privada e o disco da VM foram preservados.")


if __name__ == "__main__":
    main()
