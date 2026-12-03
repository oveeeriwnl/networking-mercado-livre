"""Rede privada do desafio em namespaces Linux no WSL. Requer root."""
import argparse
import fcntl
import ipaddress
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

from dataplane import persist

ROOT = Path.home() / ".local/state/ml-netconf"
HERE = Path(__file__).resolve().parent
NODES = {"s1": "198.18.68.2", "s2": "198.18.68.3"}
SPACES = ("mlnc-s1", "mlnc-s2", "mlnc-a", "mlnc-b")
BR = "mlnc-m"
PREFIXES = tuple(map(ipaddress.ip_network, ("198.18.68.0/29", "198.18.69.0/30")))
PS = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
LABEL = "ml-candidato/netconf/v1"
OWNER = ROOT / "resources.json"


def command(*parts, quiet=False):
    return subprocess.run(parts, text=True, capture_output=True, check=True, timeout=30).stdout.strip()


def exists_link(name):
    return (Path("/sys/class/net") / name).exists()


def overlap(raw, origin):
    if raw == "default":
        return
    prefix = ipaddress.ip_network(raw, strict=False)
    if prefix.version == 4 and prefix.prefixlen and any(prefix.overlaps(n) for n in PREFIXES):
        raise ValueError(f"prefixo em uso por {origin}: {prefix}")


def stale_record():
    """Um registro privado pode sobreviver ao reboot; objetos do host jamais são reclamados."""
    if not OWNER.is_file():
        return False
    state = json.loads(OWNER.read_text())
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    if state.get("boot_id") and state["boot_id"] != boot:
        return True
    for node, pid in state.get("pids", {}).items():
        proc = Path(f"/proc/{pid}/cmdline")
        try:
            args = proc.read_bytes().rstrip(b"\x00").split(b"\x00")
        except FileNotFoundError:
            continue
        if args[-3:] == [str(HERE / "server.py").encode(), node.encode(), str(ROOT).encode()]:
            return False
    return (not any((Path("/run/netns") / n).exists() for n in SPACES)
            and not any(exists_link(n) for n in (BR, "mlnc-m1", "mlnc-m2")))


def retire_record():
    dest = ROOT / f"resources.stale.{time.time_ns()}.json"
    OWNER.rename(dest)
    print("Registro anterior arquivado no estado privado.", flush=True)


def preflight():
    if os.getuid() != 0 or "microsoft" not in os.uname().release.lower():
        raise ValueError("execute como root na distribuição WSL do laboratório")
    if (OWNER.exists() and not stale_record()) or any((Path("/run/netns") / n).exists() for n in SPACES):
        raise ValueError("estado ativo/nome de namespace ocupado. Confira status.")
    if any(exists_link(n) for n in (BR, "mlnc-m1", "mlnc-m2")):
        raise ValueError("nome de link reservado já utilizado")
    for row in json.loads(command("ip", "-j", "-4", "route", "show", "table", "all")):
        overlap(row.get("dst", "default"), "WSL")
    for row in command(PS, "-NoProfile", "-Command", "Get-NetRoute -AddressFamily IPv4 | Select-Object -ExpandProperty DestinationPrefix").splitlines():
        overlap(row.strip(), "Windows")
    ids = command("docker", "--host", "unix:///var/run/docker.sock", "network", "ls", "-q").splitlines()
    for net in json.loads(command("docker", "--host", "unix:///var/run/docker.sock", "network", "inspect", *ids)):
        for cfg in net["IPAM"].get("Config") or []:
            if cfg.get("Subnet"):
                overlap(cfg["Subnet"], "Docker")
    if command("ss", "-H", "-lnt", "sport = :830"):
        raise ValueError("já existe listener TCP/830 na distribuição")
    for utility in ("ip", "bridge", "ssh-keygen", "unshare", "ping"):
        if shutil.which(utility) is None:
            raise ValueError(f"utilitário ausente: {utility}")
    import paramiko
    print(f"Pré-validação aprovada. Paramiko {paramiko.__version__}.", flush=True)


def key(path, algorithm):
    if not path.exists():
        bits = "256" if algorithm == "ecdsa" else "3072"
        command("ssh-keygen", "-q", "-t", algorithm, "-b", bits, "-m", "PEM", "-N", "", "-f", str(path))
    if path.is_symlink() or path.stat().st_mode & 0o077:
        raise ValueError("chave privada com permissões inesperadas")
    public = command("ssh-keygen", "-y", "-f", str(path))
    path.with_suffix(".pub").write_text(public + "\n")
    return public


def credentials():
    key(ROOT / "client.pem", "rsa")
    inventory = []
    known = []
    for index, (node, ip) in enumerate(NODES.items(), 1):
        folder = ROOT / node
        folder.mkdir(mode=0o700, exist_ok=True)
        pub = key(folder / "host-ecdsa.pem", "ecdsa")
        inventory.append({"name": node, "ip": ip, "port": 830, "username": "mlops",
                          "key_path": str(ROOT / "client.pem"), "hostkey": pub,
                          "serial": f"ML-LNX-{index:03}",
                          "peers": {"swp2": {"ip": NODES["s2" if node == "s1" else "s1"],
                                             "interface": "swp2"}}})
        known.append(f"[{ip}]:830 {pub}")
    persist(ROOT / "targets.json", inventory)
    (ROOT / "known_hosts").write_text("\n".join(known) + "\n")


def current_netns_inode(name):
    return (Path("/run/netns") / name).stat().st_ino


def make_net(state):
    for ns in SPACES:
        command("ip", "netns", "add", ns)
        state["namespaces"][ns] = current_netns_inode(ns)
        persist(OWNER, state)
        command("ip", "-n", ns, "link", "set", "lo", "up")
    command("ip", "link", "add", BR, "type", "bridge")
    command("ip", "link", "set", BR, "alias", LABEL)
    state["bridge"] = int((Path("/sys/class/net") / BR / "ifindex").read_text())
    persist(OWNER, state)
    command("ip", "address", "add", "198.18.68.1/29", "dev", BR)
    command("ip", "link", "set", BR, "up")
    for index, (node, ip) in enumerate(NODES.items(), 1):
        sw = "mlnc-" + node
        host = "mlnc-" + ("a" if index == 1 else "b")
        peer = f"mlnc-m{index}"
        command("ip", "link", "add", peer, "type", "veth", "peer", "name", "mgmt0", "netns", sw)
        command("ip", "link", "set", peer, "master", BR)
        command("ip", "link", "set", peer, "up")
        command("ip", "-n", sw, "addr", "add", ip + "/29", "dev", "mgmt0")
        command("ip", "-n", sw, "link", "set", "mgmt0", "up")
        command("ip", "-n", sw, "link", "add", "br0", "type", "bridge",
                "vlan_filtering", "1", "vlan_default_pvid", "0")
        command("ip", "-n", sw, "link", "set", "br0", "up")
        command("ip", "-n", sw, "link", "add", "swp1", "type", "veth", "peer", "name", "eth1", "netns", host)
        command("ip", "-n", host, "addr", "add", f"198.18.69.{index}/30", "dev", "eth1")
        command("ip", "-n", host, "link", "set", "eth1", "up")
    command("ip", "-n", "mlnc-s1", "link", "add", "swp2", "type", "veth",
            "peer", "name", "swp2", "netns", "mlnc-s2")
    for sw in SPACES[:2]:
        for port in ("swp1", "swp2"):
            command("ip", "-n", sw, "link", "set", port, "master", "br0")


def check_resources(state):
    for ns, inode in state["namespaces"].items():
        if ns not in SPACES or current_netns_inode(ns) != inode:
            raise ValueError("namespace de outra instância")
        pids = set(command("ip", "netns", "pids", ns).split())
        approved = set(str(p) for p in state["pids"].values())
        if pids - approved:
            raise ValueError(f"processo não gerenciado em {ns}. Confirme sua conclusão.")
    if state.get("bridge"):
        path = Path("/sys/class/net") / BR
        if int((path / "ifindex").read_text()) != state["bridge"] or (path / "ifalias").read_text().strip() != LABEL:
            raise ValueError("bridge de outra instância")
        if any("198.18.68.1:" in line for line in command("ss", "-H", "-lnt").splitlines()):
            raise ValueError("listener local depende do IP da bridge, encerre o relay do lab antes de parar")
        if {p.name for p in (path / "brif").iterdir()} - {"mlnc-m1", "mlnc-m2"}:
            raise ValueError("bridge com participante externo")


def down(state):
    check_resources(state)
    for node, pid in state["pids"].items():
        proc = Path(f"/proc/{pid}")
        if proc.exists():
            expected = [str(HERE / "server.py").encode(), node.encode(), str(ROOT).encode()]
            argv = (proc / "cmdline").read_bytes().rstrip(b"\x00").split(b"\x00")
            if (argv[-3:] != expected or
                    (proc / "ns/net").stat().st_ino != state["namespaces"]["mlnc-" + node]):
                raise ValueError("PID reaproveitado, parada interrompida")
            os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + 8
    while True:
        live = []
        for pid in state["pids"].values():
            try:
                status = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
                if status not in ("Z", "X"):
                    live.append(pid)
            except FileNotFoundError:
                pass
        if not live:
            break
        if time.monotonic() > deadline:
            raise ValueError("agente ainda ativo após SIGTERM. Registro preservado.")
        time.sleep(0.1)
    for ns in reversed(list(state["namespaces"])):
        command("ip", "netns", "del", ns)
        del state["namespaces"][ns]
        persist(OWNER, state)
    if state.get("bridge"):
        command("ip", "link", "del", BR)
    # O kernel pode liberar brevemente depois do último close os pares veth dos namespaces.
    for _ in range(40):
        if not any(exists_link(n) for n in ("mlnc-m1", "mlnc-m2")):
            break
        time.sleep(0.1)
    OWNER.unlink()


def up():
    preflight()
    credentials()
    if stale_record():
        retire_record()
    state = {"boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
             "namespaces": {}, "pids": {}}
    persist(OWNER, state)
    try:
        make_net(state)
        for node in NODES:
            log = ROOT / node / "agent.log"
            with log.open("ab") as out:
                p = subprocess.Popen(["ip", "netns", "exec", "mlnc-" + node, "unshare", "--uts",
                                      sys.executable, "-B", str(HERE / "server.py"), node, str(ROOT)],
                                     stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                     start_new_session=True)
            state["pids"][node] = p.pid
            persist(OWNER, state)
        for node in NODES:
            for _ in range(50):
                if command("ip", "netns", "exec", "mlnc-" + node, "ss", "-H", "-lnt", "sport = :830"):
                    break
                if not Path(f"/proc/{state['pids'][node]}").exists():
                    raise RuntimeError(f"agente {node} encerrou. Consulte seu agent.log privado.")
                time.sleep(0.2)
            else:
                raise RuntimeError(f"agente {node} sem listener. Consulte seu agent.log privado.")
    except Exception:
        down(state)
        raise
    print("Dois listeners NETCONF ativos. Inventário privado:", ROOT / "targets.json", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("preflight", "up", "status", "down"))
    action = parser.parse_args().action
    os.umask(0o077)
    if action == "preflight":
        preflight()
        return
    if action == "status":
        if not OWNER.is_file() or stale_record():
            print("Nenhuma instância registrada.")
            return
        state = json.loads(OWNER.read_text())
        for node in NODES:
            ns = "mlnc-" + node
            if state["namespaces"].get(ns) != current_netns_inode(ns):
                raise ValueError("namespace divergente")
            print(node, command("ip", "netns", "exec", ns, "ss", "-H", "-lnt", "sport = :830"))
        return
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    if ROOT.is_symlink() or ROOT.stat().st_uid != os.getuid() or ROOT.stat().st_mode & 0o077:
        raise ValueError("diretório de estado privado inválido")
    with (ROOT / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if action == "up":
            up()
        elif OWNER.exists():
            if stale_record():
                retire_record()
                return
            down(json.loads(OWNER.read_text()))
            print("Recursos do lab removidos. Startup e chaves preservados.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(f"falha no utilitário {exc.cmd[0]}: {exc.stderr.strip()[:240]}")
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(str(exc))
