"""Ciclo de vida do lab ml-candidato no Docker Engine local do WSL."""
import argparse
import fcntl
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys

LAB = "ml-candidato"
NETWORK = LAB + "-mgmt"
STATE = Path.home() / ".local/state" / LAB
TOPO = STATE / "topology.clab.yml"
SOURCE = Path(__file__).resolve().parent
CLAB = "ghcr.io/srl-labs/clab:0.79.0"
HOST_IMAGE = "alpine:3.22.1"
PREFIXES = tuple(map(ipaddress.ip_network, ["172.31.249.0/28", "fd42:6d6c:249::/64"]))
NODES = {"clab-ml-candidato-" + name for name in ("sw", "voz-a", "voz-b")}
DOCKER = ("docker", "--host", "unix:///var/run/docker.sock")
POWERSHELL = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"


def fail(message):
    raise SystemExit(message)


def read(*args):
    return subprocess.check_output(args, text=True, errors="replace", timeout=45).strip()


def docker(*args):
    return read(*DOCKER, *args)


def check_owner(name):
    label = docker("inspect", "--format", '{{index .Config.Labels "clab-topo-file"}}', name)
    if name not in NODES or label != str(TOPO):
        fail(f"Container com proprietário ou topologia diferente: {name}")


def check_prefix(raw, origin):
    net = ipaddress.ip_network(raw, strict=False)
    if net.prefixlen and any(net.overlaps(p) for p in PREFIXES if net.version == p.version):
        fail(f"Conflito de gerência com {origin}: {net}")


def preflight(image):
    if not re.fullmatch(r"[a-z0-9][a-zA-Z0-9._:/@-]*", image):
        fail("Informe a referência Docker local da imagem Cisco IOL L2 autorizada.")
    nets = docker("network", "ls", "-q").splitlines()
    for entry in json.loads(docker("network", "inspect", *nets)):
        if entry["Name"] == NETWORK:
            fail(f"A rede {NETWORK} já existe. Verifique status e proprietário.")
        for cfg in entry["IPAM"].get("Config") or []:
            if cfg.get("Subnet"):
                check_prefix(cfg["Subnet"], entry["Name"])
    for family in ("-4", "-6"):
        rows = json.loads(read("ip", "-j", family, "route", "show", "table", "all"))
        for row in rows:
            if row.get("dst") not in (None, "default"):
                check_prefix(row["dst"], row.get("dev", "WSL"))
    # A consulta de portas no Windows retorna a quantidade, inclusive zero.
    win = ("$ErrorActionPreference='Stop'; "
           "Get-NetRoute | Select-Object -ExpandProperty DestinationPrefix; "
           "'PORT=' + @(Get-NetTCPConnection -State Listen | Where-Object LocalPort -eq 5188).Count")
    for row in read(POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", win).splitlines():
        if row.strip().startswith("PORT="):
            if row.strip() != "PORT=0":
                fail("A porta TCP 5188 já está em uso no Windows.")
        elif row.strip():
            check_prefix(row.strip(), "Windows")
    if read("ss", "-H", "-lnt", "sport = :5188"):
        fail("A porta TCP 5188 já está em uso no WSL.")
    names = set(docker("ps", "-a", "--format", "{{.Names}}").splitlines())
    if names & NODES or docker("ps", "-aq", "--filter", "label=containerlab=" + LAB):
        fail("Já existem nós do mesmo nome/rótulo. Use status e preserve a instância.")
    if "desktop" in docker("info", "--format", "{{.OperatingSystem}} {{.Name}}").lower():
        fail("Use o Docker Engine local do WSL.")
    for ref in (CLAB, HOST_IMAGE, image):
        result = subprocess.run([*DOCKER, "image", "inspect", "--format", "{{.Id}}", ref],
                                capture_output=True, text=True)
        if result.returncode:
            fail(f"Imagem local indisponível: {ref}. Nenhum deploy iniciado.")
        print(f"{ref}: {result.stdout.strip()}")
    print("Gerência e porta livres. Referências locais presentes.")


def materialize(image):
    # Nunca substitui credencial, mídia ou topologia de uma execução anterior.
    marker = STATE / "imagem"
    expected = image + "\n" + docker("image", "inspect", "--format", "{{.Id}}", image) + "\n"
    template = (SOURCE / "topology.clab.yml").read_text(encoding="utf-8")
    rendered = template.replace("${ML_IOL_IMAGE}", image)
    if marker.exists():
        if (marker.read_text() != expected or TOPO.read_text() != rendered
                or not (STATE / "boot.cfg").is_file() or not (STATE / "password").is_file()):
            fail(f"Estado privado prévio incompatível. Confira {STATE} antes de retomar.")
        return
    if any(p.name != ".lock" for p in STATE.iterdir()):
        fail(f"Estado privado incompleto em {STATE}. Verifique antes de retomar.")
    password = secrets.token_hex(24)
    (STATE / "password").write_text(password + "\n")
    template = (SOURCE / "bootstrap.cfg.in").read_text(encoding="utf-8")
    (STATE / "boot.cfg").write_text(template.replace("@@ML_PASSWORD@@", password))
    TOPO.write_text(rendered)
    marker.write_text(expected)


def clab(action):
    subprocess.run([*DOCKER, "run", "--pull=never", "--rm", "--privileged",
                    "--network", "host", "--pid", "host",
                    "-v", "/var/run/docker.sock:/var/run/docker.sock",
                    "-v", "/var/run/netns:/var/run/netns", "-v", f"{STATE}:{STATE}",
                    "-w", str(STATE), CLAB, "containerlab", action, "-t", str(TOPO)],
                   check=True)


def down():
    if not TOPO.is_file() or not (STATE / "imagem").is_file():
        fail("Topologia privada desta execução ausente.")
    members = docker("ps", "-a", "--filter", "label=containerlab=" + LAB,
                     "--format", "{{.Names}}").splitlines()
    if not members:
        fail("Nenhum nó com o rótulo do desafio. Inspecione o estado antes de retomar.")
    named = set(docker("ps", "-a", "--format", "{{.Names}}").splitlines()) & NODES
    if named != set(members):
        fail("Nomes e rótulos indicam proprietários diferentes. Parada interrompida.")
    for name in members:
        check_owner(name)
    if NETWORK in docker("network", "ls", "--format", "{{.Name}}").splitlines():
        peers = json.loads(docker("network", "inspect", NETWORK))[0].get("Containers") or {}
        if any(p["Name"] not in members for p in peers.values()):
            fail("A rede de gerência tem outro participante. Parada interrompida.")
    clab("destroy")  # Sem --cleanup: mantém NVRAM e diretório privado.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("acao", choices=("preflight", "up", "status", "down"))
    args = parser.parse_args()
    if args.acao == "status":
        print(docker("ps", "-a", "--filter", "label=containerlab=" + LAB,
                     "--format", "table {{.Names}}\t{{.Status}}\t{{.Image}}"))
        return
    if args.acao in ("preflight", "up"):
        image = os.environ.get("ML_IOL_IMAGE", "")
        if args.acao == "preflight":
            preflight(image)
            return
    os.umask(0o077)
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    if STATE.is_symlink() or STATE.stat().st_uid != os.getuid() or STATE.stat().st_mode & 0o077:
        fail(f"O diretório {STATE} deve ser privado (0700) e pertencer ao usuário.")
    with (STATE / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if args.acao == "down":
            down()
        else:
            preflight(image)
            materialize(image)
            clab("deploy")


if __name__ == "__main__":
    try:
        main()
    except (subprocess.SubprocessError, OSError, ValueError) as error:
        sys.exit(f"Falha no lab: {error}")
