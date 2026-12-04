"""Inicia o backend de um perfil Windows explícito na conta WSL atual."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from campus import settings
from tools.inicio_banca import FIELDS, LaunchError, listeners, runtime_env, unit_info


def owned_listener(unit, port, argv, state):
    info = unit_info(unit)
    sockets = listeners(port)
    if info["LoadState"] == "not-found" and not sockets:
        return False
    if info.get("Transient") != "yes" or info.get("ActiveState") != "active":
        raise LaunchError("A unidade ou porta interna não está livre.")
    if not sockets:
        return None
    pid = int(info.get("MainPID", "0"))
    proc = Path("/proc") / str(pid)
    if (pid <= 1 or proc.stat().st_uid != os.getuid()
            or (proc / "cwd").resolve() != Path.cwd()
            or (proc / "cmdline").read_bytes().rstrip(b"\0").split(b"\0") != [os.fsencode(s) for s in argv]):
        raise LaunchError("Outro processo ocupa a unidade interna da bancada.")
    env = (proc / "environ").read_bytes().split(b"\0")
    if os.fsencode(f"CAMPUS_STATE_DIR={state}") not in env:
        raise LaunchError("A unidade interna utiliza outro estado privado.")
    if len(sockets) != 1 or sockets[0][0] != "0100007F":
        raise LaunchError("O backend da bancada precisa escutar exclusivamente em 127.0.0.1.")
    descriptor = f"socket:[{sockets[0][1]}]"
    for fd in (proc / "fd").iterdir():
        try:
            if os.readlink(fd) == descriptor:
                return True
        except FileNotFoundError:
            continue
    raise LaunchError("A porta interna pertence a outro processo.")


def start(args):
    state = settings.state_dir()
    env = runtime_env(os.environ)
    if args.perfil_integrado:
        old_profile = state / f".banca-inicio-{args.porta}.json"
        saved = json.loads(settings.private_text(old_profile, state))
        env = runtime_env(saved["env"])
        if saved["version"] != 1 or env != saved["env"] or env.get("CAMPUS_STATE_DIR") != str(state):
            raise LaunchError("O perfil integrado anterior não corresponde a este estado.")
    env.pop("CAMPUS_VISITA_LOCAL", None)
    env["CAMPUS_STATE_DIR"] = str(state)
    unit = f"atlas-banca-windows-{args.porta}.service"
    mode = "--fixture" if args.fixture else "--integrado"
    argv = [sys.executable, "-B", "-m", "campus.banca", mode, "--porta", str(args.interna),
            "--broker-local", str(args.porta)]
    locked = os.open(state, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(locked, fcntl.LOCK_EX)
        if owned_listener(unit, args.interna, argv, state) is False:
            command = ["systemd-run", "--user", "--collect", "--quiet", "--unit", unit,
                       "--property=UMask=0077", "--working-directory", str(Path.cwd())]
            unset = [name for name in FIELDS if name not in env]
            if unset:
                command.append("--property=UnsetEnvironment=" + " ".join(unset))
            command.extend(f"--setenv={key}={value}" for key, value in env.items())
            if subprocess.run(command + argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=10).returncode:
                raise LaunchError("O systemd do usuário não iniciou o backend privado.")
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if owned_listener(unit, args.interna, argv, state):
                return
            time.sleep(.15)
        raise LaunchError("O backend privado não ficou pronto.")
    finally:
        os.close(locked)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--porta", type=int, required=True)
    parser.add_argument("--interna", type=int, required=True)
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument("--perfil-integrado", action="store_true")
    profile.add_argument("--fixture", action="store_true")
    args = parser.parse_args()
    if args.porta == args.interna or not all(1024 <= port < 65536 for port in (args.porta, args.interna)):
        parser.error("Use duas portas locais distintas de 1024 a 65535.")
    os.umask(0o077)
    try:
        start(args)
    except (KeyError, ValueError, OSError, TypeError, subprocess.SubprocessError) as exc:
        message = str(exc) if isinstance(exc, (LaunchError, settings.SetupError)) else "Confira o estado privado e o systemd WSL."
        parser.exit(1, f"{message}\n")
