"""Driver IOS do campus. Os métodos aceitam perfis já resolvidos do manifesto local."""
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
from ipaddress import IPv4Interface
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import re
import secrets
import stat
import threading
import time

import switch_ops as sw

from . import settings

LOCKS = {key: threading.Lock() for key in settings.ROLES}
SIGNER = secrets.token_bytes(32)
TTL = 300


class IOSFault(Exception):
    def __init__(self,status,message,rows=None,details=None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.rows = rows or []
        self.details = details or []


def validate_target(t):
    if not isinstance(t, dict):
        raise IOSFault("inventario", "Perfil de equipamento inválido.")
    approved = next((n for n in settings.scenario(fixture=t.get("fixture") is True)["nodes"]
                     if n["id"] == t.get("id")), None)
    if (approved is None or (t.get("ip"), t.get("role"), t.get("port", 22), t.get("mgmt_vlan", 1))
            != (approved["ip"], approved["role"], approved["port"], approved.get("mgmt_vlan", 1))
            or not isinstance(t.get("known_hosts"), (str, Path))):
        raise IOSFault("inventario","O destino não corresponde a um equipamento aprovado do campus.")
    path = Path(t["known_hosts"])
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise IOSFault("inventario","O arquivo de chaves públicas conferidas é obrigatório.")
    if os.name=="posix" and (path.stat().st_uid != os.getuid() or stat.S_IMODE(path.stat().st_mode) & 0o022):
        raise IOSFault("inventario","Confira proprietário e permissões do arquivo de chaves SSH.")


def _connect(target):
    return sw.connect(dict(device_type="cisco_ios", host=target["ip"], port=target["port"], username=target["username"],
        password=target["password"], secret=target.get("secret") or "", ssh_strict=True, alt_host_keys=True,
        alt_key_file=str(target["known_hosts"]), system_host_keys=False, use_keys=False, allow_agent=False,
        conn_timeout=8, auth_timeout=10, banner_timeout=12, encoding="utf-8", fast_cli=False, session_log=None))


@contextmanager
def session(t):
    validate_target(t)
    lock = LOCKS[t["id"]]
    if not lock.acquire(timeout=5):
        raise IOSFault("ocupado","Há uma operação em andamento neste equipamento.")
    cli = None
    stage = "conexao"
    caller = threading.get_ident()
    def allow(record):
        return record.thread != caller
    # O nível DEBUG do Netmiko pode registrar a saída integral de show running-config.
    logger_names = {"netmiko", "paramiko", "netmiko.session_log", "netmiko.base_connection"}
    logger_names.update(name for name in list(logging.Logger.manager.loggerDict)
                        if name.startswith(("netmiko.", "paramiko.")))
    loggers = [logging.getLogger(name) for name in logger_names]
    for logger in loggers:
        logger.addFilter(allow)
    try:
        cli = _connect(t)
        cli.enable()
        stage = "comando"
        yield cli
    except IOSFault:
        raise
    except sw.Problem as exc:
        raise IOSFault(exc.status,str(exc)) from None
    except Exception as exc:
        msg = ("Confira alcance, chave de host, autenticação e privilégio." if stage=="conexao"
               else "Não foi possível confirmar a resposta da CLI.")
        raise IOSFault(stage,msg,details=[type(exc).__name__]) from None
    finally:
        try:
            if cli is not None:
                cli.disconnect()
        except Exception:
            pass
        finally:
            for logger in loggers:
                logger.removeFilter(allow)
            lock.release()


def cli_prompt(cli):
    try:
        prompt = cli.find_prompt().strip()
    except Exception as exc:
        if isinstance(exc, TimeoutError) or type(exc).__name__ == "ReadTimeout":
            raise IOSFault("timeout", "Tempo esgotado na identificação do prompt EXEC.") from None
        raise IOSFault("conexao", "O canal não confirmou um prompt de inspeção.") from None
    if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,96}#", prompt):
        raise IOSFault("prompt", "O canal não confirmou um prompt EXEC privilegiado reconhecível.")
    return prompt


def framed(cli, command, *, config=False):
    """Remove somente a moldura do terminal. Mantém cabeçalhos e linhas da saída."""
    prompt = cli_prompt(cli)
    boundary = r"(?m)^" + re.escape(prompt) + r"[ \t]*\Z"

    def receive(cmd, timeout):
        deadline = time.monotonic() + timeout
        try:
            text = cli.send_command(cmd, expect_string=boundary, read_timeout=timeout,
                                    strip_prompt=False, strip_command=False, cmd_verify=True)
        except Exception as exc:
            if isinstance(exc, TimeoutError) or type(exc).__name__ == "ReadTimeout":
                raise IOSFault("timeout", "Tempo esgotado antes da confirmação do prompt. Leitura descartada.") from None
            raise IOSFault("conexao", "O canal foi interrompido antes de concluir a leitura.") from None
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        echo, first_break, payload = text.partition("\n")
        if not first_break or echo not in (cmd, prompt + cmd):
            raise IOSFault("incompleto", "A CLI não confirmou o eco do comando solicitado.")
        while True:
            body, _, tail = payload.rpartition("\n")
            if tail.rstrip(" \t") != prompt:
                raise IOSFault("prompt", "O prompt final do equipamento não confirmou o término da leitura.")
            if config and cmd == command:
                if cmd == "show startup-config" and re.search(
                        r"(?im)^(?:startup-config is not present|%.*(?:non-volatile configuration memory has not been set up|"
                        r"startup-config.*(?:no such file|not present)))", body):
                    raise IOSFault("fonte", "O equipamento não apresentou uma startup-config.")
                try:
                    configuration_hostname(body)
                except _OpenBanner:
                    # Um banner pode conter uma linha idêntica ao prompt no limite
                    # de um pacote. Preserve essa linha e leia a próxima moldura.
                    remaining = deadline - time.monotonic()
                    read_more = getattr(cli, "read_until_pattern", None)
                    if not callable(read_more) or remaining <= 0:
                        raise
                    try:
                        more = read_more(pattern=boundary, read_timeout=remaining)
                    except Exception:
                        raise IOSFault("incompleto", "O banner foi interrompido antes do prompt final.") from None
                    if not more:
                        raise IOSFault("incompleto", "O canal foi encerrado dentro do banner.")
                    payload += more.replace("\r\n", "\n").replace("\r", "\n")
                    continue
            return body

    if not getattr(cli, "_atlas_unpaged", False):
        if receive("terminal length 0", 12).strip():
            raise IOSFault("paginacao", "O terminal não aceitou a desativação da paginação.")
        cli._atlas_unpaged = True
    body = receive(command, 120 if config else 45)
    if not body.strip():
        raise IOSFault("incompleto", "O comando devolveu uma saída vazia.")
    if not config:
        sw.checked(body)
    return body, prompt


class _OpenBanner(IOSFault):
    pass


def config_lines(text):
    """Linhas de configuração fora de banners IOS. Preserva offsets no texto original."""
    delimiter = None
    for index, line in enumerate(text.split("\n")):
        if delimiter is not None:
            if delimiter in line:
                delimiter = None
            continue
        yield index, line
        banner = re.match(r"^banner\s+\S+\s+(\S.*)$", line)
        if banner:
            start = banner[1]
            delim = start[:2] if start.startswith("^") and len(start) > 1 else start[0]
            if delim not in start[len(delim):]:
                delimiter = delim
    if delimiter:
        raise _OpenBanner("incompleto", "A leitura terminou dentro de um banner. Configuração descartada.")


def structural_config(text):
    """Projeção apenas para interpretar comandos. O backup mantém o original integral."""
    return "\n".join(line for _, line in config_lines(text))


def configuration_hostname(text):
    # Um 'end' ou um hostname dentro de um banner não encerra nem identifica o arquivo.
    structural = [line for _, line in config_lines(text)]
    if any(re.search(r"--\s*More\s*--|<---\s*More\s*--->|\x08", line, re.I) for line in structural):
        raise IOSFault("paginacao", "A CLI devolveu uma página incompleta. Configuração descartada.")
    if any(re.match(r"(?i)^%\s*(?:invalid|error|incomplete|ambiguous|unrecognized|truncated|authorization)", line)
           or re.match(r"(?i)^\s*\[(?:output |response )?truncated\]\s*$", line) for line in structural):
        raise IOSFault("incompleto", "A CLI interrompeu ou recusou a leitura integral.")
    commands = [line for line in structural if line.strip()]
    hosts = [m[1] for line in commands if (m := re.fullmatch(r"hostname ([A-Za-z0-9_.-]{1,63})[ \t]*", line))]
    header = re.search(r"(?im)^Current configuration\s*:\s*(\d+) bytes[ \t]*$", "\n".join(structural))
    if header and (len(header[1]) > 16 or int(header[1]) > len(text.encode("utf8", "surrogateescape")) + text.count("\n") + 2):
        raise IOSFault("incompleto", "A contagem anunciada excede a saída recebida, inclusive com CRLF.")
    if len(hosts) != 1 or not commands or commands[-1].rstrip(" \t") != "end":
        raise IOSFault("incompleto", "Faltou um hostname inequívoco ou o terminador end da configuração.")
    return hosts[0]


def fresh_config(cli, source):
    command = {"running":"show running-config", "startup":"show startup-config"}[source]
    content, prompt = framed(cli, command, config=True)
    host = configuration_hostname(content)
    if source == "running" and prompt[:-1].casefold() != host.casefold():
        raise IOSFault("identidade", "O hostname da running não corresponde ao prompt da sessão.")
    return content, host, prompt


def startup_projection(cli):
    try:
        content, _, _ = fresh_config(cli, "startup")
    except IOSFault as exc:
        if exc.status == "fonte":
            return None
        raise
    return structural_config(content)


def observed_model(version):
    """Modelo do chassi anunciado por show version, sem inferir pelo nome da imagem."""
    # O PID de Model number pode incluir um sufixo ausente na linha do processador.
    fields = re.findall(r"(?im)^[ \t]*(?:system[ \t]+)?model[ \t]+(?:number|name)[ \t]*:[ \t]*([^\r\n]*)", version)
    if not fields:
        fields = re.findall(
            r"(?im)^[ \t]*cisco[ \t]+([A-Z0-9_./+-]+)[ \t]+"
            r"(?:\([^()\r\n]*\)[ \t]+)?(?:processor[ \t]+)?"
            r"(?:\(revision[ \t]+[^()\r\n]+\)[ \t]+)?with[ \t]+[0-9]+[KMG]?(?:/[0-9]+[KMG]?)?[ \t]+bytes\b",
            version,
        )
    models = {value.strip() for value in fields}
    if len(models) != 1:
        return None
    model = models.pop()
    if model.upper() in {"UNKNOWN", "NONE", "NULL", "N/A", "NA", "UNAVAILABLE", "UNSPECIFIED", "0",
                         "CISCO", "IOS", "PROCESSOR", "ROUTER", "SWITCH"}:
        return None
    # PIDs IOS são tokens. Alguns modelos virtuais usam um nome com espaços.
    if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9+_./-]{0,63}|(?:Cisco )?(?:IOL|IOSv)(?:[- ]L[23])?", model, re.I | re.ASCII):
        return model
    return None


def identity(cli,t,version=None):
    if version is None:
        version = sw.show(cli,"show version")
    line = next((s.strip() for s in version.splitlines() if re.search(r"Cisco IOS.*(?:Software|Version)",s,re.I)),None)
    if not line or re.search(r"\bIOS[ -]XR\b", line, re.I):
        raise IOSFault("identidade","O show version não identificou um IOS compatível.")
    # Prefira o serial do sistema. Use o identificador de placa quando o IOS só o oferece.
    serial = None
    for pattern in (r"^System serial number[ 	]*:[ 	]*(\S+)",r"^Processor board ID[ 	]+(\S+)"):
        values = set(re.findall(pattern,version,re.I|re.M))
        if len(values)>1:
            raise IOSFault("identidade","A CLI mostrou mais de uma identidade para este equipamento.")
        if values:
            candidate = next(iter(values))
            if re.fullmatch(r"[A-Za-z0-9_.:-]{1,72}",candidate) and candidate.upper() not in {"N/A","UNKNOWN","NONE","0","-"}:
                serial = candidate
                break
    key = cli.remote_conn.transport.get_remote_server_key()
    pin = "SHA256:" + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip("=")
    expected = t.get("expected_serial") or None
    match = expected==serial if expected and serial else None
    return dict(serial_declared=expected,serial_observed=serial,serial_match=match,
                scope="serial_observado" if serial else "endpoint_ssh",hostkey_sha256=pin,version=sw.visible(line),vendor="Cisco",
                platform="Cisco IOS XE" if re.search(r"Cisco IOS[ -]XE",version,re.I) else "Cisco IOS")


def authorized(ident):
    if ident["serial_declared"] and ident["serial_match"] is not True:
        raise IOSFault("identidade","A identidade observada não confirma o serial cadastrado.")


def text_map(vlans):
    return {str(k):sw.visible(v) for k,v in vlans.items()}


def active_vlans(cli,t):
    return None if t["role"]=="router" else text_map(sw.vlan_table(sw.show(cli,"show vlan brief")))


def canonical(obj):
    return json.dumps(obj,ensure_ascii=True,sort_keys=True,separators=(",",":")).encode()


def snapshot(cli,t):
    version = sw.show(cli,"show version")
    ident = identity(cli,t,version)
    running, host, _ = fresh_config(cli, "running")
    vlans = active_vlans(cli,t)
    signature = [t["id"],t["ip"],ident["hostkey_sha256"],ident["serial_observed"],running,vlans]
    return dict(hostname=host,serial=ident["serial_observed"],hostkey_sha256=ident["hostkey_sha256"],identity=ident,
                running=running,vlans=vlans,revision=hashlib.sha256(canonical(signature)).hexdigest(),
                model_observed=observed_model(version), platform=ident["platform"], vendor=ident["vendor"],
                version=ident["version"], transport="SSH / Netmiko",
                evidence_type=getattr(cli,"evidence_type","cisco_ios"))


def interfaces(output):
    result = {}
    port = None
    head = re.compile(r"^(\S+) is (administratively down|up|down|reset|deleted|initializing), line protocol is (up|down|deleted|unknown)\b",re.I)
    for line in output.splitlines():
        match = head.match(line)
        if match:
            port,physical,oper = match.groups()
            physical = physical.lower()
            result[port] = dict(admin={"up":"up","administratively down":"down"}.get(physical),
                                oper=oper.lower(),status=physical)
        elif port and line.startswith("  Description:"):
            result[port]["description"] = sw.visible(line.split(":",1)[1].strip())
        elif line and not line.startswith(" "):
            port = None
    return result


def port_key(name):
    """Formas curta e longa do mesmo tipo de interface, sem confundir subinterfaces."""
    match = re.fullmatch(r"([a-zA-Z-]+)(\d[\d/.:-]*)",name)
    if not match:
        return name.casefold()
    types = {"et":"ethernet","eth":"ethernet","fa":"fastethernet","gi":"gigabitethernet",
             "te":"tengigabitethernet","tw":"twogigabitethernet","fo":"fortygigabitethernet",
             "hu":"hundredgige","po":"port-channel","vl":"vlan"}
    prefix = match[1].casefold()
    return types.get(prefix,prefix)+match[2]


def attach_switchports(ports, output):
    index = {}
    for port in ports:
        index.setdefault(port_key(port),[]).append(port)
    count = 0
    for block in re.split(r"(?im)^(?=Name:\s*)",output):
        name = re.match(r"(?i)Name:[ \t]*(\S+)[ \t]*$",block,re.M)
        if not name:
            continue
        matches = index.get(port_key(name[1]),[])
        if len(matches)!=1:
            continue
        values = {k.strip().casefold():v.strip() for k,v in
                  re.findall(r"(?m)^([^:\r\n]+):[ \t]*([^\r\n]*)",block)}
        port = ports[matches[0]]
        if values.get("switchport","").lower()=="disabled":
            port["mode"]="routed"
            count+=1
            continue
        if values.get("switchport","").lower()!="enabled":
            continue
        mode = values.get("operational mode","").lower()
        if mode in {"static access","access","trunk"}:
            port["mode"]="trunk" if mode=="trunk" else "access"
        for field,key in (("access mode vlan","access_vlan"),("trunking native mode vlan","native_vlan")):
            vlan=re.fullmatch(r"(\d{1,4})(?:\s+\([^\r\n]*\))?",values.get(field,""))
            if vlan and 1 <= int(vlan[1]) <= 4094:
                port[key]=int(vlan[1])
        allowed=re.search(r"(?im)^Trunking VLANs Enabled:[ \t]*([^\r\n]*(?:\n[ \t]+[0-9,-]+[ \t]*(?=\n|$))*)",block)
        if allowed:
            value=re.sub(r"\s+","",allowed[1]).upper()
            if value in {"ALL","NONE"} or re.fullmatch(r"\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*",value):
                port["allowed_vlans"]=value
        count+=1
    return count


def neighbors(raw,kind):
    records = []
    for block in re.split(r"(?m)^[-]{4,}\s*$",raw):
        if kind=="cdp":
            name=re.search(r"(?im)^Device ID:\s*([^\r\n]+)",block)
            ends=re.search(r"(?im)^Interface:\s*([^,\r\n]+),\s*Port ID \(outgoing port\):\s*([^\r\n]+)",block)
            parts=(ends[1],name[1],ends[2]) if name and ends else None
        else:
            fields=[re.search(pattern,block,re.I|re.M) for pattern in (
                r"^Local (?:Intf|Interface):[ \t]*([^\r\n]+)",r"^System Name:[ \t]*([^\r\n]+)",r"^Port id:[ \t]*([^\r\n]+)")]
            parts=tuple(v[1] for v in fields) if all(fields) else None
        if parts and all(p.strip() and p.strip().lower() not in {"not advertised","unknown"} for p in parts):
            local,remote,peer = (sw.visible(p.strip()) for p in parts)
            records.append(dict(local_port=local,remote_name=remote,remote_port=peer,source=kind))
    return records


def interface_stanzas(running):
    lines = running.split("\n")
    result = {}
    key = None
    start = None
    for index, line in config_lines(running):
        if key and line and not line.startswith((" ", "\t")):
            result.setdefault(key, []).append("\n".join(lines[start:index]))
            key = None
        m = re.fullmatch(r"interface ([A-Za-z][\w./:-]{0,79})", line)
        if m:
            key, start = port_key(m[1]), index
    return result


def attach_interface_config(ports, running, role):
    stanzas = interface_stanzas(running)
    for name, details in ports.items():
        blocks = stanzas.get(port_key(name), [])
        if len(blocks) != 1:
            continue
        block = blocks[0]
        if details.get("admin") is None:
            configured_admin = [v for v in ("shutdown", "no shutdown") if " " + v in block.split("\n")]
            if len(configured_admin) == 1:
                details["admin"] = "up" if configured_admin[0] == "no shutdown" else "down"
        explicit = re.search(r"(?m)^ switchport mode (access|trunk)[ \t]*$", block)
        if explicit and not details.get("mode"):
            details.update(mode=explicit[1], mode_source="show running-config")
        if role == "router" or re.search(r"(?m)^ no switchport[ \t]*$", block):
            details["mode"] = "routed"
        match = re.search(r"(?m)^ description ([^\n]*)$", block)
        if match:
            details.setdefault("description", sw.visible(match[1]))
        addresses = []
        for match in re.finditer(r"(?m)^ ip address ([0-9.]+) ([0-9.]+)( secondary)?[ \t]*$", block):
            try:
                address = str(IPv4Interface(f"{match[1]}/{match[2]}"))
            except ValueError:
                continue
            addresses.append(address)
            if not match[3]:
                details["ipv4"] = address
        if addresses:
            details["ipv4_addresses"] = addresses
    return stanzas


def read_ports(cli, target, running):
    ports = interfaces(sw.show(cli, "show interfaces"))
    discovery = "nao_aplicavel"
    if target["role"] != "router":
        try:
            count = attach_switchports(ports, sw.show(cli, "show interfaces switchport"))
            discovery = "observado" if count else "sem_porta_comprovada"
        except sw.Problem:
            discovery = "indisponivel"
    blocks = attach_interface_config(ports, running, target["role"])
    return ports, discovery, blocks


COMMANDS = {"version":"show version", "interfaces":"show interfaces", "running":"show running-config",
            "vlans":"show vlan brief"}


def console(target, command_id):
    if not isinstance(command_id, str) or command_id not in COMMANDS or (command_id == "vlans" and target["role"] == "router"):
        raise IOSFault("entrada", "Escolha uma consulta de inspeção disponível para este equipamento.")
    with session(target) as cli:
        version, prompt = framed(cli, COMMANDS["version"])
        ident = identity(cli, target, version)
        authorized(ident)
        command = COMMANDS[command_id]
        if command_id == "running":
            output, _, final = fresh_config(cli, "running")
        elif command_id == "version":
            output, final = version, prompt
        else:
            output, final = framed(cli, command)
        if final != prompt:
            raise IOSFault("identidade", "O prompt mudou durante a inspeção.")
        return dict(command=command, content=sw.visible(output), hostname=prompt[:-1], prompt=prompt,
                    serial=ident["serial_observed"], evidence_type=getattr(cli, "evidence_type", "cisco_ios"),
                    observed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))


def interface_detail(target, name):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9./:-]{0,79}", name):
        raise IOSFault("entrada", "Nome de interface inválido.")
    with session(target) as cli:
        ident = identity(cli, target)
        authorized(ident)
        config, host, _ = fresh_config(cli, "running")
        ports, discovery, blocks = read_ports(cli, target, config)
        if name not in ports:
            raise IOSFault("interface", "A interface não foi observada no equipamento selecionado.")
        candidates = blocks.get(port_key(name), [])
        if len(candidates) > 1:
            raise IOSFault("interface", "A CLI devolveu mais de um bloco para esta interface.")
        return dict(ports[name], interface=name, stanza=sw.visible(candidates[0]) if candidates else None,
                    config_source="show running-config", operational_source=(["show interfaces", "show interfaces switchport"]
                    if discovery == "observado" else ["show interfaces"]),
                    hostname=host, serial=ident["serial_observed"], observed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    evidence_type=getattr(cli, "evidence_type", "cisco_ios"))


def read(target):
    with session(target) as cli:
        report = snapshot(cli,target)
        report["interfaces"], report["switchport_discovery"], _ = read_ports(cli, target, report["running"])
        report["neighbors"], report["discovery"] = [],{}
        for kind in ("cdp","lldp"):
            try:
                output=sw.show(cli,"show "+kind+" neighbors detail")
                records=neighbors(output,kind)
                report["neighbors"].extend(records)
                status="observado" if records else "sem_adjacencia_comprovada"
            except Exception:
                status="indisponivel"
            report["discovery"][kind]=status
        return report


def read_identity(target):
    """Identifica a caixa para abrir um arquivo existente sem precisar ler a running."""
    with session(target) as cli:
        ident = identity(cli, target)
        authorized(ident)
        return dict(serial=ident["serial_observed"], hostkey_sha256=ident["hostkey_sha256"],
                    evidence_type=getattr(cli, "evidence_type", "cisco_ios"))


def read_source(target,source):
    if source not in ("running","startup"):
        raise IOSFault("entrada","Selecione running ou startup.")
    with session(target) as cli:
        ident = identity(cli,target)
        authorized(ident)
        content, host, _ = fresh_config(cli, source)
        try:
            active = active_vlans(cli,target)
        except sw.Problem:
            active = None
        stored = text_map(sw.vlan_config(structural_config(content))) if target["role"]!="router" else None
        return dict(hostname=host,current_hostname=host if source=="running" else None,serial=ident["serial_observed"],
            source=source,content=content,vlans=active if source=="running" else (stored or None),
            operational_vlans=active,identity=ident,hostkey_sha256=ident["hostkey_sha256"],
            evidence_type=getattr(cli,"evidence_type","cisco_ios"))


def request(desired,t):
    if type(desired) is not dict or not desired or set(desired)-{"hostname","vlans"}:
        raise IOSFault("entrada","Informe hostname e/ou VLANs.")
    host = desired.get("hostname")
    if "hostname" in desired and (not isinstance(host,str) or not sw.HOST.fullmatch(host)):
        raise IOSFault("entrada","Hostname fora do formato aceito.")
    items = desired.get("vlans",[])
    if not isinstance(items,list) or len(items)>1000 or not (items or host):
        raise IOSFault("entrada","O pedido não contém valores válidos.")
    if items and t["role"]=="router":
        raise IOSFault("entrada","O roteador não recebe operações de VLAN neste formulário.")
    vlans = {}
    for item in items:
        if type(item) is not dict or set(item)!={"id","name"} or type(item["id"]) is not int:
            raise IOSFault("entrada","Cada VLAN requer ID numérico e nome.")
        vid=item["id"]
        if vid in vlans or vid in {901,t.get("mgmt_vlan",1)}:
            raise IOSFault("entrada","O pedido contém VLAN protegida ou ID repetido.")
        vlans[vid]=item["name"]
    if vlans:
        try:
            sw.validate(host or "LAB",vlans,True)
        except sw.Problem as exc:
            raise IOSFault("entrada",str(exc)) from None
    return host,vlans


def comparison(snap,host,vlans,previous=None):
    result = []
    previous = previous or snap
    def row(item,want,actual,old,status):
        result.append(dict(item=item,expected=want,observed=actual,before=old,status=status))
    if host:
        row("Hostname",host,snap["hostname"],previous["hostname"],"existente" if host==snap["hostname"] else "alterado")
    for vid,desired in sorted(vlans.items()):
        present=str(vid) in snap["vlans"]
        actual=snap["vlans"].get(str(vid))
        status=("faltando" if not present else ("existente" if desired==actual else "alterado"))
        row(f"VLAN {vid}",desired,actual,previous["vlans"].get(str(vid)),status)
    if vlans:
        for key in sorted(snap["vlans"],key=int):
            if int(key) not in vlans:
                row(f"VLAN {key}",None,snap["vlans"][key],previous["vlans"].get(key),"extra")
    return result


def commands(cli,snap,host,vlans):
    structure = structural_config(snap["running"])
    svis={int(v) for v in re.findall(r"(?im)^interface Vlan(\d+)[ \t]*$",structure)}
    if set(vlans) & svis:
        raise IOSFault("entrada","O pedido contém uma VLAN com interface de camada 3 protegida.")
    state = sw.State(snap["hostname"],{int(k):v for k,v in (snap["vlans"] or {}).items()},structure)
    cmds = sw.plan(state,host or state.hostname,vlans)
    if any(c.startswith("vlan ") for c in cmds):
        output=sw.show(cli,"show vtp status")
        match=re.search(r"(?im)^Feature\s+VLAN\s*:",output)
        if match:
            output=re.split(r"(?im)^Feature\s+",output[match.end():],maxsplit=1)[0]
        modes=re.findall(r"(?im)^VTP Operating Mode\s*:\s*([a-z]+)",output)
        if not modes or any(v.lower() not in {"off","transparent"} for v in modes):
            raise IOSFault("comando","Só há escrita de VLAN em VTP transparent/off.")
    return cmds


def unmanaged_config(text, host, requested):
    """Compara o restante da running, inclusive atributos em VLANs solicitadas.

    O IOS pode reagrupar várias VLANs numa só declaração. Normalize somente
    essa apresentação e os cabeçalhos do próprio show running-config.
    """
    ordinary = []
    per_vlan = {}
    current = []
    parsed = dict(config_lines(text))
    for index, line in enumerate(text.split("\n")):
        if index not in parsed:
            # Mesmo um "hostname" ou "vlan" literal no banner está fora do pedido.
            ordinary.append(("banner", line))
            continue
        if not line.strip() or line=="!" or line in {"Building configuration...", "Building configuration... "}:
            continue
        if re.fullmatch(r"Current configuration\s*:\s*\d+ bytes",line,re.I):
            continue
        if line.startswith(("! Last configuration change at ", "! NVRAM config last updated at ")):
            continue
        if line.startswith(" ") and current:
            for vid in current:
                if vid not in requested or not line.startswith(" name "):
                    per_vlan.setdefault(vid,[]).append(line)
            continue
        current=[]
        declaration=re.fullmatch(r"vlan ([0-9,-]+)",line)
        if declaration:
            current=list(sw.vlan_config(line))
            for vid in current:
                if vid not in requested:
                    per_vlan.setdefault(vid,[])
        elif not (host and re.fullmatch(r"hostname [A-Za-z0-9.-]+",line)):
            ordinary.append(line)
    return ordinary,per_vlan


def signed(t,snap,desired,expires):
    binding=[t["id"],snap["revision"],desired,expires]
    mac=hmac.new(SIGNER,canonical(binding),hashlib.sha256).hexdigest()
    return f"{expires}.{mac}"


def prepare(target,desired):
    validate_target(target)
    host,vlans=request(desired,target)
    with session(target) as cli:
        snap=snapshot(cli,target)
        authorized(snap["identity"])
        patch=commands(cli,snap,host,vlans)
        expires=int(time.time())+TTL
        return dict(hostname=snap["hostname"],serial=snap["serial"],identity=snap["identity"],
            revision=signed(target,snap,desired,expires), expires_at=expires, patch=patch,
            observed_revision=snap["revision"], observed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            rows=comparison(snap,host,vlans),evidence_type=snap["evidence_type"])


def apply(target,desired,revision,save=False):
    validate_target(target)
    host,vlans=request(desired,target)
    if type(save) is not bool:
        raise IOSFault("entrada","O campo de salvamento exige um booleano.")
    with session(target) as cli:
        before=snapshot(cli,target)
        authorized(before["identity"])
        match=re.fullmatch(r"([0-9]{1,12})\.[0-9a-f]{64}",revision) if isinstance(revision,str) else None
        if not match or not (0 <= int(match[1])-time.time() <= TTL) or not hmac.compare_digest(revision,signed(target,before,desired,int(match[1]))):
            raise IOSFault("obsoleto","A prévia expirou ou o alvo, pedido ou configuração mudou. Gere outra prévia.")
        patch=commands(cli,before,host,vlans)
        try:
            if patch:
                sw.apply_delta(cli,patch)
            after=snapshot(cli,target)
        except Exception:
            try:
                sw.to_exec(cli)
                partial=snapshot(cli,target)
                rows=comparison(partial,host,vlans,before)
            except Exception:
                raise IOSFault("parcial","A aplicação foi interrompida e a releitura ficou indisponível.") from None
            status="comando" if partial["revision"]==before["revision"] else "parcial"
            raise IOSFault(status,"A aplicação foi interrompida. Confira a releitura dos itens.",rows) from None
        authorized(after["identity"])
        if before["serial"] != after["serial"] or before["hostkey_sha256"] != after["hostkey_sha256"]:
            raise IOSFault("identidade","A identidade mudou durante a aplicação.")
        rows=comparison(after,host,vlans,before)
        unchanged_before={k:v for k,v in (before["vlans"] or {}).items() if int(k) not in vlans}
        unchanged_after={k:v for k,v in (after["vlans"] or {}).items() if int(k) not in vlans}
        if unmanaged_config(before["running"],host,vlans)!=unmanaged_config(after["running"],host,vlans):
            raise IOSFault("parcial","A configuração fora do pedido mudou. Confira concorrência antes de salvar.",rows)
        if unchanged_before!=unchanged_after:
            raise IOSFault("parcial","VLANs fora do pedido mudaram. Verifique concorrência antes de salvar.",rows)
        if any(r["status"] in {"faltando","alterado"} for r in rows):
            raise IOSFault("divergencia","O estado relido não corresponde à configuração solicitada.",rows)
        details=[]
        complete=False
        if save:
            state=sw.State(after["hostname"],{int(k):v for k,v in (after["vlans"] or {}).items()},structural_config(after["running"]))
            try:
                complete=sw.persist(cli,state,vlans,bool(patch),details,read_startup=startup_projection)
            except sw.Problem as exc:
                raise IOSFault("save",str(exc),rows,details) from None
        return dict(status="persistencia_limitada" if save and not complete else "ok",
            message="Aceite concluído pela releitura da CLI.",hostname=after["hostname"],serial=after["serial"],
            revision=after["revision"],identity=after["identity"],patch=patch,rows=rows,details=details,saved=save and complete,
            persistence="startup_conferido" if complete else ("parcial" if save else "nao_solicitada"),
            evidence_type=after["evidence_type"])


def save_running(target, revision):
    """Salva a revisão relida do IOS. O aceite cobre hostname e nomes de VLANs."""
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{64}", revision):
        raise IOSFault("entrada", "Selecione a revisão de uma leitura recente do equipamento.")
    with session(target) as cli:
        before = snapshot(cli, target)
        authorized(before["identity"])
        if not hmac.compare_digest(before["revision"], revision):
            raise IOSFault("obsoleto", "A configuração ou a identidade mudou. Releia antes de salvar.")

        active = {int(vid): name for vid, name in (before["vlans"] or {}).items()}
        running = sw.vlan_config(structural_config(before["running"]))
        if any(active.get(vid) != sw.visible(name) for vid, name in running.items()):
            raise IOSFault("divergencia", "A declaração de VLAN na running diverge da tabela ativa. Releia antes de salvar.")

        try:
            reply = sw.checked(cli.save_config(cmd="write memory"))
        except Exception:
            raise IOSFault("save", "Não foi possível confirmar write memory. Releia a startup antes de repetir.") from None
        if not re.search(r"(?im)^[ \t]*(?:\[OK\][ \t]*$|\d+[ \t]+bytes[ \t]+copied\b)", reply):
            raise IOSFault("save", "A CLI não confirmou write memory. Releia a startup antes de repetir.")
        details = ["A CLI confirmou write memory."]
        try:
            startup, hostname, _ = fresh_config(cli, "startup")
            stored = {vid: sw.visible(name) for vid, name in sw.vlan_config(structural_config(startup)).items()}
        except (IOSFault, sw.Problem):
            raise IOSFault("save", "A CLI confirmou a gravação, mas a releitura da startup ficou inconclusiva.",
                           details=details) from None
        if hostname != before["hostname"]:
            raise IOSFault("save", "A CLI confirmou a gravação, mas o hostname na startup diverge.", details=details)
        if (any(active.get(vid) != name for vid, name in stored.items())
                or any(vid not in stored for vid in running)):
            raise IOSFault("save", "A CLI confirmou a gravação, mas os nomes de VLAN da startup divergem.",
                           details=details)

        # VLANs reservadas de fábrica podem não gerar comandos na configuração.
        factory = {1: "default", 1002: "fddi-default", 1003: "token-ring-default",
                   1004: "fddinet-default", 1005: "trnet-default"}
        defaults = sorted(vid for vid in active if vid not in stored and active[vid] == factory.get(vid))
        external = sorted(set(active) - set(stored) - set(defaults))
        details.append(f"Hostname relido na startup: {hostname}.")
        if before["vlans"] is not None:
            details.append(f"Nomes de VLAN conferidos na startup: {len(stored)}.")
        if defaults:
            details.append("VLANs padrão sem declaração na startup: " + ", ".join(map(str, defaults)) + ".")
        database = None
        if external:
            details.append("VLANs ativas sem nome verificável na startup: " + ", ".join(map(str, external)) + ".")
            for path in ("flash:/vlan.dat", "unix:/vlan.dat"):
                try:
                    listing = sw.show(cli, "dir " + path)
                except Exception:
                    continue
                if re.search(r"(?im)^\s*\d+\s+-\S*\s+[1-9]\d*\s+.*\bvlan\.dat\s*$", listing):
                    database = path
                    break
            details.append(f"Base {database} presente. O conteúdo requer validação após reinício controlado."
                           if database else "Base VLAN não confirmada. Valide os nomes após reinício controlado.")
        return dict(status="persistencia_limitada" if external else "ok",
                    message="Gravação confirmada. A conferência cobre o hostname e os nomes de VLAN representados.",
                    hostname=hostname, serial=before["serial"], revision=revision, acknowledged=True,
                    saved=not external, persistence="parcial" if external else "startup_conferido",
                    details=details, evidence_type=before["evidence_type"],
                    verification=dict(startup_hostname=hostname, startup_vlan_ids=sorted(stored),
                                      factory_vlan_ids=defaults, external_vlan_ids=external, vlan_db_file=database))
