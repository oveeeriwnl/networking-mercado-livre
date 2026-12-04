"""Entrada da conta local. Somente o lançador com acesso ao estado privado emite convites."""
from collections import deque
from contextlib import contextmanager
import hashlib
import hmac
import json
import os
import re
import secrets
import stat
import threading
import time

from flask import abort, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from . import settings
from .local_session import BoundLoopback, SESSION_SECONDS

TICKET_LIFE = 90
HANDOFF_LIFE = 30
HEX = re.compile(r"[0-9a-f]{64}")


def inbox(port):
    if not 1 <= port <= 65535:
        raise settings.SetupError("Porta local inválida.")
    folder = settings.state_dir() / f".banca-{port}"
    folder.mkdir(mode=0o700, exist_ok=True)
    info = folder.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise settings.SetupError("A pasta de entrada deve ser privada da conta local.")
    return folder


def write_new(path, content):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    with os.fdopen(os.open(path, flags, 0o600), "w", encoding="utf8") as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())


def issue_launcher(port):
    """Usado só por processo da conta local. O único retorno é o caminho, nunca o ticket."""
    folder = inbox(port)
    epoch = settings.private_text(folder / "instancia")
    if not HEX.fullmatch(epoch):
        raise settings.SetupError("Inicie o portal da banca antes de abrir o atalho.")
    ticket = secrets.token_hex(32)
    digest = hashlib.sha256(ticket.encode("ascii")).hexdigest()
    receipt = folder / (digest + ".convite")
    page = folder / (digest + ".html")
    write_new(receipt, json.dumps([epoch, time.monotonic() + TICKET_LIFE]))
    # O Chrome abre este arquivo 0600 da conta WSL em navegação de topo. A barra de
    # endereço e o histórico contêm somente caminhos públicos ou o hash irreversível.
    document = f"""<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<meta name="referrer" content="no-referrer"><title>Abrir Atlas Banca</title>
<form method="post" action="http://127.0.0.1:{port}/banca/receber" autocomplete="off">
<input type="hidden" name="convite" value="{ticket}">
<button>Entrar no Atlas Campus</button></form><script>document.forms[0].submit()</script></html>"""
    try:
        write_new(page, document)
    except Exception:
        receipt.unlink(missing_ok=True)
        raise
    return page


class BenchSessions(BoundLoopback):
    transparent = False

    def __init__(self):
        self.bound = None
        self.lock = threading.Lock()
        self.handoffs = {}
        self.failures = deque(maxlen=8)
        self.epoch = secrets.token_hex(32)

    @contextmanager
    def running(self, listener):
        self.bind(listener)
        self.folder = inbox(self.bound[1])
        # O socket TCP já garante um só servidor para esta porta. Uma instância nova
        # invalida todos os convites anteriores, mesmo após queda abrupta.
        epoch_file = self.folder / "instancia"
        write_new(self.folder / self.epoch, self.epoch)
        os.replace(self.folder / self.epoch, epoch_file)
        stop = threading.Event()

        def cleanup():
            while not stop.wait(15):
                self.expire_files()

        worker = threading.Thread(target=cleanup, daemon=True)
        worker.start()
        try:
            yield
        finally:
            stop.set()
            worker.join()
            epoch_file.unlink(missing_ok=True)
            self.expire_files(all_files=True)

    def expire_files(self, all_files=False):
        # A página temporária perde utilidade em 90 s mesmo se o processo for morto.
        for path in self.folder.iterdir():
            if path.suffix not in {".html", ".convite"} or not HEX.fullmatch(path.stem):
                continue
            try:
                if all_files or time.time() - path.stat().st_mtime > TICKET_LIFE + 5:
                    path.unlink(missing_ok=True)
            except FileNotFoundError:
                pass

    def status(self):
        left = max(0, int(session.get("banca_until", 0) - time.time()))
        return dict(mode="banca", authorized=left > 0 and self.direct(request), expires_in=left)

    def document_entry(self):
        return (self.direct_peer(request) and request.headers.get("Origin") == "null"
                and request.host == f"127.0.0.1:{self.bound[1]}"
                and request.headers.get("Sec-Fetch-Mode") == "navigate"
                and request.headers.get("Sec-Fetch-Dest") == "document"
                and request.mimetype == "application/x-www-form-urlencoded"
                and not request.args)

    def receive(self, ticket):
        if not isinstance(ticket, str) or not HEX.fullmatch(ticket):
            return False
        name = hashlib.sha256(ticket.encode("ascii")).hexdigest()
        with self.lock:
            path = self.folder / (name + ".convite")
            try:
                epoch, until = json.loads(settings.private_text(path))
                path.unlink()
            except (FileNotFoundError, ValueError, OSError):
                return False
            (self.folder / (name + ".html")).unlink(missing_ok=True)
            now = time.monotonic()
            if not hmac.compare_digest(epoch, self.epoch) or not now < until <= now + TICKET_LIFE:
                return False
            self.handoffs = {key: end for key, end in self.handoffs.items() if end > now}
            if len(self.handoffs) >= 256:
                return False
            session.clear()
            session["nonce"] = secrets.token_urlsafe(32)
            self.handoffs[session["nonce"]] = now + HANDOFF_LIFE
            return True

    def redeem(self):
        with self.lock:
            return self.handoffs.pop(session["nonce"], 0) > time.monotonic()

    def password_ok(self, password):
        if not isinstance(password, str) or not 1 <= len(password) <= 256:
            return False
        with self.lock:
            now = time.monotonic()
            while self.failures and self.failures[0] < now - 60:
                self.failures.popleft()
            if len(self.failures) >= self.failures.maxlen:
                abort(429, description="Aguarde um minuto para tentar novamente.")
            try:
                verifier = settings.private_text(settings.state_dir() / ".banca-senha")
            except FileNotFoundError:
                return False
            if not check_password_hash(verifier, password):
                self.failures.append(now)
                return False
            self.failures.clear()
            return True


class WindowsBenchSessions(BenchSessions):
    """A sessão depende da autorização nativa do mediador para cada requisição."""
    transparent = True

    def __init__(self, public_port):
        super().__init__()
        self.public_host = f"127.0.0.1:{public_port}"
        state = settings.state_dir()
        path = state / ".broker-local-key"
        try:
            write_new(path, secrets.token_hex(32))
        except FileExistsError:
            pass
        self.key = settings.private_text(path, state)
        if not HEX.fullmatch(self.key):
            raise settings.SetupError("Confira a chave privada do mediador Windows.")

    @contextmanager
    def running(self, listener):
        self.bind(listener)
        if self.public_host == f"127.0.0.1:{self.bound[1]}":
            raise settings.SetupError("O mediador Windows requer uma porta interna separada.")
        yield

    def direct(self, req):
        proof = req.headers.get("X-Atlas-Local-Broker", "")
        if not HEX.fullmatch(proof) or not hmac.compare_digest(self.key, proof):
            return False
        origin = req.headers.get("Origin")
        return (self.direct_peer(req, public_host=self.public_host)
                and req.headers.get("Sec-Fetch-Site") in (None, "none", "same-origin")
                and (origin == f"http://{self.public_host}"
                     or (origin is None and req.method in ("GET", "HEAD"))))

    def admit(self):
        if request.method in ("GET", "HEAD") and not self.status()["authorized"]:
            session.clear()
            session["nonce"] = secrets.token_urlsafe(32)
            session["banca_until"] = time.time() + SESSION_SECONDS
            session.permanent = True


def install_routes(app, manager, *, start_on_bench=False, local_visit=False):
    if manager.transparent:
        @app.get("/entrar")
        @app.get("/banca/operador")
        def bench_login_page():
            return redirect(url_for("index"))

        return

    def page(kind):
        session.setdefault("nonce", secrets.token_urlsafe(32))
        return render_template("banca_login.html", csrf_token=session["nonce"], kind=kind,
                               start_on_bench=start_on_bench,
                               password_configured=kind == "login" and (settings.state_dir() / ".banca-senha").is_file())

    @app.post("/banca/receber")
    def bench_receive():
        if (not manager.document_entry() or list(request.form) != ["convite"]
                or len(request.form.getlist("convite")) != 1 or not manager.receive(request.form["convite"])):
            abort(403, description="Convite indisponível. Abra novamente o atalho Abrir Atlas Banca.")
        return page("handoff")

    def operator_entry():
        if manager.status()["authorized"]:
            return redirect(url_for("index"))
        return page("login")

    @app.get("/entrar")
    def bench_login_page():
        if local_visit:
            return redirect(url_for("index", _anchor="bancada"))
        return operator_entry()

    if local_visit:
        app.add_url_rule("/banca/operador", "bench_operator_entry", operator_entry)

    @app.post("/api/banca/entrar")
    def bench_login():
        body = request.get_json()
        if set(body) == {"senha"}:
            valid = manager.password_ok(body["senha"])
        else:
            valid = body == {} and manager.redeem()
        if not valid:
            abort(403, description="Entrada recusada. Use seu atalho ou a senha da aplicação definida no preparo.")
        session.clear()
        session["nonce"] = secrets.token_urlsafe(32)
        session["banca_until"] = time.time() + SESSION_SECONDS
        session.permanent = True
        return jsonify(ok=True)
