"""Bootstrap de console dos convidados QEMU do projeto Atlas Linux."""
import argparse
import base64
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
STATE = Path("/var/lib/atlas-gns3")
MGMT = {"APP": "198.18.68.1/29", "S1": "198.18.68.2/29", "S2": "198.18.68.3/29"}
DATA = {"A": "198.18.69.1/30", "B": "198.18.69.2/30"}
ROLES = (*MGMT, *DATA)


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def network_devices(space=None):
    command = ["ip", "-j"]
    if space:
        command.extend(["-n", space])
    return {row["ifname"] for row in json.loads(run(*command, "link", "show"))}


def write_private(path, data):
    temporary = path.with_suffix(path.suffix + ".new")
    with temporary.open("w", encoding="utf-8") as output:
        output.write(data + "\n")
        output.flush()
        os.fsync(output.fileno())
    os.replace(temporary, path)


def make_key(path, rsa):
    import paramiko
    if not path.exists():
        key = paramiko.RSAKey.generate(3072) if rsa else paramiko.ECDSAKey.generate()
        temporary = path.with_suffix(".new")
        key.write_private_key_file(str(temporary))
        os.replace(temporary, path)
    kind = paramiko.RSAKey if rsa else paramiko.ECDSAKey
    return kind.from_private_key_file(str(path))


def public_key(role):
    rsa = role == "APP"
    path = STATE / ("client-rsa.pem" if rsa else role.lower() + "/host-ecdsa.pem")
    key = make_key(path, rsa)
    return key.get_name() + " " + key.get_base64()


def normalize_public(line, rsa):
    import paramiko
    fields = line.strip().split()
    algorithm = "ssh-rsa" if rsa else "ecdsa-sha2-nistp256"
    if len(fields) < 2 or fields[0] != algorithm:
        raise ValueError("Tipo de chave pública inesperado: " + algorithm)
    data = base64.b64decode(fields[1], validate=True)
    key = (paramiko.RSAKey if rsa else paramiko.ECDSAKey)(data=data)
    if key.get_name() != algorithm or (rsa and key.get_bits() < 2048):
        raise ValueError("Chave incompatível com o perfil da bancada.")
    return key.get_name() + " " + key.get_base64()


def enroll(role, peer):
    expects_client = role in ("S1", "S2") and peer == "APP"
    if not expects_client and not (role == "APP" and peer in ("S1", "S2")):
        raise ValueError("Somente APP↔S1 e APP↔S2 podem ser matriculados.")
    name = "client.pub" if expects_client else peer.lower() + "-host.pub"
    path = STATE / name
    print(f"Cole UMA linha da chave pública de {peer} conferida no console desse nó.", file=sys.stderr)
    key = normalize_public(input(), expects_client)
    if path.exists() and path.read_text().strip() != key:
        raise ValueError("Pin anterior diferente. Confira a identidade e arquive o estado antes de uma rematrícula.")
    if role == "APP":
        other = STATE / ("s2-host.pub" if peer == "S1" else "s1-host.pub")
        if other.exists() and other.read_text().strip() == key:
            raise ValueError("Os dois switches devem ter chaves de host distintas.")
    write_private(path, key)
    if role == "APP" and all((STATE / f"s{i}-host.pub").is_file() for i in (1, 2)):
        manifest = []
        for i in (1, 2):
            sw = f"S{i}"
            manifest.append({
                "name": sw, "ip": MGMT[sw].split("/")[0], "port": 830, "username": "mlops",
                "profile": "ml-linux-switch", "serial": f"ML-LNX-{i:03}",
                "key_path": str(STATE / "client-rsa.pem"),
                "hostkey": (STATE / f"s{i}-host.pub").read_text().strip(),
            })
        write_private(STATE / "targets.json", json.dumps(manifest, indent=2))
    print("Chave pública conferida e registrada.")


def setup_switch(role):
    node = role.lower()
    ns = "mlnc-" + node
    (STATE / node).mkdir(exist_ok=True, mode=0o700)
    if not (Path("/run/netns") / ns).exists():
        run("ip", "netns", "add", ns)
    for original, target in [("eth0", "mgmt0"), ("eth1", "swp1"), ("eth2", "swp2")]:
        inside = network_devices(ns)
        if target in inside:
            continue
        if original not in inside:
            if original not in network_devices():
                raise ValueError(f"NIC {original} ausente. Confira o número de adaptadores e net.ifnames=0.")
            run("ip", "link", "set", original, "netns", ns)
        run("ip", "-n", ns, "link", "set", original, "down")
        run("ip", "-n", ns, "link", "set", original, "name", target)
    prefix = ("ip", "-n", ns)
    for name in ("lo", "mgmt0"):
        run(*prefix, "link", "set", name, "up")
    run(*prefix, "addr", "replace", MGMT[role], "dev", "mgmt0")
    if "br0" not in network_devices(ns):
        run(*prefix, "link", "add", "br0", "type", "bridge", "vlan_filtering", "1", "vlan_default_pvid", "0")
    run(*prefix, "link", "set", "br0", "up")
    for name in ("swp1", "swp2"):
        run(*prefix, "link", "set", name, "master", "br0")
    public_key(role)


def setup(role):
    if role in ("S1", "S2"):
        setup_switch(role)
    else:
        run("ip", "link", "set", "lo", "up")
        run("ip", "link", "set", "eth0", "up")
        run("ip", "addr", "replace", (MGMT | DATA)[role], "dev", "eth0")
        if role == "APP":
            (STATE / "panel").mkdir(exist_ok=True, mode=0o700)
            public_key(role)
    print(f"{role}: interfaces e estado privado preparados.")


def start(role):
    if role == "APP":
        if not (STATE / "targets.json").is_file():
            raise ValueError("Cadastre primeiro as chaves públicas dos dois switches.")
        os.environ.update(NOC_STATE_DIR=str(STATE / "panel"), NOC_MANIFEST=str(STATE / "targets.json"),
                          NOC_MGMT_CIDR="198.18.68.0/29", NOC_PORT="5000")
        os.chdir(ROOT)
        os.execv(sys.executable, [sys.executable, "-m", "noc.app"])
    if role not in ("S1", "S2") or not (STATE / "client.pub").is_file():
        raise ValueError("Matricule a chave pública da APP no switch antes de iniciar.")
    node = role.lower()
    account = STATE / "conta-netconf"
    arguments = [node, str(STATE)]
    if account.exists():
        import re
        import stat
        mode = account.lstat()
        if mode.st_uid != 0 or not stat.S_ISREG(mode.st_mode) or stat.S_IMODE(mode.st_mode) != 0o600:
            raise ValueError("Arquivo de conta do agente deve ser privado e pertencer a root.")
        name = account.read_text().strip()
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,30}", name) or name in ("admin", "root"):
            raise ValueError("Conta dedicada inválida.")
        arguments += ["--usuario", name]
    os.execvp("ip", ["ip", "netns", "exec", "mlnc-" + node, "unshare", "--uts",
                     sys.executable, str(ROOT / "lab/netconf/server.py"), *arguments])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=ROLES)
    parser.add_argument("action", nargs="?", default="setup", choices=("setup", "public", "trust", "start"))
    parser.add_argument("peer", nargs="?", choices=("APP", "S1", "S2"))
    args = parser.parse_args()
    if os.geteuid() != 0 or "atlas.role=" + args.role not in Path("/proc/cmdline").read_text().split():
        parser.error("Execute como root no console do convidado correspondente iniciado pelo projeto.")
    if (args.action == "trust") != bool(args.peer):
        parser.error("Use trust com o nome do outro nó.")
    os.umask(0o077)
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(STATE, 0o700)
    if args.action == "setup":
        setup(args.role)
    elif args.action == "trust":
        enroll(args.role, args.peer)
    elif args.action == "public":
        if args.role not in MGMT:
            parser.error("Hosts de tráfego não têm chave de gerência.")
        print(public_key(args.role))
    else:
        start(args.role)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, EOFError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
