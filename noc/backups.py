"""Backup manual NETCONF no WSL. Apenas get-config, get e consultas operacionais."""
import base64
import binascii
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import hmac
import json
import logging
import threading
import os
from pathlib import Path
import re
import stat
import tempfile

from lxml import etree as E

from . import inventory, junos, model, protocol
from .model import ProtocolError

ID = re.compile(r"[0-9a-f]{32}")
FIELDS = {"profile", "source", "created_at", "hostname", "serial", "bytes", "sha256", "scope"}
HASH = re.compile(r"[0-9a-f]{64}")


def fail():
    return ProtocolError("backup", "Não foi possível conferir o backup privado deste equipamento.")


@contextmanager
def safe_errors():
    try:
        yield
    except ProtocolError:
        raise
    except (OSError, TypeError, KeyError, AttributeError, ValueError, E.LxmlError, binascii.Error):
        # Mensagens de parsers e da biblioteca de arquivos podem conter dados lidos.
        raise fail() from None


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()


def check_source(source):
    if not isinstance(source, str) or source not in ("running", "startup"):
        raise ProtocolError("entrada", "Escolha running ou startup.")


def linux_projection(data):
    switch = model.root(data,"switch")
    host = model.leaf(switch,"hostname")
    if not host.strip() or any(len(switch.findall(model.N+tag)) > 1 for tag in ("vlans","interfaces")):
        raise fail()
    out = {"hostname":host,"vlans":{},"interfaces":{}}
    for rec in switch.findall(model.N+"vlans/"+model.N+"vlan"):
        vid = str(int(model.leaf(rec,"id")))
        if not 1 <= int(vid) <= 4094 or vid in out["vlans"]:
            raise fail()
        out["vlans"][vid] = model.leaf(rec,"name",True)
    for rec in switch.findall(model.N+"interfaces/"+model.N+"interface"):
        port = model.leaf(rec,"name")
        if not port or port in out["interfaces"]:
            raise fail()
        fields = {}
        for xml_key, key in (("description","description"),("mode","mode"),("enabled","enabled"),("access-vlan","access_vlan")):
            value = model.leaf(rec,xml_key,True)
            if value is None:
                continue
            if key == "enabled":
                if value not in {"true","false","1","0"}:
                    raise fail()
                value = value in {"true","1"}
            elif key == "access_vlan":
                value = int(value)
            elif key == "mode" and value not in ("access","trunk"):
                raise fail()
            fields[key] = value
        trunk = [int(n.text) for n in rec.findall(model.N+"trunk-vlan")]
        if trunk:
            if len(trunk) != len(set(trunk)):
                raise fail()
            fields["trunk_vlans"] = sorted(trunk)
        out["interfaces"][port] = fields
    return out


def projection(data, profile):
    if data.tag != "{"+model.NC+"}data":
        raise fail()
    if profile == "ml-linux-switch":
        return linux_projection(data)
    if profile != junos.PROFILE:
        raise ProtocolError("modelo", "Perfil de backup desconhecido.")
    ns = "{"+junos.XNM+"}"
    trees = data.findall(ns+"configuration")
    if len(trees) != 1:
        raise fail()
    tree = trees[0]
    ports = {}
    for item in tree.findall(ns+"interfaces/"+ns+"interface"):
        name = junos.child(item, "name")
        if not name or name in ports:
            raise fail()
        fields = {}
        for leaf in ("description", "enable", "disable"):
            element = item.find(ns+leaf)
            if element is None or element.get("inactive") or item.get("inactive"):
                continue
            if leaf == "description":
                fields["description"] = element.text or ""
            elif "enabled" in fields:
                raise fail()
            else:
                fields["enabled"] = leaf == "enable"
        ports[name] = fields
    return {"hostname": junos.host_leaf(tree).text, "vlans": {}, "interfaces": ports}


def serial_for(cli, rpc, target):
    profile = target.get("profile", "ml-linux-switch")
    if profile == junos.PROFILE:
        sw = junos.nodes(junos.native(cli,rpc,"get-software-information"), "software-information")
        if (len(sw) != 1 or (junos.child(sw[0],"product-model") or "").lower() != junos.HW
                or junos.child(sw[0],"junos-version") != junos.RELEASE):
            raise ProtocolError("identidade", "Modelo ou versão do PTX difere do perfil de backup.")
        records = junos.nodes(junos.native(cli,rpc,"get-chassis-inventory"), "chassis")
        if len(records) != 1:
            raise ProtocolError("identidade","Resposta de chassis ausente ou ambígua.")
        leaves = records[0].xpath("./*[local-name()=\u0027serial-number\u0027]")
        if len(leaves) > 1:
            raise ProtocolError("identidade","O chassis devolveu mais de um número de série.")
        serial = (leaves[0].text or "") if leaves else None
    else:
        data = protocol.call(cli,rpc,"get").data_ele
        serial = model.leaf(model.root(data,"state"), "serial", True)
    if serial is None:
        if target.get("require_serial"):
            raise ProtocolError("identidade", "O agente não confirmou o identificador virtual cadastrado.")
        return None
    if (not isinstance(serial,str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,72}",serial)
            or (target.get("serial") and serial != target["serial"])):
        raise ProtocolError("identidade", "A identidade coletada não confirma o alvo do backup.")
    return serial


def scope_for(target, serial):
    # O comentário depois da chave OpenSSH não integra a identidade criptográfica.
    key = base64.b64decode(target["hostkey"].split()[1],validate=True)
    return digest(canonical([target["ip"],target["port"],target.get("profile","ml-linux-switch"),digest(key),serial]))


@contextmanager
def quiet_session(cli):
    # ncclient usa loggers próprios, inclusive na thread que recebe a resposta.
    # Restrinja a supressão a esta sessão e às threads que efetivamente a servem.
    session = getattr(cli,"_session",None)
    transport = getattr(session,"_transport",None)
    threads = {threading.get_ident(), getattr(session,"ident",None), getattr(transport,"ident",None)}
    threads.discard(None)
    def allow(record):
        return record.thread not in threads and (session is None or getattr(record,"session",None) is not session)
    loggers = [value for name,value in logging.Logger.manager.loggerDict.copy().items()
               if name.split(".")[0] in {"ncclient","paramiko"} and isinstance(value,logging.Logger)]
    for logger in loggers:
        logger.addFilter(allow)
    try:
        yield
    finally:
        for logger in loggers:
            logger.removeFilter(allow)


def collect(target, source):
    check_source(source)
    rpc = []
    profile = target.get("profile","ml-linux-switch")
    with protocol.session(target) as (cli,caps), quiet_session(cli):
        if source=="startup" and protocol.BASE+"startup:1.0" not in {c.split("?")[0] for c in caps}:
            raise ProtocolError("capacidade", "O equipamento não anunciou datastore startup.")
        serial = serial_for(cli,rpc,target)
        netconf_sid = protocol.session_id(cli)
        # Um único get-config integral. Configuração e impressão digital usam estes bytes.
        data = protocol.call(cli,rpc,"get_config",source=source).data_ele
        raw = E.tostring(data, encoding="utf-8", xml_declaration=True, with_tail=False)
    cfg = projection(data,profile)
    return dict(profile=profile, serial=serial, hostname=cfg["hostname"], source=source,
                identity_scope="serial_observado" if serial else "endpoint_ssh", config=cfg, rpc=rpc, netconf_session_id=netconf_sid), raw


def read_live(target, source="running"):
    with safe_errors():
        result, _ = collect(target,source)
        return result


def private_dir(path, create=False):
    if create:
        path.mkdir(mode=0o700,exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700 or info.st_uid != os.getuid():
        raise fail()


def archive(target, serial):
    state = Path(target.get("archive_root") or os.environ.get("NOC_STATE_DIR",inventory.DEFAULT_DIR))
    if os.name != "posix" or not state.is_absolute() or state.resolve() != state:
        raise ProtocolError("backup","Use armazenamento Linux absoluto e privado fora do repositório.")
    if any((p/".git").exists() for p in (state,*state.parents)):
        raise ProtocolError("backup","O armazenamento de backups precisa ficar fora do Git.")
    state.mkdir(mode=0o700,parents=True,exist_ok=True)
    private_dir(state)
    base = state/"backups"
    private_dir(base,create=True)
    scope = scope_for(target,serial)
    directory = base/scope
    private_dir(directory,create=True)
    return scope,directory


def write_file(path, content):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd,"wb") as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())


def read_file(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600
                or info.st_uid != os.getuid() or info.st_nlink != 1):
            raise fail()
        return stream.read()


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def xml_filename(meta):
    host = re.sub(r"[^A-Za-z0-9_.-]", "_", meta["hostname"])[:63]
    instant = datetime.strptime(meta["created_at"], "%Y-%m-%dT%H:%M:%S.%fZ")
    return f"{host}_{instant.strftime('%Y%m%dT%H%M%S.%fZ')}_{meta['source']}.xml"


def inspect(directory, expected_id, scope, profile, serial, with_config=False, *, for_download=False):
    private_dir(directory)
    meta = json.loads(read_file(directory/"metadata.json"))
    if (not isinstance(meta,dict) or set(meta)!=FIELDS or not hmac.compare_digest(digest(canonical(meta))[:32],expected_id)
            or meta["scope"]!=scope or meta["serial"]!=serial or meta["profile"]!=profile
            or meta["source"] not in ("running","startup") or not HASH.fullmatch(meta["sha256"])):
        raise fail()
    raw = read_file(directory/xml_filename(meta))
    if len(raw) != meta["bytes"] or not hmac.compare_digest(digest(raw),meta["sha256"]):
        raise fail()
    data = E.fromstring(raw,parser=E.XMLParser(resolve_entities=False,no_network=True))
    cfg = projection(data,profile)
    if cfg["hostname"]!=meta["hostname"]:
        raise fail()
    public = {k:v for k,v in meta.items() if k!="scope"}
    public["id"]=expected_id
    public["identity_scope"]="serial_observado" if serial else "endpoint_ssh"
    if for_download:
        return xml_filename(meta), raw, public
    if with_config:
        public["config"]=cfg
    return public


def capture(target, source="running"):
    with safe_errors():
        live, raw = collect(target,source)
        scope, parent = archive(target,live["serial"])
        meta = {k:live[k] for k in ("profile","source","hostname","serial")}
        meta.update(created_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
                    sha256=digest(raw), bytes=len(raw), scope=scope)
        sid = digest(canonical(meta))[:32]
        committed = parent/sid
        # A pasta oculta e os dois arquivos só se tornam visíveis como um conjunto
        # depois de sincronizados e relidos. Diretórios pendentes não entram na lista.
        with tempfile.TemporaryDirectory(prefix=".pendente-",dir=parent) as staging:
            temp = Path(staging)/"snapshot"
            private_dir(temp,create=True)
            write_file(temp/xml_filename(meta),raw)
            write_file(temp/"metadata.json",canonical(meta))
            inspect(temp,sid,scope,live["profile"],live["serial"])
            sync_dir(temp)
            if not committed.exists():
                temp.rename(committed)
            sync_dir(parent)
        saved = inspect(committed,sid,scope,live["profile"],live["serial"])
        saved["rpc"] = live["rpc"]
        saved["netconf_session_id"] = live.get("netconf_session_id")
        return saved


def identify_archive(target):
    rpc = []
    with protocol.session(target) as (cli,_), quiet_session(cli):
        serial=serial_for(cli,rpc,target)
    scope,parent=archive(target,serial)
    return rpc,serial,scope,parent


def download(target, snapshot_id):
    """Reabre o XML original somente após confirmar identidade, tamanho e hash."""
    if not isinstance(snapshot_id, str) or not ID.fullmatch(snapshot_id):
        raise ProtocolError("entrada", "Identificador de backup inválido.")
    with safe_errors():
        _, serial, scope, parent = identify_archive(target)
        return inspect(parent / snapshot_id, snapshot_id, scope, target.get("profile", "ml-linux-switch"),
                       serial, for_download=True)


def list_backups(target):
    with safe_errors():
        _,serial,scope,parent = identify_archive(target)
        profile = target.get("profile","ml-linux-switch")
        records = [inspect(p,p.name,scope,profile,serial) for p in parent.iterdir() if ID.fullmatch(p.name)]
        return sorted(records,key=lambda r:r["created_at"],reverse=True)


def load_baseline(target, snapshot_id, live=None):
    if not isinstance(snapshot_id,str) or not ID.fullmatch(snapshot_id):
        raise ProtocolError("entrada","Identificador de backup inválido.")
    with safe_errors():
        # O caller pode ter uma leitura anterior. A identidade do alvo é conferida
        # de novo na sessão autenticada, inclusive se um registro de cadastro mudou.
        rpc,serial,scope,parent = identify_archive(target)
        if live is not None and (live.get("serial") != serial or live.get("profile") != target.get("profile","ml-linux-switch")):
            raise ProtocolError("identidade","A leitura atual e a identidade do backup divergem.")
        item=inspect(parent/snapshot_id,snapshot_id,scope,target.get("profile","ml-linux-switch"),serial,with_config=True)
        item["rpc"]=rpc
        return item
