"""Demonstração explícita, local e persistente. Nenhuma conexão de rede com IOS."""
from pathlib import Path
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
        password = root / "fixture-password"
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
        write_once(password, secrets.token_urlsafe(32))
        write_once(manifest, json.dumps({node["id"]: {
            "username": "demonstracao", "password_file": str(password), "known_hosts": str(pins),
            "expected_serial": "DEMO-" + node["id"].upper(),
        } for node in nodes}))
        for node in nodes:
            settings.target(node, fixture=True)
    ios._connect = demo_device.connect


if __name__ == "__main__":
    os.umask(0o077)
    initialize()
    serve(create_app(fixture=True), 5195)
