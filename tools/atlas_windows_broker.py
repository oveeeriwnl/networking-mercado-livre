"""Mediação HTTP exclusiva do Atlas em loopback Windows, vinculada à conta que inicia o processo."""
import argparse
from contextlib import closing
import ctypes as C
from ctypes import wintypes as W
import hmac
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path, PureWindowsPath
import re
import socket
import struct
import subprocess
import sys
from urllib.parse import unquote, urlsplit


CAPABILITY = "X-Atlas-Local-Broker"
TOKEN = re.compile(r"[!#$%&'*+.^_\x60|~0-9A-Za-z-]+")
KEY = re.compile(r"[0-9a-f]{64}")
REQUEST_HEADERS = frozenset((
    "host", "origin", "cookie", "content-type", "accept", "accept-language", "user-agent",
    "x-noc-token", "if-none-match", "if-modified-since", "range", "if-range",
    "sec-fetch-site", "sec-fetch-mode", "sec-fetch-dest", "sec-fetch-user",
))
HOP = frozenset(("connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
                 "proxy-connection", "te", "trailer", "transfer-encoding", "upgrade"))


class WinPeers:
    """Consulta a linha ESTABLISHED nas duas pontas do handle, apenas no loopback deste host."""
    def __init__(self):
        if os.name != "nt":
            raise OSError("O transporte de produção requer Windows.")
        self.ip = C.WinDLL("iphlpapi", use_last_error=True)
        self.adv = C.WinDLL("advapi32", use_last_error=True)
        self.kernel = C.WinDLL("kernel32", use_last_error=True)
        def proc(dll, name, result, *args):
            func = getattr(dll, name)
            func.restype, func.argtypes = result, args
            return func
        self.table = proc(self.ip, "GetExtendedTcpTable", W.DWORD, C.c_void_p, C.POINTER(W.DWORD),
                          W.BOOL, W.ULONG, W.DWORD, W.ULONG)
        self.open_process = proc(self.kernel, "OpenProcess", W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
        self.close = proc(self.kernel, "CloseHandle", W.BOOL, W.HANDLE)
        self.open_token = proc(self.adv, "OpenProcessToken", W.BOOL, W.HANDLE, W.DWORD, C.POINTER(W.HANDLE))
        self.token_info = proc(self.adv, "GetTokenInformation", W.BOOL, W.HANDLE, W.DWORD, C.c_void_p,
                               W.DWORD, C.POINTER(W.DWORD))
        self.valid_sid = proc(self.adv, "IsValidSid", W.BOOL, C.c_void_p)
        self.sid_size = proc(self.adv, "GetLengthSid", W.DWORD, C.c_void_p)
        self.image_name = proc(self.kernel, "QueryFullProcessImageNameW", W.BOOL, W.HANDLE, W.DWORD,
                               W.LPWSTR, C.POINTER(W.DWORD))
        current = proc(self.kernel, "GetCurrentProcess", W.HANDLE)
        self.account = self._sid(current())
        win = Path(os.environ["SystemRoot"])
        self.relays = {Path(os.environ["ProgramFiles"]) / "WSL" / "wslrelay.exe",
                       win / "System32" / "lxss" / "tools" / "wslhost.exe"}

    def _sid(self, process):
        token = W.HANDLE()
        if not self.open_token(process, 0x0008, C.byref(token)):  # TOKEN_QUERY
            raise OSError("Consulta do proprietário recusada.")
        try:
            size = W.DWORD()
            self.token_info(token, 1, None, 0, C.byref(size))  # TokenUser
            if not 0 < size.value <= 65536:
                raise OSError("Proprietário indisponível.")
            blob = C.create_string_buffer(size.value)
            if not self.token_info(token, 1, blob, size, C.byref(size)):
                raise OSError("Leitura do proprietário recusada.")
            sid = C.c_void_p.from_buffer(blob).value
            if not sid or not self.valid_sid(sid):
                raise OSError("Proprietário inválido.")
            return C.string_at(sid, self.sid_size(sid))
        finally:
            self.close(token)

    def _image(self, process):
        size = W.DWORD(32768)
        buf = C.create_unicode_buffer(size.value)
        if not self.image_name(process, 0, buf, C.byref(size)):
            raise OSError("Imagem do relay indisponível.")
        return Path(buf.value)

    def _owner(self, peer, local):
        if peer[0] != "127.0.0.1" or local[0] != "127.0.0.1":
            return None
        length = W.DWORD()
        for _ in range(5):
            buf = C.create_string_buffer(length.value) if length.value else None
            error = self.table(buf, C.byref(length), False, socket.AF_INET, 5, 0)  # TCP_TABLE_OWNER_PID_ALL
            if error == 122:  # ERROR_INSUFFICIENT_BUFFER, inclusive se a tabela cresceu.
                continue
            if error or buf is None:
                return None
            count = struct.unpack_from("<I", buf)[0]
            if count > (len(buf) - 4) // 24:
                return None
            loopback = struct.unpack("<I", socket.inet_aton("127.0.0.1"))[0]
            needed = (5, loopback, socket.htons(peer[1]), loopback, socket.htons(local[1]))
            owners = [row[5] for row in struct.iter_unpack("<6I", buf.raw[4:4 + count * 24])
                      if (row[0], row[1], row[2] & 65535, row[3], row[4] & 65535) == needed]
            return owners[0] if len(owners) == 1 else None
        return None

    def _check(self, conn, *, relay):
        peer, local = conn.getpeername(), conn.getsockname()
        pid = self._owner(peer, local)
        if not pid:
            return False
        handle = self.open_process(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            if not hmac.compare_digest(self.account, self._sid(handle)):
                return False
            if relay and self._image(handle) not in self.relays:
                return False
            return self._owner(peer, local) == pid
        except OSError:
            return False
        finally:
            self.close(handle)

    def client(self, conn):
        return self._check(conn, relay=False)

    def backend(self, conn):
        return self._check(conn, relay=True)


class Refused(Exception):
    def __init__(self, status):
        self.status = status


def check_header(name, value):
    if not TOKEN.fullmatch(name) or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise Refused(400)


def safe_path(target):
    try:
        decoded = unquote(target, errors="strict")
        parsed = urlsplit(target)
    except (UnicodeError, ValueError):
        return False
    return (target.startswith("/") and decoded.startswith("/") and not decoded.startswith("//")
            and "\\" not in decoded and not parsed.netloc and not parsed.scheme and "#" not in target
            and not any(ord(ch) < 32 or ord(ch) == 127 for ch in decoded))


class BrokerServer(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True

    def __init__(self, address, backend_port, broker_key, *, peer_check=None, backend_check=None):
        if (address[0] != "127.0.0.1" or not 1 <= backend_port <= 65535 or address[1] == backend_port
                or not isinstance(broker_key, str) or not KEY.fullmatch(broker_key)):
            raise ValueError("Portas locais distintas e chave privada são obrigatórias.")
        if peer_check is None or backend_check is None:
            security = WinPeers()
            peer_check = peer_check or security.client
            backend_check = backend_check or security.backend
        self.peer_check, self.backend_check = peer_check, backend_check
        self.backend_port, self.broker_key = backend_port, broker_key
        super().__init__(address, Handler)
        self.public_host = f"127.0.0.1:{self.server_port}"
        self.origin = "http://" + self.public_host

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, address):
        pass  # Evita registrar exceções com caminho, cookie ou material de sessão.


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *unused):
        pass

    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def send_error(self, code, message=None, explain=None):
        self.close_connection = True
        body = f"HTTP {code}\n".encode("ascii")
        self.send_response_only(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if getattr(self, "command", None) != "HEAD":
            self.wfile.write(body)

    def handle_expect_100(self):
        self.send_error(417)
        return False

    def _request(self):
        # BaseHTTPRequestHandler normaliza um alvo começando com //; valide o alvo recebido.
        parts = self.requestline.split(" ")
        if len(parts) != 3 or parts[2] not in ("HTTP/1.1", "HTTP/1.0") or not safe_path(parts[1]) or parts[1] != self.path:
            raise Refused(400)
        seen = set()
        for name, value in self.headers.raw_items():
            check_header(name, value)
            lower = name.lower()
            if lower in seen:
                raise Refused(400)
            if (lower in {"forwarded", "via", "x-real-ip", "x-original-url", "x-rewrite-url"}
                    or lower.startswith(("x-atlas-", "x-forwarded-", "proxy-"))):
                raise Refused(403)
            if lower in {"transfer-encoding", "te", "trailer", "upgrade", "expect"}:
                raise Refused(400)
            seen.add(lower)
        if getattr(self.headers, "defects", None):
            raise Refused(400)
        if self.headers.get("Connection", "close").lower() not in {"close","keep-alive"}:
            raise Refused(400)
        if self.headers.get("Host") != self.server.public_host:
            raise Refused(403)
        read_only = self.command in ("GET", "HEAD")
        origin = self.headers.get("Origin")
        if (origin is not None or not read_only) and origin != self.server.origin:
            raise Refused(403)
        if self.headers.get("Sec-Fetch-Site", "none") not in {"same-origin", "none"}:
            raise Refused(403)
        referrer = self.headers.get("Referer")
        if referrer and not referrer.startswith(self.server.origin + "/"):
            raise Refused(403)
        value = self.headers.get("Content-Length", "0")
        if not re.fullmatch(r"[0-9]{1,10}", value):
            raise Refused(400)
        length = int(value)
        if length > 32768:
            raise Refused(413)
        if read_only and length:
            raise Refused(400)
        if not self.server.peer_check(self.connection):
            raise Refused(403)
        out = {name:value for name,value in self.headers.items() if name.lower() in REQUEST_HEADERS}
        out[CAPABILITY] = self.server.broker_key
        out["Connection"] = "close"
        if not read_only:
            out["Content-Length"] = str(length)
        return out, length

    def _response_headers(self, response):
        hop = set(HOP)
        for value in response.headers.get_all("Connection", []):
            hop.update(item.strip().lower() for item in value.split(","))
        lengths = response.headers.get_all("Content-Length", [])
        if len(lengths) > 1 or (lengths and (response.headers.get("Transfer-Encoding") or not lengths[0].isdigit())):
            raise Refused(502)
        result = []
        for name, value in response.getheaders():
            lower = name.lower()
            if lower in hop or lower.startswith("x-atlas-"):
                continue
            if self.server.broker_key in value or not TOKEN.fullmatch(name) or any(ord(c) < 32 or ord(c) == 127 for c in value):
                raise Refused(502)
            if lower == "location":
                location = value.removeprefix(self.server.origin) if value.startswith(self.server.origin + "/") else value
                if not safe_path(location.split("#", 1)[0]) or "\\" in value or value.startswith("//"):
                    raise Refused(502)
            result.append((name, value))
        return result

    def forward(self):
        self.close_connection = True
        started = False
        try:
            headers, length = self._request()
            body = self.rfile.read(length) if length else None
            if length and len(body) != length:
                raise Refused(400)
            with closing(http.client.HTTPConnection("127.0.0.1", self.server.backend_port, timeout=45)) as backend:
                backend.connect()
                backend.auto_open = False  # O segredo só segue no mesmo socket cujo relay acabamos de identificar.
                if not self.server.backend_check(backend.sock):
                    raise Refused(502)
                backend.request(self.command, self.path, body=body, headers=headers)
                upstream = backend.getresponse()
                response_headers = self._response_headers(upstream)
                if not 200 <= upstream.status <= 599:
                    raise Refused(502)
                self.send_response_only(upstream.status)
                for name,value in response_headers:
                    self.send_header(name,value)
                self.send_header("Connection","close")
                self.end_headers()
                started = True
                if self.command != "HEAD":
                    # O pequeno sufixo impede vazamento mesmo se o marcador vier entre dois blocos.
                    secret = self.server.broker_key.encode("ascii")
                    tail = b""
                    while chunk := upstream.read(65536):
                        joined = tail + chunk
                        if secret in joined:
                            raise Refused(502)
                        keep = min(len(secret)-1, len(joined))
                        self.wfile.write(joined[:-keep])
                        tail = joined[-keep:]
                    self.wfile.write(tail)
        except Refused as exc:
            if not started:
                self.send_error(exc.status)
        except (OSError, ValueError, http.client.HTTPException):
            if not started:
                self.send_error(502)

    do_GET = do_HEAD = do_POST = do_PATCH = do_PUT = do_DELETE = forward


# Abre o arquivo no WSL pelo descritor já verificado. A chave só trafega no pipe
# privado deste processo, nunca como argumento, log ou variável de ambiente.
_READ_PRIVATE = """import os, stat, sys
from pathlib import Path
p = Path(sys.argv[1])
if p.parent.resolve() != p.parent or not p.is_absolute() or p.name != ".broker-local-key":
    raise SystemExit(1)
directory = os.open(p.parent, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
try:
    meta = os.fstat(directory)
    if meta.st_uid != os.getuid() or stat.S_IMODE(meta.st_mode) != 0o700:
        raise SystemExit(1)
    fd = os.open(p.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        meta = os.fstat(stream.fileno())
        if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_nlink != 1
                or stat.S_IMODE(meta.st_mode) != 0o600 or not 64 <= meta.st_size <= 66):
            raise SystemExit(1)
        sys.stdout.buffer.write(stream.read(67))
finally:
    os.close(directory)
"""


def read_key(path):
    path = PureWindowsPath(path)
    parts = path.drive.removeprefix("\\\\").split("\\")
    if (not path.is_absolute() or len(parts) != 2 or parts[0].lower() not in {"wsl.localhost", "wsl$"}
            or not re.fullmatch(r"[a-zA-Z0-9._-]+", parts[1]) or ".." in path.parts
            or path.name != ".broker-local-key"):
        raise ValueError("Informe o caminho absoluto WSL do arquivo privado do broker.")
    win = Path(os.environ["SystemRoot"]) / "System32" / "wsl.exe"
    linux_path = "/" + "/".join(path.parts[1:])
    result = subprocess.run([str(win), "-d", parts[1], "--exec", "python3", "-I", "-", linux_path],
                            input=_READ_PRIVATE.encode("ascii"), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            creationflags=subprocess.CREATE_NO_WINDOW, timeout=10)
    if result.returncode or not re.fullmatch(b"[0-9a-f]{64}(?:\r?\n)?", result.stdout):
        raise ValueError("Arquivo de chave privado indisponível.")
    return result.stdout.rstrip(b"\r\n").decode("ascii")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--porta", type=int, default=5241)
    parser.add_argument("--backend-port", required=True, type=int)
    parser.add_argument("--key-file", required=True)
    opts = parser.parse_args()
    if os.name != "nt" or not 1 <= opts.porta <= 65535 or opts.porta == opts.backend_port:
        parser.error("Este serviço requer Windows e portas locais distintas.")
    try:
        key = read_key(opts.key_file)
    except (OSError, ValueError, subprocess.SubprocessError):
        if sys.stderr is not None:
            print("Chave do perfil WSL ausente, inválida ou sem acesso exclusivo.", file=sys.stderr)
        return 3
    try:
        with BrokerServer(("127.0.0.1", opts.porta), opts.backend_port, key) as broker:
            broker.serve_forever()
    except (OSError, ValueError):
        if sys.stderr is not None:
            print("Falha na identidade Windows ou na escuta exclusiva em loopback.", file=sys.stderr)
        return 4
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
