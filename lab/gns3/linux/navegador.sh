# Cole este bloco inteiro no console da APP, depois da matrícula dos switches.
(
cd /opt/atlas || exit 1
python3 - <<'ATLAS_PORTAL'
import os
from pathlib import Path
import re
import socket
import subprocess
import threading

from werkzeug.serving import make_server, WSGIRequestHandler
from werkzeug.wrappers import Response
from noc.app import create_app

args = Path("/proc/cmdline").read_text().split()
port = next((value.partition("=")[2] for value in args if value.startswith("atlas.webport=")), "")
if "atlas.role=APP" not in args or not re.fullmatch(r"[0-9]{4,5}", port) or not 1024 <= int(port) <= 65535:
    raise SystemExit("Inicie a APP da cópia preparada com --porta-navegador.")
state = Path("/var/lib/atlas-gns3")
if not (state / "targets.json").is_file():
    raise SystemExit("Conclua antes a matrícula de S1 e S2 na APP.")
card = "eth1"
mac = "02:41:54:4c:57:01"
if not Path("/sys/class/net", card, "address").is_file() or Path("/sys/class/net", card, "address").read_text().strip() != mac:
    raise SystemExit("A NIC privativa da APP deve ser eth1 com o MAC previsto no projeto.")
if subprocess.check_output(["ip", "-4", "route", "show", "default"]).strip():
    raise SystemExit("A APP desta bancada requer rede sem rota padrão.")
subprocess.run(["ip", "link", "set", card, "up"], check=True)
subprocess.run(["ip", "addr", "replace", "10.0.2.15/24", "dev", card], check=True)
os.umask(0o077)
os.environ.update(NOC_STATE_DIR=str(state / "panel"), NOC_MANIFEST=str(state / "targets.json"),
                  NOC_MGMT_CIDR="198.18.68.0/29")
portal = create_app()
hosts = {f"{h}:{p}" for h in ("localhost", "127.0.0.1") for p in (port, "5000")}

def local_host(environ, respond):
    if environ.get("HTTP_HOST", "").lower() not in hosts:
        return Response("Host local esperado.\n", status=400)(environ, respond)
    return portal(environ, respond)

class Quiet(WSGIRequestHandler):
    def log_request(self, *args):
        pass

# Uma única aplicação e cookie de sessão para o navegador e o ensaio local.
with socket.socket() as nic:
    nic.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, card.encode() + b"\0")
    nic.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    nic.bind(("10.0.2.15", 5000))
    nic.listen(16)
    with make_server("10.0.2.15", 5000, local_host, threaded=True, fd=nic.fileno(), request_handler=Quiet) as web:
        with make_server("127.0.0.1", 5000, local_host, threaded=True, request_handler=Quiet) as local:
            threading.Thread(target=local.serve_forever, daemon=True).start()
            print("ATLAS_WEB_READY", flush=True)
            web.serve_forever()
ATLAS_PORTAL
)
