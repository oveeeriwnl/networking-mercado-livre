#!/usr/bin/env python3
"""Ensaio IKEv2/ESP em quatro namespaces Docker locais. Executar como root no WSL."""
import os
import platform
import re
import secrets
import select
import shutil
import signal
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
TAG = "ml-ike-lab"
WAN_A, WAN_B = "192.0.2.1", "192.0.2.2"
HOST_A, HOST_B = "10.10.10.10", "10.20.20.10"
LAN_A, LAN_B = "10.10.10.0/24", "10.20.20.0/24"


def run(*args, data=None, check=True, timeout=30):
    proc = subprocess.run(args, input=data, capture_output=True, text=True, timeout=timeout)
    if check and proc.returncode:
        # A PSK trafega apenas em stdin. Nunca registrar stdin, logs ou a configuração gerada.
        detail = (proc.stderr or proc.stdout).strip()[:1800] if data is None else "entrada privada"
        raise RuntimeError(f"Falha em {' '.join(args)} (rc={proc.returncode}): {detail}")
    return proc


class Node:
    def __init__(self, role, impl, cleanup, token):
        self.name = f"ml-ike-{token}-{role}"
        options = ["--network", "none", "--cap-add", "NET_ADMIN", "--log-driver", "none",
                   "--tmpfs", "/run:mode=0755", "--tmpfs", "/tmp:mode=1777",
                   "--label", f"ml.ike.run={token}"]
        if role in ("gw-a", "gw-b"):
            for setting in ("ip_forward=1", "conf.all.rp_filter=0", "conf.default.rp_filter=0"):
                options += ["--sysctl", "net.ipv4." + setting]
        if impl == "libreswan":
            options += ["--tmpfs", "/var/lib/ipsec/nss:mode=0700"]
        cid = run("docker", "create", "--name", self.name, *options, f"{TAG}:{impl}").stdout.strip()
        if not re.fullmatch(r"[0-9a-f]{64}", cid):
            raise RuntimeError("O Docker não retornou o ID integral do container criado.")
        cleanup.callback(run, "docker", "rm", "-f", cid)
        run("docker", "start", cid)
        self.pid = run("docker", "inspect", "-f", "{{.State.Pid}}", cid).stdout.strip()
        self.netns = self.cmd("readlink", "/proc/self/ns/net").stdout.strip()
        if (not self.pid.isdecimal() or self.netns == os.readlink("/proc/self/ns/net") or
                self.netns != os.readlink(f"/proc/{self.pid}/ns/net")):
            raise RuntimeError("Docker deve usar um daemon local, com namespace dedicado para cada alvo.")

    def cmd(self, *args, **kwargs):
        return run("docker", "exec", "-i", self.name, *args, **kwargs)

    def net(self, *args, **kwargs):
        # Entra somente na rede criada para este nó. Necessário para sysctl de interface.
        return run("nsenter", "-t", self.pid, "-n", *args, **kwargs)

    def private(self, name, body):
        self.cmd("sh", "-ec", 'umask 077; cat > "/run/ml/$1"', "ml", name, data=body)

    def daemon(self, command):
        run("docker", "exec", "-d", self.name, "sh", "-ec", command)

    def ready(self, *cmd):
        for _ in range(50):
            if self.cmd(*cmd, check=False).returncode == 0:
                return
            time.sleep(0.15)
        # Só mensagens de inicialização do daemon. O nível de log exclui material criptográfico.
        out = self.cmd("tail", "-n", "12", "/run/ml/start.log", check=False).stdout
        raise RuntimeError(f"{self.name}: daemon indisponível. {out}")


def wire(a, a_dev, a_ip, b, b_dev, b_ip):
    # O veth e seu par são criados já nos namespaces finais.
    run("ip", "link", "add", "name", a_dev, "netns", a.pid,
        "type", "veth", "peer", "name", b_dev, "netns", b.pid)
    for node, dev, addr in ((a, a_dev, a_ip), (b, b_dev, b_ip)):
        node.net("ip", "address", "add", addr, "dev", dev)
        node.net("ip", "link", "set", dev, "up")


def configure(gw_a, gw_b, host_a, host_b):
    wire(gw_a, "wan", WAN_A + "/30", gw_b, "wan", WAN_B + "/30")
    wire(gw_a, "lan", "10.10.10.1/24", host_a, "lan", HOST_A + "/24")
    wire(gw_b, "lan", "10.20.20.1/24", host_b, "lan", HOST_B + "/24")
    for host, gw in ((host_a, "10.10.10.1"), (host_b, "10.20.20.1")):
        host.net("ip", "route", "add", "default", "via", gw)
    for node, local, remote, inner, lan in (
        (gw_a, WAN_A, WAN_B, "169.255.1.1/30", LAN_B),
        (gw_b, WAN_B, WAN_A, "169.255.1.2/30", LAN_A),
    ):
        if node.net("ip", "route", "show", "default").stdout.strip():
            raise RuntimeError("Gateway do ensaio tem rota default inesperada.")
        node.net("ip", "tunnel", "add", "mltun", "local", local, "remote", remote, "mode", "vti", "key", "42")
        node.net("sysctl", "-qw", "net.ipv4.conf.mltun.disable_policy=1")
        node.net("ip", "addr", "add", inner, "dev", "mltun")
        node.net("ip", "link", "set", "mltun", "up")
        node.net("ip", "route", "add", lan, "dev", "mltun")
        node.cmd("mkdir", "-m", "700", "/run/ml")
        print(f"{local} túnel {inner} | {node.net('ip', 'route', 'show', lan).stdout.strip()}")


def start_ike(a, b):
    key = secrets.token_hex(32)
    a.private("strong.secrets", 'secrets {\n ike-lab {\n  id-a = 192.0.2.1\n  id-b = 192.0.2.2\n'
              f'  secret = "{key}"\n }}\n}}\n')
    b.private("libre.secrets", f'{WAN_A} {WAN_B} : PSK "{key}"\n')
    a.private("swanctl.conf", (BASE / "swanctl.conf").read_text())
    a.private("charon.conf", "include /etc/strongswan.conf\ncharon {\n install_routes = no\n}\n")
    b.private("peer.conf", (BASE / "libreswan.conf").read_text())
    b.cmd("ipsec", "checkconfig", "--config", "/run/ml/peer.conf")
    b.cmd("ipsec", "initnss")
    b.daemon("umask 077; exec ipsec pluto --config /run/ml/peer.conf --nofork --stderrlog "
             "--log-no-audit --nhelpers 1 --secretsfile /run/ml/libre.secrets > /run/ml/start.log 2>&1")
    b.ready("ipsec", "briefstatus")
    b.cmd("ipsec", "addconn", "--config", "/run/ml/peer.conf", "ml-lans")
    b.cmd("ipsec", "listen")
    a.daemon("umask 077; export STRONGSWAN_CONF=/run/ml/charon.conf; "
             "exec /usr/lib/strongswan/charon > /run/ml/start.log 2>&1")
    a.ready("swanctl", "--stats")
    a.cmd("swanctl", "--load-all", "--file", "/run/ml/swanctl.conf")
    a.cmd("swanctl", "--initiate", "--child", "lans", "--timeout", "12")
    # Cada daemon oferece uma visão independente da sessão.
    sa = a.cmd("swanctl", "--list-sas").stdout
    if not all(v in sa for v in ("ESTABLISHED", "IKEv2", "INSTALLED", "TUNNEL", LAN_A, LAN_B)):
        raise RuntimeError("IKE, Child SA ou seletores esperados ausentes em swanctl --list-sas.")
    print("strongSwan | swanctl --list-sas\n" + sa.strip())
    traffic = b.cmd("ipsec", "trafficstatus").stdout.strip()
    if "ml-lans" not in traffic or "ESP" not in traffic:
        raise RuntimeError("A Child SA de ml-lans está ausente no trafficstatus de Libreswan.")
    print("Libreswan | ipsec trafficstatus\n" + traffic)


def probe(node, destination, count, expected):
    result = node.cmd("ping", "-n", "-c", str(count), "-i", "0.2", "-W", "1", destination, check=False)
    match = re.search(r"(\d+) packets transmitted, (\d+) received", result.stdout)
    if not match or int(match[1]) != count or int(match[2]) != expected:
        raise RuntimeError("Sonda ICMP fora do esperado: " + result.stdout.strip())
    print(f"ICMP {node.name.rsplit('-', 1)[-1]} → {destination}: {match[0]}")


def counters(node):
    # nokeys impede acesso ao material de cifragem até na saída transitória.
    data = node.cmd("ip", "-s", "xfrm", "state", "list", "nokeys").stdout
    counts = {}
    for entry in re.split(r"(?=^src )", data, flags=re.M):
        dest = re.match(r"src ([\d.]+) dst ([\d.]+)", entry)
        stat = re.search(r"lifetime current:\s*(\d+)\(bytes\),\s*(\d+)\(packets\)", entry)
        spi = re.search(r"proto esp spi (0x[0-9a-f]+)", entry)
        if dest and stat and spi and {dest[1], dest[2]} == {WAN_A, WAN_B}:
            counts[dest[1]] = int(stat[2])
    if set(counts) != {WAN_A, WAN_B}:
        raise RuntimeError("Não foi possível ler os dois contadores ESP sem chaves.")
    return counts


def snapshot(a, b):
    a_counts, b_counts = counters(a), counters(b)
    return (a_counts[WAN_A], b_counts[WAN_A], b_counts[WAN_B], a_counts[WAN_B])


@contextmanager
def capture(node, dev, expression, count):
    # O filtro e o número de pacotes são fixos. Não se produz arquivo pcap nem hex dump.
    cmd = ["docker", "exec", node.name, "timeout", "10", "tcpdump", "-p", "-n", "-l", "-v", "-i",
           dev, "-c", str(count), expression]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        if not select.select([proc.stderr], [], [], 5)[0]:
            raise RuntimeError("tcpdump não ficou pronto.")
        first = proc.stderr.readline()
        if "listening on" not in first:
            raise RuntimeError("Não foi possível iniciar captura no namespace: " + first.strip())
        yield proc
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=4)


def require_delta(label, before, after, expected):
    delta = tuple(new - old for new, old in zip(after, before))
    print(f"{label}: antes={before} depois={after} delta={delta} [A enc, B dec, B enc, A dec]")
    if delta != expected:
        raise RuntimeError(f"Contadores ESP divergentes. Esperado {expected}.")


def experiment(a, b, host_a, host_b):
    before = snapshot(a, b)
    with capture(a, "wan", "esp or (icmp and (host 10.10.10.10 or host 10.20.20.10))", 12) as wire_dump:
        probe(host_a, HOST_B, 3, 3)
        middle = snapshot(a, b)
        require_delta("Início em A", before, middle, (3, 3, 3, 3))
        probe(host_b, HOST_A, 3, 3)
        after = snapshot(a, b)
        require_delta("Início em B", middle, after, (3, 3, 3, 3))
        packets, _ = wire_dump.communicate(timeout=11)
    forward = len(re.findall(r"192\.0\.2\.1 > 192\.0\.2\.2: ESP", packets))
    reverse = len(re.findall(r"192\.0\.2\.2 > 192\.0\.2\.1: ESP", packets))
    if (forward, reverse) != (6, 6) or "ICMP" in packets:
        raise RuntimeError("A amostra de WAN não corresponde aos 12 ESP esperados.")
    print(f"WAN | tcpdump no enlace privado: {forward} ESP A→B / {reverse} ESP B→A; 0 ICMP interno na amostra.")
    b.net("ip", "route", "del", LAN_A, "dev", "mltun")
    try:
        fib = b.net("ip", "route", "get", HOST_A, check=False)
        if fib.returncode == 0 or "unreachable" not in fib.stderr.lower():
            raise RuntimeError("A consulta FIB em B divergiu da falha de retorno injetada.")
        print("FIB de B → host A com rota removida: " + fib.stderr.strip())
        with capture(host_b, "lan", "icmp and host 10.10.10.10 and host 10.20.20.10", 4) as lan_dump:
            probe(host_a, HOST_B, 2, 0)
            lan, _ = lan_dump.communicate(timeout=11)
        req, reply = lan.count("echo request"), lan.count("echo reply")
        if (req, reply) != (2, 2):
            raise RuntimeError("A captura LAN B divergiu da expectativa de solicitações e respostas.")
        print(f"LAN B durante a falha: {req} Echo Request, {reply} Echo Reply.")
        failed = snapshot(a, b)
        require_delta("Rota de retorno ausente", after, failed, (2, 2, 0, 0))
    finally:
        b.net("ip", "route", "add", LAN_A, "dev", "mltun")
    probe(host_a, HOST_B, 2, 2)
    require_delta("Rota restaurada", failed, snapshot(a, b), (2, 2, 2, 2))


def rekey(a, host_a):
    # A primeira Child SA nasce no IKE_AUTH. Renová-la exercita o DH do CREATE_CHILD_SA.
    def observe():
        lines = a.cmd("swanctl", "--list-sas").stdout
        match = re.search(r"lans: #(\d+),[^\n]*INSTALLED[^\n]*ESP:([^\s]+)", lines)
        return (match[1], match[2]) if match else (None, None)

    previous, _ = observe()
    if previous is None:
        raise RuntimeError("Child SA inicial indisponível para o teste de rekey.")
    a.cmd("swanctl", "--rekey", "--child", "lans")
    for _ in range(30):
        current, proposal = observe()
        if current and current != previous and "ECP_384" in proposal:
            print(f"Rekey | Child SA #{previous} → #{current}; proposta efetiva {proposal}")
            probe(host_a, HOST_B, 1, 1)
            return
        time.sleep(0.2)
    raise RuntimeError("Rekey sem comprovação de nova Child SA e PFS ECP_384.")


def main():
    if os.geteuid() or any(shutil.which(name) is None for name in ("ip", "nsenter", "docker")):
        raise RuntimeError("Use root no WSL com iproute2, nsenter e Docker local.")
    token = secrets.token_hex(4)
    print("Ensaio VPN", token, "|", datetime.now(timezone.utc).isoformat(), "| kernel", platform.release())
    with ExitStack() as cleanup:
        a = Node("gw-a", "strongswan", cleanup, token)
        b = Node("gw-b", "libreswan", cleanup, token)
        host_a = Node("host-a", "strongswan", cleanup, token)
        host_b = Node("host-b", "strongswan", cleanup, token)
        if len({n.netns for n in (a, b, host_a, host_b)}) != 4:
            raise RuntimeError("Os quatro namespaces de rede devem ser distintos.")
        print(a.cmd("ipsec", "--version").stdout.splitlines()[0])
        print(b.cmd("ipsec", "--version").stdout.splitlines()[0])
        configure(a, b, host_a, host_b)
        probe(a, WAN_B, 2, 2)
        start_ike(a, b)
        experiment(a, b, host_a, host_b)
        rekey(a, host_a)
    print("OK | quatro containers próprios removidos, topologia desmontada.")


if __name__ == "__main__":
    try:
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
        main()
    except (RuntimeError, subprocess.TimeoutExpired) as err:
        sys.exit(str(err))
