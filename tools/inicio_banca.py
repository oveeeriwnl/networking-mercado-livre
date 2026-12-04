"""Preparo e início opt-in do portal integrado na unidade transitória da própria conta."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from campus import settings
from campus.bench_session import write_new

# Apenas referências ao cadastro local e parâmetros públicos de topologia entram no perfil.
FIELDS = ("CAMPUS_STATE_DIR", "CAMPUS_IOS_STATE_DIR", "CAMPUS_LINUX_MANIFEST",
          "NOC_MANIFEST", "NOC_MGMT_CIDR", "CAMPUS_LINUX_RUNTIME", "CAMPUS_GNS3_PROFILE",
          "CAMPUS_GNS3_MGMT", "CAMPUS_GNS3_SWITCH_PORTS", "CAMPUS_GNS3_ROUTER_PORTS",
          "CAMPUS_GNS3_TRUNK", "CAMPUS_VISITA_LOCAL", "CAMPUS_TERMINAL_IOS_IDS")


class LaunchError(ValueError):
    pass


def runtime_env(source):
    result = {k: source[k] for k in FIELDS if source.get(k)}
    if result.get("CAMPUS_VISITA_LOCAL", "0") not in ("0", "1"):
        raise LaunchError("CAMPUS_VISITA_LOCAL aceita 0 ou 1.")
    for key, value in result.items():
        if (not isinstance(value, str) or len(value) > 4096 or not value.isprintable()
                or (key.endswith(("_DIR", "_MANIFEST")) and
                    (not Path(value).is_absolute() or ".." in Path(value).parts))):
            raise LaunchError("Perfil inválido. Confira os caminhos absolutos e parâmetros do laboratório.")
    return result


def unit_info(unit):
    result = subprocess.run(["systemctl", "--user", "show", unit, "--property=LoadState,Transient,MainPID,ActiveState"],
                            capture_output=True, text=True, timeout=5)
    if result.returncode:
        raise LaunchError("O gerenciador systemd do usuário WSL precisa estar disponível.")
    return dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)


def listeners(port):
    rows = []
    for table in ("tcp", "tcp6"):
        tcp = Path("/proc/net") / table
        if not tcp.exists():
            continue
        for line in tcp.read_text().splitlines()[1:]:
            fields = line.split()
            address, number = fields[1].split(":")
            if fields[3] == "0A" and int(number, 16) == port:
                rows.append((address, fields[9]))
    return rows


def active_env(port, root, info, sockets):
    if info.get("Transient") != "yes" or info.get("ActiveState") != "active":
        raise LaunchError("A porta ou o nome da unidade pertence a outro serviço; nenhuma alteração feita.")
    pid = int(info.get("MainPID", "0"))
    proc = Path("/proc") / str(pid)
    if pid < 1 or not proc.exists() or proc.stat().st_uid != os.getuid() or (proc / "cwd").resolve() != Path.cwd():
        raise LaunchError("A unidade ativa pertence a outro usuário ou checkout.")
    args = (proc / "cmdline").read_bytes().decode().strip("\0").split("\0")
    if args[1:2] == ["-B"]:
        del args[1]
    if (args[0] != sys.executable or args[1:] != ["-m", "campus.banca", "--integrado", "--porta", str(port)]):
        raise LaunchError("O executável ou modo da unidade não corresponde a esta bancada.")
    if len(sockets) != 1 or sockets[0][0] != "0100007F":
        raise LaunchError("A escuta precisa ser exclusiva em 127.0.0.1.")
    expected_fd = f"socket:[{sockets[0][1]}]"
    owned = False
    for fd in (proc / "fd").iterdir():
        try:
            if os.readlink(fd) == expected_fd:
                owned = True
                break
        except FileNotFoundError:
            continue
    if not owned:
        raise LaunchError("Outro processo mantém a porta solicitada.")
    # Não decodificar nem persistir variáveis alheias ao perfil local.
    fields = dict(row.split(b"=", 1) for row in (proc / "environ").read_bytes().split(b"\0") if b"=" in row)
    env = runtime_env({key: fields[key.encode()].decode() for key in FIELDS if key.encode() in fields})
    if env.get("CAMPUS_STATE_DIR") != str(root):
        raise LaunchError("A unidade ativa utiliza outro estado privado.")
    epoch = settings.private_text(root / f".banca-{port}" / "instancia", root)
    if not re.fullmatch("[a-f0-9]{64}", epoch):
        raise LaunchError("A unidade não concluiu o preparo da entrada local.")
    return env


def configure(port, root, info, sockets, profile, *, local_visit=False):
    env = runtime_env(os.environ)
    if local_visit:
        env["CAMPUS_VISITA_LOCAL"] = "1"
    env["CAMPUS_STATE_DIR"] = str(root)
    if info["LoadState"] != "not-found" or sockets:
        active = active_env(port, root, info, sockets)
        if any(active.get(key) != value for key, value in env.items()):
            raise LaunchError("O ambiente informado diverge do perfil ativo.")
        env = active
    register = {"version": 1, "repo": str(Path.cwd()), "python": sys.executable, "env": env}
    encoded = json.dumps(register, sort_keys=True, ensure_ascii=False)
    if profile.exists():
        if settings.private_text(profile, root) != encoded:
            raise LaunchError("Já existe outro preparo para esta porta e estado. Confira a instalação.")
    else:
        write_new(profile, encoded)


def load_profile(profile, root):
    try:
        saved = json.loads(settings.private_text(profile, root))
        env = runtime_env(saved["env"])
        if (saved["version"] != 1 or saved["repo"] != str(Path.cwd()) or saved["python"] != sys.executable
                or env != saved["env"] or env.get("CAMPUS_STATE_DIR") != str(root)):
            raise ValueError
    except (OSError, ValueError, TypeError, KeyError):
        raise LaunchError("Conclua o preparo do início integrado para este estado, checkout e venv.") from None
    return env


def execute(action, port, *, local_visit=False):
    if not 1 <= port <= 65535:
        raise LaunchError("Porta inválida.")
    root = settings.state_dir()
    profile = root / f".banca-inicio-{port}.json"
    unit = f"atlas-galpao-banca-{port}.service"
    dirfd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(dirfd, fcntl.LOCK_EX)
        if action == "conferir" or (action == "preparar" and local_visit and profile.exists()):
            env = load_profile(profile, root)
            if local_visit and env.get("CAMPUS_VISITA_LOCAL") != "1":
                raise LaunchError("O perfil existente não habilita visita local. Use outro estado e porta para o teste.")
            return
        info = unit_info(unit)
        sockets = listeners(port)
        if action == "preparar":
            configure(port, root, info, sockets, profile, local_visit=local_visit)
            return
        env = load_profile(profile, root)
        if local_visit and env.get("CAMPUS_VISITA_LOCAL") != "1":
            raise LaunchError("O perfil existente não habilita visita local.")
        if info["LoadState"] != "not-found" or sockets:
            if active_env(port, root, info, sockets) != env:
                raise LaunchError("Manifesto ou perfil da unidade ativa diverge do preparo; serviço preservado.")
            return
        # A unidade só é criada se porta e nome estão livres; systemd resolve a corrida entre estados distintos.
        unset = [key for key in FIELDS if key not in env]
        start = ["systemd-run", "--user", "--collect", "--quiet", "--unit", unit,
                 "--property=UMask=0077", "--working-directory", str(Path.cwd())]
        if unset:
            start.append("--property=UnsetEnvironment=" + " ".join(unset))
        start.extend(f"--setenv={k}={v}" for k, v in env.items())
        start.extend([sys.executable, "-B", "-m", "campus.banca", "--integrado", "--porta", str(port)])
        if subprocess.run(start, capture_output=True, timeout=15).returncode:
            raise LaunchError("systemd não iniciou a unidade exclusiva da banca. Verifique a porta.")
        end = time.monotonic() + 15
        while time.monotonic() < end:
            info = unit_info(unit)
            if info["LoadState"] == "not-found" or info["ActiveState"] == "failed":
                break
            sockets = listeners(port)
            if sockets:
                try:
                    active = active_env(port, root, info, sockets)
                except FileNotFoundError:
                    # O servidor vincula o socket antes de publicar o identificador da instância.
                    pass
                else:
                    if active != env:
                        raise LaunchError("O perfil iniciado diverge do preparo da banca.")
                    return
            time.sleep(.15)
        raise LaunchError("A unidade não ficou pronta. Confira o cadastro e o journal da unidade local.")
    finally:
        os.close(dirfd)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("acao", choices=("preparar", "conferir", "garantir"))
    cli.add_argument("--porta", type=int, required=True)
    cli.add_argument("--visita-local", action="store_true", help="exige o perfil de visita local na unidade integrada")
    args = cli.parse_args()
    try:
        execute(args.acao, args.porta, local_visit=args.visita_local)
    except (LaunchError, settings.SetupError) as exc:
        cli.exit(1, f"{exc}\n")
    except (OSError, subprocess.SubprocessError, ValueError):
        cli.exit(1, "Não foi possível verificar o perfil privado, o processo ou o systemd da conta local.\n")
