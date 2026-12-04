"""Administração do único switch IOS do laboratório. A UI nunca fornece o destino."""

import codecs
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import threading
from dataclasses import dataclass
from datetime import datetime, timezone

HOST = re.compile(r"[A-Za-z](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")
NAME = re.compile(r"[A-Za-z0-9_Çç-]+")
CLI_ERROR = re.compile(r"(?im)^[ \t]*(?:%|Error:|Failed:|Invalid input|Command rejected)")
CONFIG_PROMPT = r"(?m)^[\w.-]+\(config(?:-vlan)?\)#[ \t]*$"
EXEC_PROMPT = r"(?m)^[\w.-]+#[ \t]*$"
LOCK = threading.Lock()


class Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def validate(hostname, vlans, apply):
    if not isinstance(hostname, str) or not HOST.fullmatch(hostname):
        raise Problem("entrada", "Hostname inválido. Use até 63 caracteres ASCII, começando por letra.")
    if type(apply) is not bool or type(vlans) is not dict or not vlans:
        raise Problem("entrada", "Informe uma ação e ao menos uma VLAN.")
    names = set()
    for vid, name in vlans.items():
        if type(vid) is not int or not 2 <= vid <= 1001:
            raise Problem("entrada", "Use IDs de VLAN de 2 a 1001.")
        if not isinstance(name, str) or not NAME.fullmatch(name) or len(name.encode()) > 32:
            raise Problem("entrada", f"Nome inválido na VLAN {vid}. Limite de 32 bytes UTF-8.")
        if name.casefold() in names:
            raise Problem("entrada", "Os nomes pedidos devem ser únicos.")
        names.add(name.casefold())


def settings():
    required = ("SWITCH_HOST", "SWITCH_USERNAME", "SWITCH_PASSWORD", "SWITCH_KNOWN_HOSTS", "SWITCH_MGMT_VLAN")
    missing = [key for key in required if not os.environ.get(key)]
    if missing:
        raise Problem("ambiente", "Configure no servidor: " + ", ".join(missing))
    known = Path(os.environ["SWITCH_KNOWN_HOSTS"])
    if not known.is_absolute() or not known.is_file():
        raise Problem("ambiente", "SWITCH_KNOWN_HOSTS exige caminho absoluto para uma chave de host conferida.")
    try:
        host = str(ipaddress.IPv4Address(os.environ["SWITCH_HOST"]))
        port = int(os.environ.get("SWITCH_PORT", "22"))
        mgmt_vlan = int(os.environ["SWITCH_MGMT_VLAN"])
        if not (1 <= port <= 65535 and 1 <= mgmt_vlan <= 4094):
            raise ValueError
    except ValueError as exc:
        raise Problem("ambiente", "Confira SWITCH_HOST (IPv4), SWITCH_PORT e SWITCH_MGMT_VLAN.") from exc
    return mgmt_vlan, dict(
        device_type="cisco_ios", host=host, port=port, username=os.environ["SWITCH_USERNAME"],
        password=os.environ["SWITCH_PASSWORD"], secret=os.environ.get("SWITCH_SECRET", ""),
        ssh_strict=True, alt_host_keys=True, alt_key_file=str(known), system_host_keys=False,
        use_keys=False, allow_agent=False, encoding="utf-8", conn_timeout=10, auth_timeout=15,
        banner_timeout=15, fast_cli=False,
    )


class Utf8Channel:
    """Netmiko 4.6 descarta bytes inválidos por bloco. Preserve cada octeto recebido.

    surrogateescape mantém bytes estranhos reversíveis no JSON privado. O frontend
    indica seu valor hexadecimal e uma comparação com a entrada UTF-8 falha.
    """

    def __init__(self, channel):
        self.channel = channel
        self.decoder = codecs.getincrementaldecoder("utf-8")("surrogateescape")

    def write_channel(self, data):
        self.channel.write_channel(data)

    def read_channel(self):
        raw = self.channel.remote_conn
        chunks = []
        while raw.recv_ready():
            buf = raw.recv(65535)
            if not buf:
                raise EOFError("Canal SSH encerrado")
            chunks.append(self.decoder.decode(buf))
        return "".join(chunks)


def connect(options):
    from netmiko import ConnectHandler

    conn = ConnectHandler(**options)
    conn.channel = Utf8Channel(conn.channel)
    return conn


def visible(text):
    return re.sub(r"[\udc80-\udcff]", lambda m: f"<0x{ord(m[0]) - 0xdc00:02X}>", text)


def checked(output):
    if CLI_ERROR.search(output) or "--More--" in output:
        raise Problem("comando", "O IOS recusou o comando ou devolveu saída paginada.")
    return output


def show(conn, command):
    return checked(conn.send_command(command, read_timeout=30))


def hostname_of(config):
    found = re.findall(r"(?m)^hostname ([A-Za-z0-9_.-]+)\s*$", config)
    if len(found) != 1 or not config.rstrip().endswith("\nend"):
        raise Problem("comando", "A configuração lida está incompleta ou o hostname é ambíguo.")
    return found[0]


def vlan_table(output):
    # Preserva o campo Name inteiro (incluindo espaços internos). Faixas com
    # portas adicionais ocupam linhas sem ID. Um formato desconhecido falha fechado.
    header = re.search(r"(?m)^VLAN\s+Name\s+Status\s+Ports\s*$", output)
    if not header:
        raise Problem("comando", "Cabeçalho inesperado em show vlan brief.")
    vlans = {}
    for line in output[header.end():].splitlines():
        if not line.strip() or not line.lstrip()[0].isdigit():
            continue
        match = re.fullmatch(
            r"\s*(\d+)\s+(.+)\s+(active|suspend(?:ed)?|act/unsup|sus/unsup|"
            r"act/lshut|sus/lshut|shutdown)(?:\s+.*)?", line.rstrip(), re.I,
        )
        if not match or int(match[1]) in vlans:
            raise Problem("comando", "Linha de VLAN ambígua ou não reconhecida.")
        vlans[int(match[1])] = match[2].rstrip()
    if 1 not in vlans:
        raise Problem("comando", "Tabela incompleta. A VLAN padrão está ausente.")
    return vlans


def vlan_config(config):
    """Nomes explícitos ou padrão que o startup-config representa em blocos vlan."""
    result = {}
    ids = []
    for line in config.splitlines():
        if not line.startswith(" "):
            ids = []
            match = re.fullmatch(r"vlan ([0-9,-]+)", line)
            if match:
                for part in match[1].split(","):
                    bounds = part.split("-")
                    lo, hi = int(bounds[0]), int(bounds[-1])
                    if len(bounds) > 2 or not 1 <= lo <= hi <= 4094:
                        raise Problem("save", "Faixa VLAN inválida no startup-config.")
                    ids.extend(range(lo, hi + 1))
                result.update({vid: f"VLAN{vid:04d}" for vid in ids})
        elif ids and line.startswith(" name "):
            result.update({vid: line[6:] for vid in ids})
    return result


@dataclass
class State:
    hostname: str
    vlans: dict
    config: str


def capture(conn):
    config = show(conn, "show running-config")
    return State(hostname_of(config), vlan_table(show(conn, "show vlan brief")), config)


def rows(hostname, vlans, before=None, observed=None):
    def value(state, vid):
        if state is None:
            return None
        return visible(state.hostname if vid is None else state.vlans.get(vid, "Ausente"))

    result = []
    for vid, desired in [(None, hostname), *sorted(vlans.items())]:
        actual = value(observed, vid)
        # Presença é um dado separado: uma VLAN pode se chamar literalmente Ausente.
        present = observed is not None and (vid is None or vid in observed.vlans)
        result.append(dict(item="Hostname" if vid is None else f"VLAN {vid}", expected=desired,
                           before=value(before, vid), observed=actual, ok=present and actual == desired))
    return result


def plan(before, hostname, vlans):
    occupied = {name.casefold(): vid for vid, name in before.vlans.items()}
    for vid, name in vlans.items():
        owner = occupied.get(name.casefold())
        if owner is not None and owner != vid and owner not in vlans:
            raise Problem("entrada", f"Nome da VLAN {vid} já pertence à VLAN {owner}, fora do pedido.")
    pending = {vid: name for vid, name in sorted(vlans.items()) if before.vlans.get(vid) != name}
    current = before.vlans.copy()
    reserved = set(occupied) | {name.casefold() for name in vlans.values()}
    ops = []
    while pending:
        # Nomes só são atribuídos depois de o ocupante anterior liberá-los.
        for vid, new in pending.items():
            if occupied.get(new.casefold(), vid) == vid:
                del pending[vid]
                break
        else:
            # Um ciclo de troca exige um nome temporário livre no próprio pedido.
            vid = next(iter(pending))
            n = 0
            new = f"ML_TMP_{vid}_{n}"
            while new.casefold() in reserved:
                n += 1
                new = f"ML_TMP_{vid}_{n}"
        if vid in current:
            occupied.pop(current[vid].casefold(), None)
        current[vid] = new
        occupied[new.casefold()] = vid
        ops.extend((f"vlan {vid}", f"name {new}", "exit"))
    if hostname != before.hostname:
        ops.append(f"hostname {hostname}")
    return ops


def apply_delta(conn, commands):
    conn.config_mode()
    for command in commands:
        # O IOS abrevia prompts longos e pode alterar o eco do nome com Ç. O
        # delimitador aceita o prompt novo. A confirmação dos valores vem de show.
        checked(conn.send_command(command, expect_string=CONFIG_PROMPT, cmd_verify=False,
                                  strip_command=False, strip_prompt=False, read_timeout=15))
    to_exec(conn)


def to_exec(conn):
    if conn.check_config_mode():
        checked(conn.send_command("end", expect_string=EXEC_PROMPT, cmd_verify=False,
                                  strip_command=False, strip_prompt=False))
    conn.set_base_prompt()


def private_directory():
    if os.name != "posix":
        raise Problem("backup", "Execute a aplicação no WSL, em filesystem Linux com permissões POSIX.")
    path = Path.home() / ".local" / "state" / "networking-mercado-livre" / "backups"
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise Problem("backup", "Confira o proprietário e o modo 0700 da pasta privada de backups.")
    return path


def backup(state, label):
    directory = private_directory()
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    payload = {
        "format": 1, "utc": timestamp, "stage": label, "hostname": state.hostname,
        "running_config": state.config, "vlans": {str(k): v for k, v in sorted(state.vlans.items())},
    }
    destination = directory / f"{state.hostname}_{timestamp}_{label}.json"
    fd, tmpname = tempfile.mkstemp(dir=directory, prefix=".gravando-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=True, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        verified = json.loads(Path(tmpname).read_bytes())
        if (verified != payload or hostname_of(verified["running_config"]) != verified["hostname"]
                or "1" not in verified["vlans"]):
            raise Problem("backup", "Conteúdo do arquivo de backup divergiu na releitura.")
        # Criação exclusiva: colisão de nomes nunca substitui um backup anterior.
        os.link(tmpname, destination)
    finally:
        Path(tmpname).unlink(missing_ok=True)
    if destination.is_relative_to(Path.home()):
        return str(Path("~") / destination.relative_to(Path.home()))
    return destination.name


def checked_backup(state, label):
    try:
        return backup(state, label)
    except Problem:
        raise
    except (ValueError, OSError) as exc:
        raise Problem("backup", f"Falha no backup {label}. Confira acesso e espaço no diretório privado.") from exc


def startup(conn):
    raw = conn.send_command("show startup-config", read_timeout=30)
    if re.search(r"(?im)^(?:startup-config is not present|%.*(?:non-volatile configuration memory has not been set up|startup-config.*(?:no such file|not present)))", raw):
        return None
    checked(raw)
    hostname_of(raw)
    return raw


def persist(conn, state, vlans, changed, details, *, read_startup=None):
    reader = startup if read_startup is None else read_startup
    try:
        initial = reader(conn)
        durable = vlan_config(initial or "")
        run_vlans = vlan_config(state.config)
        needs_save = (changed or not initial or hostname_of(initial) != state.hostname
                      or any(durable.get(i) != n for i, n in vlans.items() if i in run_vlans or i in durable))
        if needs_save:
            acknowledgement = checked(conn.save_config(cmd="write memory"))
            if not re.search(r"(?i)\[OK\]|\bcopied\b", acknowledgement):
                raise Problem("save", "Retorno inconclusivo de write memory. Confira o startup-config.")
            details.append("O comando write memory retornou confirmação pela CLI.")
            saved = reader(conn)
        else:
            saved = initial
            details.append("Sem gravação de NVRAM. O estado verificável já coincidia.")
        if not saved or hostname_of(saved) != state.hostname:
            raise Problem("save", "Hostname divergente ou ausente no startup-config após validação.")
        durable = vlan_config(saved)
        details.append(f"Hostname no startup-config: {state.hostname}.")
        missing = []
        for vid, name in vlans.items():
            if vid in durable and durable[vid] == name:
                details.append(f"VLAN {vid} no startup-config: {visible(durable[vid])}.")
            elif vid in durable or vid in run_vlans:
                raise Problem("save", f"VLAN {vid} diverge entre o estado aceito e o startup-config.")
            else:
                missing.append(str(vid))
    except Exception as exc:
        message = str(exc) if isinstance(exc, Problem) and exc.status == "save" else "Falha ao salvar ou reler o startup-config."
        raise Problem("save", message) from exc
    if missing:
        details.append("VLANs sem nomes verificáveis no startup-config: " + ", ".join(missing) + ".")
        # dir só atesta a existência do arquivo. Não lê registros da base.
        for path in ("flash:/vlan.dat", "unix:/vlan.dat"):
            try:
                listing = show(conn, "dir " + path)
            except Exception:
                continue
            if re.search(r"(?im)^\s*\d+\s+-\S*\s+[1-9]\d*\s+.*\bvlan\.dat\s*$", listing):
                details.append(f"Base {path} presente com tamanho positivo.")
                break
        else:
            details.append("A existência de vlan.dat não foi confirmada nos caminhos consultados.")
        details.append("Confirme os nomes após reinício controlado do nó na janela de teste.")
    return not missing


def execute(conn, hostname, vlans, apply, mgmt_vlan, result):
    details = result["details"]
    conn.enable()
    version = show(conn, "show version")
    identity = next((line.strip() for line in version.splitlines()
                     if re.search(r"Cisco IOS.*(?:Software|Version)", line, re.I)), "")
    if not identity:
        raise Problem("comando", "show version não identificou um Cisco IOS suportado.")
    details.append("Equipamento identificado pela chave SSH e pela CLI: " + visible(identity)[:200])
    before = capture(conn)
    result["rows"] = rows(hostname, vlans, before, before)
    if not apply:
        if not all(row["ok"] for row in result["rows"]):
            raise Problem("divergencia", "Alerta. O estado lido do switch diverge dos valores esperados.")
        return "ok", "Leitura concluída. Hostname e nomes das VLANs coincidem."
    svis = {int(v) for v in re.findall(r"(?im)^interface Vlan(\d+)[ \t]*$", before.config)}
    if set(vlans) & (svis | {mgmt_vlan}):
        raise Problem("entrada", "O pedido inclui a VLAN de gerência ou uma VLAN com SVI no switch.")
    commands = plan(before, hostname, vlans)
    state = before
    if commands:
        if any(c.startswith("vlan ") for c in commands):
            vtp = show(conn, "show vtp status")
            # VTPv3 pode mostrar outros recursos (MST). Considere somente a VLAN.
            if re.search(r"(?im)^Feature\s+VLAN\s*:", vtp):
                vtp = re.split(r"(?im)^Feature\s+VLAN\s*:", vtp, maxsplit=1)[1]
                vtp = re.split(r"(?im)^Feature\s+", vtp, maxsplit=1)[0]
            modes = re.findall(r"(?im)^VTP Operating Mode\s*:\s*([a-z]+)", vtp)
            if not modes or any(m.lower() not in {"transparent", "off"} for m in modes):
                raise Problem("comando", "Confira o modo VTP de VLAN no switch dedicado (transparent/off).")
        details.append("Backup privado antes da alteração: " + checked_backup(before, "antes"))
        details.append("Delta de configuração: " + " → ".join(commands))
        try:
            apply_delta(conn, commands)
            state = capture(conn)
        except Exception as exc:
            try:
                to_exec(conn)
                state = capture(conn)
                result["rows"] = rows(hostname, vlans, before, state)
            except Exception:
                result["rows"] = rows(hostname, vlans, before)
                raise Problem("parcial", "Aplicação interrompida. O estado atual exige nova leitura.") from exc
            if (state.hostname, state.vlans) == (before.hostname, before.vlans):
                raise Problem("comando", "Falha de comando. A releitura confirmou o estado inicial dos itens.") from exc
            raise Problem("parcial", "Aplicação interrompida com mudanças observadas. Confira a tabela e o backup anterior.") from exc
    else:
        details.append("Delta vazio. Nenhum comando de configuração necessário.")
    result["rows"] = rows(hostname, vlans, before, state)
    outsiders_before = {i: n for i, n in before.vlans.items() if i not in vlans}
    outsiders_after = {i: n for i, n in state.vlans.items() if i not in vlans}
    if outsiders_after != outsiders_before:
        raise Problem("parcial", "A tabela de VLANs fora do pedido mudou durante a operação. Verifique concorrência.")
    if not all(row["ok"] for row in result["rows"]):
        raise Problem("divergencia", "Alerta após aplicação. Compare os valores relidos da CLI antes de salvar.")
    complete = persist(conn, state, vlans, bool(commands), details)
    details.append("Backup privado verificado: " + checked_backup(state, "validado"))
    if not complete:
        return "persistencia_limitada", "Estado ativo validado e backup conferido. Persistência dos nomes na base VLAN pendente."
    return "ok", "Estado ativo, valores no startup-config e backup privado conferidos."


def run(hostname: str, vlans: dict[int, str], apply: bool) -> dict:
    result = dict(status="entrada", message="", rows=[], details=[])
    conn = None
    locked = False
    stage = "ambiente"
    try:
        validate(hostname, vlans, apply)
        result["rows"] = rows(hostname, vlans)
        mgmt_vlan, options = settings()
        if apply and mgmt_vlan in vlans:
            raise Problem("entrada", "O pedido inclui a VLAN de gerência protegida.")
        locked = LOCK.acquire(blocking=False)
        if not locked:
            raise Problem("ocupado", "Há outra operação neste switch. Tente novamente após a conclusão.")
        stage = "conexao"
        conn = connect(options)
        stage = "comando"
        result["status"], result["message"] = execute(conn, hostname, vlans, apply, mgmt_vlan, result)
    except Problem as exc:
        result.update(status=exc.status, message=str(exc))
    except Exception as exc:
        # Exceções SSH e CLI podem conter comandos, endereços ou segredos.
        messages = dict(ambiente="Confira os parâmetros do servidor.",
                        conexao="Falha ao abrir SSH. Confira alvo, porta, chave do host e autenticação.",
                        comando="Falha na consulta ao IOS. Confira privilégio, sessão e suporte ao comando.")
        result.update(status=stage, message=messages[stage])
        result["details"].append("Tipo de erro: " + type(exc).__name__)
    finally:
        try:
            if conn is not None:
                conn.disconnect()
        except Exception:
            result["details"].append("O fechamento normal da sessão SSH não foi confirmado.")
        finally:
            if locked:
                LOCK.release()
    return result
