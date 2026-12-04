"""Terminal manual do IOS. Cada canal e seu contexto Netmiko pertencem a um único thread."""
import codecs
import re
import secrets
import threading
import time

from . import ios


class TerminalError(Exception):
    def __init__(self, status_code, message):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


class _OutputFilter:
    """Oculta credenciais conhecidas e o restante de campos sensíveis sem quebrar prompts."""
    fields = ("password", "secret", "community", "key-string")

    def __init__(self, target):
        self.values = sorted({v for v in (target.get("password"), target.get("secret")) if v}, key=len, reverse=True)
        starts = "".join(v[0] for v in self.values) + "".join(w[0] + w[0].upper() for w in self.fields)
        self.starts = re.compile("[" + re.escape(starts) + "]")
        self.pending = ""
        self.previous = "\n"
        self.hidden = False
        self.line = ""
        self.input_blocked = False

    def _prompt(self, chunk):
        # Reconheça prompts curtos mesmo quando chegam em pacotes distintos.
        # Arquivos ou comandos longos não entram neste estado de reconhecimento.
        for piece in re.split(r"([\r\n])", chunk):
            if piece in ("\r", "\n"):
                self.line = ""
            elif piece and self.line is not None:
                if len(self.line) + len(piece) > 144:
                    self.line = None
                    continue
                self.line += piece
                if re.fullmatch(r"[ \t]*(?:password|senha)[ \t]*:[ \t]*", self.line, re.I):
                    self.input_blocked = True
                elif re.fullmatch(r"[A-Za-z0-9_.:-]{1,96}(?:\([A-Za-z0-9_-]+\))?[>#][ \t]*", self.line):
                    self.input_blocked = False

    def feed(self, text):
        self._prompt(text)
        text = self.pending + text
        self.pending = ""
        parts = []
        i = 0
        while i < len(text):
            if self.hidden:
                newline = re.search(r"[\r\n]", text[i:])
                if not newline:
                    break
                i += newline.start()
                self.hidden = False
            start = self.starts.search(text, i)
            if not start:
                parts.append(text[i:])
                self.previous = text[-1]
                break
            j = start.start()
            if i < j:
                parts.append(text[i:j])
                self.previous = text[j - 1]
            # Guarde o sufixo que pode ser início de um segredo no próximo recv().
            tail = text[j:]
            literal = next((v for v in self.values if tail.startswith(v)), None)
            if literal:
                parts.append("●")
                self.previous = literal[-1]
                i = j + len(literal)
                continue
            field = None
            could_be_field = False
            if self.previous in " \t\r\n#>:":
                for word in self.fields:
                    head = tail[:len(word)].lower()
                    if head == word and len(tail) > len(word) and tail[len(word)] in " \t:":
                        field = word
                        break
                    if len(tail) <= len(word) and word.startswith(head):
                        could_be_field = True
            if field:
                # Substitua inclusive o nome do campo. Ele pode conter uma credencial literal.
                parts.append("●")
                self.hidden = True
                self.previous = " "
                i = j + len(field) + 1
            elif could_be_field or any(v.startswith(tail) for v in self.values):
                self.pending = tail
                break
            else:
                parts.append(text[j])
                self.previous = text[j]
                i = j + 1
        return "".join(parts)


class _Console:
    def __init__(self, nonce, device_id):
        self.owner = (nonce, device_id)
        self.key = secrets.token_urlsafe(24)
        self.created = self.activity = time.monotonic()
        self.ready = threading.Event()
        self.stop = threading.Event()
        self.done = threading.Event()
        self.thread = None
        self.input = bytearray()
        self.output = []
        self.output_size = 0
        self.input_blocked = False
        self.reason = ""
        self.error = None
        self.budget = 16384
        self.calls = 64
        self.last_budget = self.created

    def drain(self):
        text = "".join(self.output)
        self.output.clear()
        self.output_size = 0
        return dict(output=text, closed=self.done.is_set() or self.stop.is_set(), reason=self.reason,
                    input_blocked=self.input_blocked)


class TerminalManager:
    def __init__(self, *, idle_seconds=60, max_seconds=300):
        self.idle_seconds = idle_seconds
        self.max_seconds = max_seconds
        self.lock = threading.RLock()
        self.sessions = {}
        self.stopped = False

    def _lookup(self, nonce, device_id, terminal_id):
        entry = self.sessions.get(terminal_id) if isinstance(terminal_id, str) else None
        if entry is None or entry.owner != (nonce, device_id):
            raise TerminalError(404, "Sessão de terminal não encontrada para este operador e equipamento.")
        return entry

    def open(self, nonce, target):
        if not isinstance(nonce, str) or not nonce or target.get("fixture") or target.get("evidence_type") != "lab":
            raise TerminalError(403, "O terminal manual exige um alvo Cisco de laboratório autorizado.")
        entry = _Console(nonce, target["id"])
        with self.lock:
            if self.stopped:
                raise TerminalError(503, "O gerenciador de terminais está encerrado.")
            active = [s for s in self.sessions.values() if not s.done.is_set()]
            if any(s.owner[0] == nonce for s in active):
                raise TerminalError(409, "Encerre o terminal já aberto nesta sessão do operador.")
            if len(active) >= 4:
                raise TerminalError(429, "Os quatro terminais locais estão ocupados.")
            # Retenha no máximo quatro resultados finais para o último poll de cada canal.
            finished = [s for s in self.sessions.values() if s.done.is_set()]
            for old in finished[:-3]:
                self.sessions.pop(old.key)
            self.sessions[entry.key] = entry
            entry.thread = threading.Thread(target=self._run, args=(entry, target), name="atlas-ios-terminal", daemon=True)
            entry.thread.start()
        if not entry.ready.wait(65):
            self._stop(entry, "abertura_expirada")
            raise TerminalError(504, "Tempo esgotado ao abrir a sessão SSH.")
        with self.lock:
            if entry.error:
                raise TerminalError(*entry.error)
            if entry.stop.is_set():
                raise TerminalError(409, "A sessão foi encerrada durante a abertura.")
            return dict(terminal_id=entry.key, idle_seconds=self.idle_seconds, max_seconds=self.max_seconds, **entry.drain())

    def _append(self, entry, text, input_blocked=False):
        with self.lock:
            if input_blocked and not entry.input_blocked:
                entry.input.clear()
            entry.input_blocked = input_blocked
            if not text or entry.stop.is_set():
                return
            size = len(text.encode("utf-8"))
            if entry.output_size + size > 256 * 1024:
                self._stop(entry, "saida_acima_do_limite")
                return
            entry.output.append(text)
            entry.output_size += size

    def _stop(self, entry, reason):
        with self.lock:
            if not entry.stop.is_set():
                entry.reason = reason
                entry.stop.set()
            entry.input.clear()

    def _run(self, entry, target):
        try:
            with ios.session(target) as cli:
                if getattr(cli, "evidence_type", "cisco_ios") != "cisco_ios":
                    raise TerminalError(403, "O canal conectado não é uma sessão de IOS do laboratório.")
                ident = ios.identity(cli, target)
                ios.authorized(ident)
                if not ident.get("hostkey_sha256"):
                    raise TerminalError(403, "O equipamento não apresentou identidade SSH verificável.")
                scrub = _OutputFilter(target)
                channel = cli.remote_conn
                # A abertura identifica o prompt por Netmiko antes de entregar o canal manual.
                self._append(entry, scrub.feed(ios.cli_prompt(cli)))
                transport = getattr(channel, "transport", None)
                if transport is not None:
                    transport.set_hexdump(False)
                channel.settimeout(0.5)
                decode = codecs.getincrementaldecoder("utf-8")(errors="replace")
                with self.lock:
                    entry.activity = time.monotonic()
                    entry.ready.set()
                while not entry.stop.is_set():
                    now = time.monotonic()
                    if now - entry.created >= self.max_seconds or now - entry.activity >= self.idle_seconds:
                        self._stop(entry, "prazo_total" if now - entry.created >= self.max_seconds else "inatividade")
                        break
                    if channel.closed and not channel.recv_ready():
                        self._stop(entry, "canal_encerrado")
                        break
                    readable = channel.recv_ready()
                    if readable:
                        chunk = channel.recv(8192)
                        if not chunk:
                            self._stop(entry, "canal_encerrado")
                            break
                        safe = scrub.feed(decode.decode(chunk))
                        self._append(entry, safe, scrub.input_blocked)
                    # Um invalidate()/close() que retornou já cancelou a fila não enviada.
                    with self.lock:
                        if not entry.stop.is_set() and entry.input and not channel.closed and channel.send_ready():
                            try:
                                sent = channel.send(bytes(entry.input[:4096]))
                            except TimeoutError:
                                sent = None
                            if sent == 0:
                                self._stop(entry, "canal_encerrado")
                                break
                            if sent:
                                del entry.input[:sent]
                    if not readable:
                        entry.stop.wait(0.025)
                # Nenhum sufixo pendente do filtro é publicado ao fechar o canal.
                channel.close()
        except Exception as exc:
            with self.lock:
                if not entry.ready.is_set():
                    if isinstance(exc, ios.IOSFault):
                        entry.error = (409 if exc.status in ("identidade", "ocupado") else 502, exc.message)
                    elif isinstance(exc, TerminalError):
                        entry.error = (exc.status_code, exc.message)
                    else:
                        entry.error = (502, "Não foi possível abrir o canal do equipamento autorizado.")
                self._stop(entry, "falha_no_canal")
        finally:
            with self.lock:
                entry.done.set()
                entry.ready.set()

    def poll(self, nonce, device_id, terminal_id):
        with self.lock:
            entry = self._lookup(nonce, device_id, terminal_id)
            result = entry.drain()
            if entry.done.is_set():
                self.sessions.pop(entry.key)
            return result

    def send(self, nonce, device_id, terminal_id, text):
        with self.lock:
            entry = self._lookup(nonce, device_id, terminal_id)
            if entry.stop.is_set() or entry.done.is_set():
                raise TerminalError(410, "O canal foi encerrado.")
            if not isinstance(text, str) or not 1 <= len(text) <= 4096 or any(
                    not (c.isprintable() or c in "\t\r\n\b\x7f\x03") for c in text):
                raise TerminalError(400, "Envie texto ou uma tecla de terminal suportada.")
            if entry.input_blocked and text != "\x03":
                raise TerminalError(403, "A CLI solicitou credencial. Envie Ctrl+C ou encerre o terminal.")
            data = text.encode("utf-8")
            if len(data) > 4096:
                raise TerminalError(413, "O envio de terminal excede 4096 bytes.")
            now = time.monotonic()
            if now - entry.created >= self.max_seconds or now - entry.activity >= self.idle_seconds:
                self._stop(entry, "prazo_total" if now - entry.created >= self.max_seconds else "inatividade")
                raise TerminalError(410, "O prazo deste terminal terminou.")
            elapsed = now - entry.last_budget
            entry.budget = min(16384, entry.budget + elapsed * 8192)
            entry.calls = min(64, entry.calls + elapsed * 64)
            entry.last_budget = now
            if entry.calls < 1 or len(data) > entry.budget or len(entry.input) + len(data) > 16384:
                raise TerminalError(429, "Aguarde o envio dos dados anteriores ao equipamento.")
            entry.calls -= 1
            entry.budget -= len(data)
            entry.input.extend(data)
            entry.activity = now
            return dict(accepted=len(data), closed=False)

    def close(self, nonce, device_id, terminal_id):
        with self.lock:
            entry = self._lookup(nonce, device_id, terminal_id)
            self._stop(entry, "encerramento_manual")
        return dict(closed=True)

    def invalidate(self, device_id):
        with self.lock:
            for entry in self.sessions.values():
                if entry.owner[1] == device_id:
                    self._stop(entry, "credencial_alterada")
                    entry.drain()

    def shutdown(self):
        with self.lock:
            self.stopped = True
            entries = list(self.sessions.values())
            for entry in entries:
                self._stop(entry, "portal_encerrado")
        for entry in entries:
            entry.thread.join(timeout=1)
