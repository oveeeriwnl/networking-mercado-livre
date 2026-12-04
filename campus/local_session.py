"""Aprovação local por sessão, exclusiva do servidor da demonstração sintética."""
from dataclasses import dataclass
import hmac
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import threading
import time

from . import settings

PENDING_SECONDS = 180
SESSION_SECONDS = 8 * 3600
REFERENCE = re.compile(r"[A-F0-9]{4}-[A-F0-9]{6}")


def directory():
    root = settings.state_dir()
    marker = root / ".campus-fixture"
    if not marker.is_file() or marker.is_symlink():
        raise settings.SetupError("Esta área não foi preparada pela demonstração.")
    path = root / "aprovacoes"
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise settings.SetupError("A área de aprovação precisa ser privada do operador (0700).")
    return path


def approve(reference=None):
    """Usa o filesystem da conta local. Esta operação nunca é exposta por HTTP."""
    folder = directory()
    now = time.time()
    if reference is None:
        if not os.isatty(0):
            raise settings.SetupError("Para confirmar sem referência, use um terminal local interativo.")
        pending = []
        for path in folder.glob("*.pedido"):
            try:
                age = now - path.stat().st_mtime
            except FileNotFoundError:
                continue  # Outro terminal confirmou enquanto a lista era formada.
            if REFERENCE.fullmatch(path.stem) and 0 <= age < PENDING_SECONDS:
                pending.append(path.stem)
        if len(pending) != 1:
            raise settings.SetupError("É necessária exatamente uma solicitação ativa para a confirmação interativa.")
        reference = pending[0]
        print(f"Compare com a referência na janela do Atlas aberta nesta máquina: {reference}")
        if input("Aprovar essa mesma sessão de demonstração? [s/N] ").strip().lower() != "s":
            return False
    if not REFERENCE.fullmatch(reference):
        raise settings.SetupError("Referência de sessão inválida.")
    path = folder / (reference + ".pedido")
    try:
        text = settings.private_text(path)
        if not re.fullmatch(r"[0-9a-f]{64}", text) or not 0 <= time.time() - path.stat().st_mtime < PENDING_SECONDS:
            raise settings.SetupError("Solicitação expirada. Solicite novamente no portal.")
        path.rename(path.with_suffix(".aprovado"))
    except FileNotFoundError:
        raise settings.SetupError("Solicitação ausente ou já confirmada. Confira o diretório da fixture.") from None
    return True


@dataclass(frozen=True)
class Pending:
    reference: str
    seal: str
    deadline: float


class BoundLoopback:
    bound = None

    def bind(self, listener):
        if self.bound is not None or listener.family != socket.AF_INET or listener.getsockname()[0] != "127.0.0.1":
            raise settings.SetupError("O pareamento requer servidor próprio em 127.0.0.1.")
        if not listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN):
            raise settings.SetupError("O pareamento requer um socket em escuta.")
        self.bound = listener.getsockname()

    def direct_peer(self, req, *, public_host=None):
        sock = req.environ.get("werkzeug.socket")
        if not self.bound or not isinstance(sock, socket.socket) or sock.family != socket.AF_INET:
            return False
        try:
            if sock.getsockname() != self.bound or sock.getpeername()[0] != "127.0.0.1":
                return False
        except OSError:
            return False
        forwarded = any(k.lower() in {"forwarded", "via", "x-real-ip"} or k.lower().startswith("x-forwarded-")
                        for k in req.headers.keys())
        hosts = {f"{host}:{self.bound[1]}" for host in ("localhost", "127.0.0.1")}
        if self.bound[1] == 80:
            hosts.update(("localhost", "127.0.0.1"))
        if public_host is not None:
            hosts = {public_host}
        return not forwarded and req.remote_addr == "127.0.0.1" and req.host.lower() in hosts

    def direct(self, req):
        origin = req.headers.get("Origin")
        return (self.direct_peer(req)
                and req.headers.get("Sec-Fetch-Site") not in ("same-site", "cross-site")
                and (origin == f"http://{req.host}" or (origin is None and req.method == "GET")))


class LocalSessions(BoundLoopback):
    def __init__(self):
        self.directory = directory()
        self.bound = None
        self.lock = threading.Lock()
        self.pending = {}
        self.grants = {}
        for p in self.directory.iterdir():
            if p.suffix in {".pedido", ".aprovado"} and REFERENCE.fullmatch(p.stem):
                try:
                    if time.time() - p.stat().st_mtime >= PENDING_SECONDS:
                        p.unlink(missing_ok=True)
                except FileNotFoundError:
                    pass

    def discard(self, nonce):
        record = self.pending.pop(nonce)
        for suffix in (".pedido", ".aprovado"):
            (self.directory / (record.reference + suffix)).unlink(missing_ok=True)

    def purge(self, now):
        for nonce, record in list(self.pending.items()):
            if record.deadline <= now:
                self.discard(nonce)
        self.grants = {key: end for key, end in self.grants.items() if now < end}

    def request(self, nonce):
        with self.lock:
            now = time.monotonic()
            self.purge(now)
            if nonce not in self.pending:
                if len(self.pending) + len(self.grants) >= 128:
                    raise settings.SetupError("Aguarde a expiração das sessões pendentes antes de solicitar outra.")
                label = secrets.token_hex(5).upper()
                ref = label[:4] + "-" + label[4:]
                seal = secrets.token_hex(32)
                fd = os.open(self.directory / (ref + ".pedido"), os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w", encoding="ascii") as out:
                    out.write(seal)
                self.pending[nonce] = Pending(ref, seal, now + PENDING_SECONDS)
            record = self.pending[nonce]
            return dict(reference=record.reference, expires_in=max(1, int(record.deadline - now)))

    def remaining(self, nonce):
        with self.lock:
            now = time.monotonic()
            self.purge(now)
            record = self.pending.get(nonce)
            if record:
                try:
                    seal = settings.private_text(self.directory / (record.reference + ".aprovado"))
                except FileNotFoundError:
                    pass
                else:
                    self.discard(nonce)
                    if hmac.compare_digest(record.seal, seal):
                        self.grants[nonce] = now + SESSION_SECONDS
            return max(0, int(self.grants.get(nonce, 0) - now))
