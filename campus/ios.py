"""Driver IOS do campus. Os métodos aceitam perfis já resolvidos do manifesto local."""
import base64
from contextlib import contextmanager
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
    return sw.connect(dict(device_type="cisco_ios", host=target["ip"], port=22, username=target["username"],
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
    if not line:
        raise IOSFault("identidade","O show version não identificou um IOS compatível.")
    # Prefira o serial do sistema. Use o identificador de placa quando o IOS só o oferece.
    serial = None
    for pattern in (r"^System serial number\s*:\s*(\S+)",r"^Processor board ID\s+(\S+)"):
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
                scope="serial_observado" if serial else "endpoint_ssh",hostkey_sha256=pin,version=sw.visible(line)[:240])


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
    running = sw.show(cli,"show running-config")
    host = sw.hostname_of(running)
    vlans = active_vlans(cli,t)
    signature = [t["id"],t["ip"],ident["hostkey_sha256"],ident["serial_observed"],running,vlans]
    return dict(hostname=host,serial=ident["serial_observed"],hostkey_sha256=ident["hostkey_sha256"],identity=ident,
                running=running,vlans=vlans,revision=hashlib.sha256(canonical(signature)).hexdigest(),
                model_observed=observed_model(version),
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


def read(target):
    with session(target) as cli:
        report = snapshot(cli,target)
        report["interfaces"] = interfaces(sw.show(cli,"show interfaces"))
        report["switchport_discovery"]="nao_aplicavel"
        if target["role"]!="router":
            try:
                count=attach_switchports(report["interfaces"],sw.show(cli,"show interfaces switchport"))
                report["switchport_discovery"]="observado" if count else "sem_porta_comprovada"
            except sw.Problem:
                report["switchport_discovery"]="indisponivel"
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


def read_source(target,source):
    if source not in ("running","startup"):
        raise IOSFault("entrada","Selecione running ou startup.")
    with session(target) as cli:
        ident = identity(cli,target)
        authorized(ident)
        content = sw.show(cli,"show running-config") if source=="running" else sw.startup(cli)
        if not content:
            raise IOSFault("fonte","A startup-config ainda não existe.")
        host = sw.hostname_of(content)
        try:
            active = active_vlans(cli,target)
        except sw.Problem:
            active = None
        stored = text_map(sw.vlan_config(content)) if target["role"]!="router" else None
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
    svis={int(v) for v in re.findall(r"(?im)^interface Vlan(\d+)[ \t]*$",snap["running"])}
    if set(vlans) & svis:
        raise IOSFault("entrada","O pedido contém uma VLAN com interface de camada 3 protegida.")
    state = sw.State(snap["hostname"],{int(k):v for k,v in (snap["vlans"] or {}).items()},snap["running"])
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
    for line in text.splitlines():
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
            revision=signed(target,snap,desired,expires),expires_at=expires,patch=patch,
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
            state=sw.State(after["hostname"],{int(k):v for k,v in (after["vlans"] or {}).items()},after["running"])
            try:
                complete=sw.persist(cli,state,vlans,bool(patch),details)
            except sw.Problem as exc:
                raise IOSFault("save",str(exc),rows,details) from None
        return dict(status="persistencia_limitada" if save and not complete else "ok",
            message="Aceite concluído pela releitura da CLI.",hostname=after["hostname"],serial=after["serial"],
            revision=after["revision"],identity=after["identity"],patch=patch,rows=rows,details=details,saved=save and complete,
            persistence="startup_conferido" if complete else ("parcial" if save else "nao_solicitada"),
            evidence_type=after["evidence_type"])
