"""Portal Cisco de um operador local. Inicie com python -m campus.app."""
from collections import deque
from datetime import datetime, timedelta, timezone
import hmac
import os
import secrets
import threading
import time

from flask import Flask, abort, jsonify, redirect, render_template, request, session, url_for
from werkzeug.exceptions import HTTPException

from . import archive, catalog, demo_device, inventory, ios, settings, sites

PUBLIC_SNAPSHOT = ("hostname", "serial", "interfaces", "vlans", "neighbors", "revision",
                   "discovery", "switchport_discovery", "platform", "model_observed", "version", "transport", "evidence_type",
                   "profile", "capabilities", "rpc", "netconf_session_id")


def create_app(fixture=False, local_sessions=None, *, linux=False, integrated=False, bench_sessions=None, local_visit=False):
    if local_visit and not (integrated and bench_sessions is not None):
        raise settings.SetupError("A visita local requer a banca integrada em loopback.")
    if sum(bool(mode) for mode in (fixture, linux, integrated)) > 1:
        raise settings.SetupError("Escolha apenas um perfil de execução do Atlas.")
    if integrated and ios._connect is demo_device.connect:
        raise settings.SetupError("O Site Demo Cisco exige um transporte IOS real.")
    if bench_sessions is not None and (local_sessions is not None or not (fixture or linux or integrated)):
        raise settings.SetupError("A banca requer um perfil explícito de laboratório e seu servidor próprio.")
    if bench_sessions is not None and fixture and ios._connect is not demo_device.connect:
        raise settings.SetupError("A bancada sintética requer o transporte da fixture.")
    if local_sessions is not None and (not fixture or ios._connect is not demo_device.connect):
        raise settings.SetupError("O pareamento é exclusivo da fixture sintética.")
    app = Flask(__name__)
    app.config.update(SECRET_KEY=secrets.token_bytes(32), MAX_CONTENT_LENGTH=32768,
                      TRUSTED_HOSTS=["127.0.0.1", "localhost"], SESSION_COOKIE_HTTPONLY=True,
                      SESSION_COOKIE_NAME="ml_campus_fixture" if fixture else "ml_campus", SESSION_COOKIE_SAMESITE="Strict")
    if bench_sessions is not None:
        from .bench_session import install_routes
        install_routes(app, bench_sessions, start_on_bench=integrated, local_visit=local_visit)
        app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)
        app.config["SESSION_REFRESH_EACH_REQUEST"] = False
    operator = settings.operator_code() if bench_sessions is None else None
    linux_ids = frozenset()
    inventory_networks = {}
    faults = (ios.IOSFault,)
    if linux or integrated:
        from . import linux_driver
        from noc.model import ProtocolError
        faults += (ProtocolError,)

        @app.errorhandler(ProtocolError)
        def netconf_error(exc):
            return jsonify(error=exc.message, category=exc.status, rpc=exc.rpc,
                           recovery=exc.recovery), 400 if exc.status == "entrada" else 409

        linux_spec = (linux_driver.scenario() if linux or os.environ.get("CAMPUS_LINUX_MANIFEST")
                      or os.environ.get("NOC_MANIFEST") else dict(nodes=[], links=[], sites=[]))
        linux_ids = frozenset(n["id"] for n in linux_spec["nodes"])
        configured = sites.load(linux_spec)
        if linux_ids:
            linux_network = (linux_spec["mgmt"]["subnet"],)
            inventory_networks.update({n["site"]: linux_network for n in configured["nodes"] if n.get("site")})
        if integrated:
            cisco = settings.scenario()
            inventory_networks["site-demo"] = (cisco["mgmt"]["subnet"],)
            spec = sites.integrated(cisco, configured)
        else:
            spec = configured
    else:
        spec = sites.load(settings.scenario(fixture=fixture))
        inventory_networks.update({n["site"]: (spec["mgmt"]["subnet"],) for n in spec["nodes"] if n.get("site")})
    # Endereços consultivos podem usar as redes já aprovadas do laboratório.
    # Criar um site não altera destinos nem cria uma rede de gerência.
    approved_networks = {prefix for prefixes in inventory_networks.values() for prefix in prefixes}
    if spec.get("mgmt"):
        approved_networks.add(spec["mgmt"]["subnet"])
    if linux_ids:
        approved_networks.add(linux_spec["mgmt"]["subnet"])
    nodes = {node["id"]: node for node in spec["nodes"]}
    cache = {}
    previews = {}
    failed_unlocks = deque(maxlen=12)
    state_lock = threading.RLock()
    device_locks = {key: threading.Lock() for key in nodes}

    terminal_manager = None
    terminal_ids = frozenset(filter(None, os.environ.get("CAMPUS_TERMINAL_IOS_IDS", "").split(",")))
    if terminal_ids:
        if bench_sessions is None or not integrated or not terminal_ids <= settings.ROLES.keys():
            raise settings.SetupError("O terminal interativo exige a bancada local integrada e IDs Cisco aprovados.")
        from . import terminal
        terminal_manager = terminal.TerminalManager()


    @app.before_request
    def guard():
        if request.remote_addr not in ("127.0.0.1", "::1"):
            abort(403, description="Este portal aceita apenas o operador em loopback.")
        if request.args:
            abort(400, description="Esta rota não recebe parâmetros na URL.")
        if bench_sessions is not None:
            if request.endpoint == "bench_receive":
                if bench_sessions.document_entry():
                    return  # Só a rota de recepção de convite; ainda sem autorização.
                abort(403, description="Entrada restrita ao lançador local.")
            if not bench_sessions.direct(request):
                abort(403, description="O acesso da banca exige conexão direta e a origem local exata.")
            if bench_sessions.transparent:
                bench_sessions.admit()
            if request.endpoint in ("pair", "unlock"):
                abort(403, description="Use o atalho ou entre na aplicação.")
            if request.path.startswith("/api/nodes/") and not bench_sessions.status()["authorized"]:
                if bench_sessions.transparent:
                    abort(403, description="Sessão local expirada. Reabra a Bancada neste Windows.")
                abort(403, description="Entre na aplicação com o atalho Abrir Atlas Banca.")
        elif (linux or integrated) and request.path.startswith("/api/nodes/"):
            authorized()
        if request.method == "POST":
            token = session.get("nonce")
            incoming = request.headers.get("X-NOC-Token", "")
            if (request.headers.get("Origin") not in (None, request.host_url.rstrip("/"))
                    or not token or not incoming.isascii() or not hmac.compare_digest(token, incoming)
                    or request.headers.get("Sec-Fetch-Site") == "cross-site"):
                abort(403, description="Reabra o portal local para renovar a sessão.")
            if not request.is_json or not isinstance(request.get_json(silent=True), dict):
                abort(400, description="Envie um objeto JSON.")

    @app.after_request
    def headers(response):
        response.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                                 "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                                 "Content-Security-Policy": "default-src 'self'; script-src 'self'; "
                                 "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                                 "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
        return response

    @app.errorhandler(HTTPException)
    def http_error(exc):
        return jsonify(error=exc.description), exc.code

    @app.errorhandler(settings.SetupError)
    def setup_error(exc):
        return jsonify(error=str(exc), category="preparo"), 503

    @app.errorhandler(ios.IOSFault)
    def ios_error(exc):
        return jsonify(error=exc.message, category=exc.status, rows=getattr(exc, "rows", [])), 409

    @app.errorhandler(archive.ArchiveError)
    def archive_error(exc):
        return jsonify(error=str(exc), category=exc.category), exc.status_code

    @app.errorhandler(Exception)
    def local_error(_exc):
        return jsonify(error="Falha local. Confira o estado privado e releia o equipamento."), 500

    def get_node(key):
        if key not in nodes:
            abort(404, description="Equipamento fora do cenário.")
        return nodes[key]

    def backend(key):
        get_node(key)
        return (linux_driver, linux_driver) if key in linux_ids else (ios, archive)

    def resolve(node):
        if node["id"] in linux_ids:
            target = linux_driver.target(node)
        elif integrated:
            root = settings.ios_state_dir()
            target = settings.target(node, root=root)
            target["archive_root"] = str(root)
        else:
            target = settings.target(node, fixture)
        return dict(target, site=node.get("site"))

    def data_fields(allowed, required=()):
        body = request.get_json()
        if set(body) - set(allowed) or not set(required) <= set(body):
            abort(400, description="Campos incompatíveis com a operação solicitada.")
        return body

    def desired():
        body = data_fields(("hostname", "vlans"))
        if not body or ("vlans" in body and (not isinstance(body["vlans"], list) or len(body["vlans"]) > 128)):
            abort(400, description="Informe hostname ou até 128 linhas de VLAN.")
        return body

    def local_eligible():
        return (fixture and local_sessions is not None and ios._connect is demo_device.connect
                and local_sessions.direct(request))

    def session_status():
        if bench_sessions is not None:
            return bench_sessions.status()
        code_time = max(0, int(session.get("operator_until", 0) - time.time()))
        eligible = local_eligible()
        local_time = local_sessions.remaining(session["nonce"]) if eligible and "nonce" in session else 0
        remaining = max(code_time, local_time)
        return dict(mode="local" if eligible else "code", authorized=remaining > 0, expires_in=remaining)

    def authorized():
        if not session_status()["authorized"]:
            abort(403, description="Autorize a sessão para acessar esta operação.")

    @app.get("/api/session")
    def auth_status():
        return jsonify(session_status())

    @app.post("/api/session/pair")
    def pair():
        if not local_eligible():
            abort(403, description="Pareamento indisponível neste acesso.")
        data_fields(())
        return jsonify(local_sessions.request(session["nonce"]))

    def public_node(key):
        node = get_node(key)
        if key in linux_ids:
            enrollment, declared = "enrolled", node["serial_declared"]
        elif integrated:
            enrollment, declared = settings.ios_registration(node)
        else:
            enrollment, declared = None, settings.declared_serial(node)
        with state_lock:
            last = cache.get(key, {})
            snap = last.get("snapshot") or {}
            return dict(inventory.presentation(node), status=last.get("status", "declarado"), observed_at=last.get("observed_at"),
                        serial=snap.get("serial"), serial_declared=declared, enrollment=enrollment,
                        observed_hostname=snap.get("hostname"),
                        interactive_cli=key in terminal_ids and enrollment == "enrolled",
                        transport=node.get("transport", "SSH / Netmiko"))

    def stamp():
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def record(key, target):
        driver, _ = backend(key)
        try:
            state = driver.read(target)
        except faults:
            with state_lock:
                cache[key] = {"snapshot": None, "status": "indisponível", "observed_at": stamp()}
            raise
        public = {k: state[k] for k in PUBLIC_SNAPSHOT if k in state}
        ident = state.get("identity", {})
        public.update(identity_scope=ident.get("scope"), serial_declared=ident.get("serial_declared"),
                      serial_match=ident.get("serial_match"), version=ident.get("version"))
        public["observed_at"] = stamp()
        with state_lock:
            cache[key] = dict(snapshot=public, status="online", observed_at=public["observed_at"])
        return public

    # A projeção pública deriva do desenho versionado; matrículas e coletas ficam na área do operador.
    visit_spec = sites.visitor_scenario() if local_visit else None

    @app.get("/")
    def index():
        guest = bench_sessions is not None and not bench_sessions.status()["authorized"]
        if guest and not local_visit:
            return redirect(url_for("bench_login_page"))
        if "nonce" not in session:
            session["nonce"] = secrets.token_urlsafe(32)
        return render_template("index.html", csrf_token=session["nonce"], visitor=guest)

    @app.get("/api/scenario")
    def get_scenario():
        if local_visit and not bench_sessions.status()["authorized"]:
            return jsonify(visit_spec)
        catalog_records, catalog_error = catalog.load([inventory.presentation(n) for n in nodes.values()])
        available_sites = spec.get("sites") or []
        if session_status()["authorized"]:
            available_sites = available_sites + sites.registered(spec)
        return jsonify(**{**spec, "sites": available_sites, "nodes": [public_node(k) for k in nodes],
                          "catalog": catalog_records, "catalog_error": catalog_error,
                          "mode": "integrado" if integrated else "linux" if linux else "fixture" if fixture else "lab"})

    @app.post("/api/sites")
    def create_site():
        authorized()
        name = data_fields({"name"}, {"name"})["name"]
        try:
            site = sites.create(spec, name)
        except settings.SetupError:
            raise
        except sites.Conflict as exc:
            abort(409, description=str(exc))
        except ValueError as exc:
            abort(400, description=str(exc))
        except OSError:
            abort(409, description="Confira o arquivo privado de sites.")
        return jsonify(site=site), 201

    @app.post("/api/inventory")
    @app.post("/api/inventory/<key>")
    def change_inventory(key=None):
        authorized()
        body = data_fields(inventory.FIELDS, inventory.FIELDS)
        added_sites = sites.registered(spec)
        valid_sites = {row["id"] for row in (spec.get("sites") or []) + added_sites}
        networks = inventory_networks | {site["id"]: approved_networks for site in added_sites}
        try:
            record = inventory.change(body, nodes, valid_sites, networks, key)
        except KeyError:
            abort(404, description="Equipamento fora do inventário.")
        except (OSError, ValueError) as exc:
            if isinstance(exc, OSError):
                abort(409, description="Confira o arquivo privado do inventário.")
            abort(400, description=str(exc))
        return jsonify(node=public_node(key) if key in nodes else record), 201 if key is None else 200

    @app.post("/api/inventory/<key>/ssh")
    def update_inventory_ssh(key):
        authorized()
        node = get_node(key)
        if not integrated or key in linux_ids:
            abort(404, description="Matrícula por senha disponível somente para o IOS do laboratório.")
        body = data_fields({"username", "password"}, {"username", "password"})
        if any(not isinstance(value, str) for value in body.values()):
            abort(400, description="Confira o usuário SSH e a nova senha.")
        try:
            with device_locks[key]:
                inventory.update_ssh(node, body, settings.ios_state_dir())
                if terminal_manager is not None and key in terminal_ids:
                    terminal_manager.invalidate(key)
                with state_lock:
                    cache.pop(key, None)
                    obsolete = [token for token, value in previews.items() if value[2] == key]
                    for token in obsolete:
                        del previews[token]
        except settings.SetupError:
            raise
        except ValueError as exc:
            abort(400, description=str(exc))
        except OSError:
            abort(409, description="Confira os arquivos privados da matrícula.")
        return jsonify(ok=True)

    @app.get("/api/nodes/<key>")
    def node_details(key):
        node = public_node(key)
        with state_lock:
            snapshot = cache.get(key, {}).get("snapshot")
        return jsonify(node=node, snapshot=snapshot)

    @app.post("/api/unlock")
    def unlock():
        code = data_fields(("code",), ("code",))["code"]
        now = time.monotonic()
        with state_lock:
            while failed_unlocks and failed_unlocks[0] < now - 60:
                failed_unlocks.popleft()
            if len(failed_unlocks) >= 12:
                abort(429, description="Aguarde um minuto antes de autorizar outra vez.")
            if not isinstance(code, str) or not code.isascii() or not hmac.compare_digest(operator, code):
                failed_unlocks.append(now)
                abort(403, description="Código local inválido.")
            failed_unlocks.clear()
        session["operator_until"] = time.time() + 900
        return jsonify(ok=True, expires_in=900)

    @app.post("/api/nodes/<key>/read")
    def read_node(key):
        node = get_node(key)
        data_fields(())
        with device_locks[key]:
            try:
                target = resolve(node)
            except settings.SetupError:
                with state_lock:
                    cache.pop(key, None)
                raise
            snapshot = record(key, target)
        return jsonify(snapshot=snapshot, node=public_node(key))

    @app.post("/api/nodes/<key>/running")
    def full_running(key):
        authorized()
        data_fields(())
        target = resolve(get_node(key))
        with device_locks[key]:
            if key in linux_ids:
                return jsonify(linux_driver.full_running(target))
            result = ios.console(target, "running")
        return jsonify(**result, source=result["command"], simulated=fixture)

    @app.post("/api/nodes/<key>/save")
    def save_running(key):
        authorized()
        node = get_node(key)
        if key in linux_ids:
            abort(404, description="Esta ação usa a NVRAM de um IOS cadastrado.")
        revision = data_fields({"revision"}, {"revision"})["revision"]
        with device_locks[key]:
            with state_lock:
                observed = cache.get(key, {}).get("snapshot") or {}
                if not isinstance(revision, str) or observed.get("revision") != revision:
                    abort(409, description="Leia o equipamento antes de confirmar o salvamento.")
            return jsonify(ios.save_running(resolve(node), revision))

    @app.post("/api/nodes/<key>/terminal")
    def device_terminal(key):
        authorized()
        node = get_node(key)
        if terminal_manager is None or key not in terminal_ids:
            abort(404, description="Esta caixa usa a CLI de consulta.")
        body = data_fields({"action", "terminal", "input"}, {"action"})
        action = body["action"]
        owner = session["nonce"]
        if action == "open" and body.keys() == {"action"}:
            try:
                target = resolve(node)
                result = terminal_manager.open(owner, target)
                return jsonify(terminal=result["terminal_id"], output=result["output"], active=not result["closed"],
                               input_blocked=result["input_blocked"])
            except terminal.TerminalError as exc:
                abort(exc.status_code, description=exc.message)
        session_id = body.get("terminal")
        if not isinstance(session_id, str) or not 20 <= len(session_id) <= 128 or not session_id.isascii():
            abort(400, description="Sessão de terminal inválida.")
        try:
            if action == "close" and body.keys() == {"action", "terminal"}:
                terminal_manager.close(owner, key, session_id)
                return jsonify(output="", active=False)
            if action != "exchange" or body.keys() - {"action", "terminal", "input"}:
                abort(400, description="Informe uma ação de terminal válida.")
            text = body.get("input", "")
            if not isinstance(text, str) or len(text) > 4096:
                abort(400, description="Entrada de terminal inválida.")
            if text:
                terminal_manager.send(owner, key, session_id, text)
                with state_lock:
                    cache.pop(key, None)
                    obsolete = [token for token, value in previews.items() if value[2] == key]
                    for token in obsolete:
                        del previews[token]
            result = terminal_manager.poll(owner, key, session_id)
            return jsonify(output=result["output"], active=not result["closed"], input_blocked=result["input_blocked"])
        except terminal.TerminalError as exc:
            abort(exc.status_code, description=exc.message)

    @app.post("/api/nodes/<key>/validate")
    @app.post("/api/nodes/<key>/preview")
    def preview(key):
        op = desired()
        node = get_node(key)
        driver, _ = backend(key)
        with device_locks[key]:
            target = resolve(node)
            plan = driver.prepare(target, op)
            outward = {k: plan[k] for k in ("revision", "observed_revision", "observed_at", "patch", "rows", "hostname", "serial", "rpc", "netconf_session_id") if k in plan}
            if request.path.endswith("/preview"):
                token = secrets.token_urlsafe(32)
                with state_lock:
                    now = time.monotonic()
                    expired = [k for k, v in previews.items() if v[0] < now or v[1:3] == (session["nonce"], key)]
                    for old in expired:
                        del previews[old]
                    if len(previews) >= 512:
                        abort(429, description="Há muitas prévias pendentes. Aguarde a expiração.")
                    previews[token] = (now + 300, session["nonce"], key, op, plan["revision"])
                outward.update(token=token, expires_in=300)
        return jsonify(outward)

    @app.post("/api/nodes/<key>/apply")
    def apply(key):
        authorized()
        node = get_node(key)
        payload = data_fields(("token", "save"), ("token", "save"))
        token = payload["token"]
        if not isinstance(token, str) or len(token) > 80 or type(payload["save"]) is not bool:
            abort(400, description="Confirme uma prévia válida e escolha se deseja salvar.")
        driver, _ = backend(key)
        with device_locks[key]:
            with state_lock:
                plan = previews.get(token)
                if not plan or plan[0] <= time.monotonic() or plan[1:3] != (session["nonce"], key):
                    abort(409, description="Prévia expirada ou de outra caixa. Releia e gere outra.")
                del previews[token]
                cache.pop(key, None)
            target = resolve(node)
            result = driver.apply(target, plan[3], plan[4], save=payload["save"])
        return jsonify({k: result[k] for k in ("status", "message", "rows", "patch", "hostname", "serial",
                                               "revision", "saved", "persistence", "details", "rpc", "netconf_session_id", "evidence_type") if k in result})

    @app.route("/api/nodes/<key>/backups", methods=["GET", "POST"])
    def backups(key):
        if request.method == "POST":
            authorized()
        target = resolve(get_node(key))
        _, storage = backend(key)
        if request.method == "GET":
            return jsonify(backups=storage.list_backups(target))
        fields = data_fields(("source",), ("source",))
        if fields["source"] not in ("running", "startup"):
            abort(400, description="Selecione running ou startup.")
        with device_locks[key]:
            result = storage.capture(target, fields["source"])
        return jsonify(backup=result), 201

    @app.post("/api/nodes/<key>/compare")
    def compare(key):
        target = resolve(get_node(key))
        fields = data_fields(("backup_id",), ("backup_id",))
        _, storage = backend(key)
        with device_locks[key]:
            return jsonify(storage.compare_backup(target, fields["backup_id"]))

    from .inspection import register_routes
    register_routes(app, backend=backend, resolve=resolve, get_node=get_node, authorized=authorized,
                    data_fields=data_fields, device_locks=device_locks, is_fixture=fixture)
    return app


def serve(app, default_port=5192):
    app.run(host="127.0.0.1", port=int(os.environ.get("CAMPUS_PORT", default_port)),
            debug=False, threaded=True, use_reloader=False)


if __name__ == "__main__":
    os.umask(0o077)
    serve(create_app())
