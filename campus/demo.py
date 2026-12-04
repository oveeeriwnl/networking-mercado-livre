"""Demonstração explícita, local e persistente. Nenhuma conexão de rede com IOS."""
from pathlib import Path
import argparse
import fcntl
import json
import os
import secrets

from paramiko import ECDSAKey

from . import demo_device, ios, settings
from .app import create_app, serve


def initialize():
    root = Path(os.environ.get("CAMPUS_FIXTURE_DIR", Path.home() / ".local/state/ml-campus-fixture"))
    if root == Path.home() / ".local/state/ml-campus":
        raise settings.SetupError("Use uma área exclusiva para a demonstração.")
    os.environ["CAMPUS_STATE_DIR"] = str(root)
    root = settings.state_dir()
    os.environ["CAMPUS_DEMO_STATE"] = str(root / "fixture-ios")
    marker = root / ".campus-fixture"
    if not marker.exists() and any(root.iterdir()):
        raise settings.SetupError("A demonstração requer uma pasta exclusiva.")
    with marker.open("a+", encoding="ascii") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        nodes = settings.scenario(fixture=True)["nodes"]
        pins = root / "fixture-known-hosts"
        manifest = root / "targets.json"
        def write_once(path, value):
            if path.exists():
                settings.private_text(path)
                return
            tmp = root / (".init-" + secrets.token_hex(12))
            try:
                with os.fdopen(os.open(tmp, os.O_EXCL | os.O_WRONLY | os.O_CREAT, 0o600), "w", encoding="utf8") as out:
                    out.write(value)
                    out.flush()
                    os.fsync(out.fileno())
                os.replace(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)
        if not pins.exists():
            lines = []
            for node in nodes:
                key = ECDSAKey.generate()
                lines.append(f'{node["ip"]} {key.get_name()} {key.get_base64()}')
            write_once(pins, "\n".join(lines) + "\n")
        if not manifest.exists():
            profiles = {}
            for node in nodes:
                password = root / ("fixture-" + node["id"] + ".password")
                write_once(password, secrets.token_urlsafe(32))
                profiles[node["id"]] = {
                    "username": "demonstracao", "password_file": str(password), "known_hosts": str(pins),
                    "expected_serial": "DEMO-" + node["id"].upper(),
                }
            write_once(manifest, json.dumps(profiles))
        for node in nodes:
            settings.target(node, fixture=True)
    ios._connect = demo_device.connect


def main():
    from .local_session import LocalSessions, approve
    from werkzeug.serving import make_server

    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--pareamento-local", action="store_true",
                       help="permite aprovação pelo terminal apenas para a sessão da demonstração")
    group.add_argument("--aprovar-sessao", nargs="?", const="", metavar="REFERENCIA",
                       help="confirma a solicitação vista no seu navegador; sem argumento, pede confirmação local")
    args = cli.parse_args()
    if args.aprovar_sessao is not None:
        os.environ["CAMPUS_STATE_DIR"] = os.environ.get("CAMPUS_FIXTURE_DIR", str(Path.home() / ".local/state/ml-campus-fixture"))
        try:
            ok = approve(args.aprovar_sessao or None)
        except (settings.SetupError, OSError, EOFError) as exc:
            cli.exit(1, f"{exc}\n")
        print("Sessão confirmada." if ok else "Aprovação cancelada.")
        return
    initialize()
    if not args.pareamento_local:
        serve(create_app(fixture=True), 5195)
        return
    local = LocalSessions()
    app = create_app(fixture=True, local_sessions=local)
    with make_server("127.0.0.1", int(os.environ.get("CAMPUS_PORT", 5195)), app, threaded=True) as server:
        local.bind(server.socket)
        app.config["SESSION_COOKIE_NAME"] = f"ml_campus_demo_{server.server_port}"
        print(f"Demonstração com pareamento local em http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
