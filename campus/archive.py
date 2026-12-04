"""Arquivo privado de configurações Cisco. As três operações usam apenas leitura do IOS."""
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import hmac
from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import re
import stat
import tempfile

from paramiko import HostKeys, SSHException

from switch_ops import Problem, vlan_config
from lab.campus.private_state import state_root
from . import ios


class ArchiveError(ValueError):
    def __init__(self, category, message, status_code=409):
        self.category = self.status = category
        self.status_code = status_code
        super().__init__(message)


@contextmanager
def local_errors():
    try:
        yield
    except ArchiveError:
        raise
    except (OSError, ValueError, KeyError, TypeError, SSHException, Problem):
        raise ArchiveError("backup", "Confira a identidade, a integridade e os modos do arquivo privado.") from None


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(data):
    return sha256(data).hexdigest()


def private_dir(path, *, create=False):
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700 or info.st_uid != os.getuid():
        raise ArchiveError("permissao", "O catálogo precisa de diretórios privados do usuário com modo 0700.")


def state_directory(root=None):
    path = Path(root or os.environ.get("CAMPUS_STATE_DIR", str(Path.home()/".local/state/ml-campus")))
    try:
        return state_root(path)
    except (ValueError, OSError, RuntimeError):
        raise ArchiveError("permissao", "Confira o proprietário, modo 0700 e filesystem Linux do diretório privado.") from None


def identity(target, observation):
    ip = str(IPv4Address(target["ip"]))
    port = target["port"]
    if type(port) != int or not 1 <= port <= 65535:
        raise ArchiveError("identidade", "Endpoint SSH inválido.")
    observed = observation.get("hostkey_sha256", "")
    host = ip if port == 22 else f"[{ip}]:{port}"
    known = Path(target["known_hosts"])
    if not known.is_absolute() or known.resolve() != known or not known.is_file():
        raise ArchiveError("identidade", "Confira o arquivo fixado de chaves SSH do inventário.")
    pin_file = known.stat()
    if pin_file.st_uid != os.getuid() or pin_file.st_mode & 0o022:
        raise ArchiveError("identidade", "O arquivo fixado de chaves SSH admite alteração por terceiros.")
    entries = HostKeys(str(known)).lookup(host)
    fingerprints = [
        "SHA256:" + base64.b64encode(sha256(key.asbytes()).digest()).decode("ascii").rstrip("=")
        for key in entries.values()
    ] if entries else []
    if not isinstance(observed,str) or not any(hmac.compare_digest(observed, ref) for ref in fingerprints):
        raise ArchiveError("identidade", "A chave SSH observada diverge das chaves fixadas para o endpoint.")
    serial = observation.get("serial") or None
    if serial is not None and (not isinstance(serial, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,96}",serial)):
        raise ArchiveError("identidade", "Identificação serial fora do formato suportado.")
    expected = target.get("expected_serial")
    if expected and expected != serial:
        raise ArchiveError("identidade", "A série observada não confirma a série cadastrada.")
    kind = observation.get("evidence_type")
    fixture = target.get("fixture") is True
    if kind != ("fixture" if fixture else "cisco_ios") or (target.get("evidence_type") == "fixture") != fixture:
        raise ArchiveError("identidade", "O tipo de evidência difere do ambiente selecionado.")
    return {"ip":ip, "port":port, "platform":target["platform"], "hostkey_sha256":observed,
            "serial":serial, "evidence_type":kind}


def archive_folder(identity_fields, root=None):
    base = state_directory(root)/"backups"
    private_dir(base, create=True)
    area = base/identity_fields["evidence_type"]
    private_dir(area, create=True)
    folder = area/digest(canonical(identity_fields))
    private_dir(folder, create=True)
    return folder


def read_private(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        attrs = os.fstat(fd)
        if (not stat.S_ISREG(attrs.st_mode) or attrs.st_nlink != 1
                or stat.S_IMODE(attrs.st_mode) != 0o600 or attrs.st_uid != os.getuid()):
            raise ArchiveError("permissao", "A cópia precisa ser um arquivo privado regular de modo 0600.")
        return stream.read()


def write_private(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def config_name(meta):
    date = datetime.strptime(meta["created_at"], "%Y-%m-%dT%H:%M:%S.%fZ")
    return f"{meta['hostname']}_{date.strftime('%Y%m%dT%H%M%S.%fZ')}_{meta['source']}.cfg"


def source_check(source):
    if source not in ("running","startup"):
        raise ArchiveError("entrada", "Escolha running ou startup.", 400)


def active_vlans(value):
    if value is None:
        return None
    result = {}
    if not isinstance(value, dict):
        raise ArchiveError("modelo", "A tabela VLAN operacional não foi reconhecida.")
    for key, name in value.items():
        number = int(key)
        if (str(number) != str(key) or not 1 <= number <= 4094 or str(number) in result
                or not isinstance(name,str) or not name.strip() or not name.isprintable()):
            raise ArchiveError("modelo", "Uma VLAN operacional tem ID ou nome ambíguo.")
        result[str(number)] = name
    return result


def data_from(response, source):
    if response.get("source") != source:
        raise ArchiveError("fonte", "O datastore lido diverge do solicitado.")
    content = response["content"]
    hostname = ios.configuration_hostname(content)
    if hostname != response["hostname"] or not re.fullmatch(r"[A-Za-z0-9_.-]{1,63}",hostname):
        raise ArchiveError("identidade", "O hostname da configuração difere da identificação do datastore.")
    table = response.get("operational_vlans")
    if "operational_vlans" not in response and source == "running":
        table = response.get("vlans")
    return content.encode("utf-8", "surrogateescape"), active_vlans(table)


def open_copy(folder, sid, device):
    directory = folder/sid
    private_dir(directory)
    meta_raw = read_private(directory/"metadata.json")
    meta = json.loads(meta_raw)
    required = {"identity","source","hostname","created_at","sha256","bytes","vlan_sha256"}
    if (digest(meta_raw)[:32] != sid or meta.get("identity") != device
            or set(meta) not in (required, required | {"independently_verified"})
            or ("independently_verified" in meta and meta["independently_verified"] is not True)):
        raise ArchiveError("integridade", "O catálogo não confirma os metadados da cópia.")
    source_check(meta["source"])
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,63}",meta["hostname"]):
        raise ArchiveError("integridade","O nome privado da configuração é inválido.")
    raw = read_private(directory/config_name(meta))
    table_raw = read_private(directory/"vlans-ativas.json")
    if (digest(raw) != meta["sha256"] or len(raw) != meta["bytes"]
            or digest(table_raw) != meta["vlan_sha256"] or ios.configuration_hostname(raw.decode("utf-8", "surrogateescape")) != meta["hostname"]):
        raise ArchiveError("integridade","O conteúdo ou a tabela VLAN diverge da cópia catalogada.")
    table = active_vlans(json.loads(table_raw))
    public = {k:v for k,v in meta.items() if k != "identity"}
    public.setdefault("independently_verified", False)
    public.update(device, id=sid, identity_scope="serial_observado" if device["serial"] else "endpoint_ssh",
                  vlan_source="show vlan brief" if table is not None else None)
    return public, raw.decode("utf-8", "surrogateescape"), table


def capture(target, source="running"):
    """Lê o alvo e publica atomicamente um diretório completo. Retorna só metadados."""
    source_check(source)
    response = ios.read_source(target,source)
    with local_errors():
        device = identity(target,response)
        raw, table = data_from(response,source)
        # Outra conexão, outra CLI, mesma identidade e mesmos bytes. Só então criar a cópia.
        confirmation = ios.read_source(target, source)
        if identity(target, confirmation) != device:
            raise ArchiveError("identidade", "A segunda sessão identificou outro equipamento.")
        second_raw, second_table = data_from(confirmation, source)
        if raw != second_raw or table != second_table:
            raise ArchiveError("instavel", "As leituras independentes divergiram. O histórico anterior foi preservado.")
        folder = archive_folder(device, target.get("archive_root"))
        table_raw = canonical(table)
        meta = {"identity":device,"hostname":response["hostname"],"source":source,"independently_verified":True,
                "created_at":datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
                "sha256":digest(raw),"bytes":len(raw),"vlan_sha256":digest(table_raw)}
        meta_raw = canonical(meta)
        sid = digest(meta_raw)[:32]
        with tempfile.TemporaryDirectory(prefix=".gravando-", dir=folder) as temporary:
            stage = Path(temporary)/sid
            private_dir(stage,create=True)
            write_private(stage/config_name(meta),raw)
            write_private(stage/"vlans-ativas.json",table_raw)
            write_private(stage/"metadata.json",meta_raw)
            open_copy(Path(temporary),sid,device)
            sync_dir(stage)
            if not (folder/sid).exists():
                stage.rename(folder/sid)
            sync_dir(folder)
        return open_copy(folder,sid,device)[0]


ID = re.compile(r"[0-9a-f]{32}")


def download(target, backup_id):
    """Entrega o datastore arquivado daquela identidade, após verificar recibo e bytes."""
    if not isinstance(backup_id, str) or not ID.fullmatch(backup_id):
        raise ArchiveError("entrada", "ID da cópia inválido.", 400)
    observation = ios.read_identity(target)
    with local_errors():
        device = identity(target, observation)
        folder = archive_folder(device, target.get("archive_root"))
        if not (folder/backup_id).is_dir():
            raise ArchiveError("identidade", "Cópia indisponível para o equipamento cadastrado.", 404)
        meta, content, _ = open_copy(folder, backup_id, device)
        return config_name(meta), content.encode("utf-8", "surrogateescape"), meta


def list_backups(target):
    """Reconhece a instância novamente e confere o conteúdo de cada snapshot."""
    response = ios.read_source(target,"running")
    with local_errors():
        device = identity(target,response)
        folder = archive_folder(device, target.get("archive_root"))
        records = [open_copy(folder,p.name,device)[0] for p in folder.iterdir() if ID.fullmatch(p.name)]
        return sorted(records,key=lambda r:r["created_at"],reverse=True)


def fields(config, table):
    """Projeção de comandos explícitos; valores livres como segredos e banners ficam privados."""
    result = {"/config/hostname":ios.configuration_hostname(config)}
    structure = ios.structural_config(config)
    for number, name in vlan_config(structure).items():
        result[f"/config/vlans/{number}/name"] = name
    for number, name in (table or {}).items():
        result[f"/active/vlans/{number}/name"] = name
    # Apenas campos positivos que o IOS imprimiu. Omissão de uma linha não prova um default operacional.
    port = None
    for line in structure.splitlines():
        if not line.startswith(" "):
            match = re.fullmatch(r"interface ([A-Za-z][\w./:-]{0,79})",line)
            port = match[1] if match else None
            if port:
                result[f"/config/interfaces/{port}"] = port
            continue
        if port is None:
            continue
        field = line.strip()
        path = f"/config/interfaces/{port}/"
        if field in ("shutdown","no shutdown"):
            result[path+"admin"] = field
        elif match := re.fullmatch(r"switchport mode (access|trunk|dot1q-tunnel|dynamic auto|dynamic desirable)",field):
            result[path+"switchport-mode"] = match[1]
        elif match := re.fullmatch(r"switchport (access vlan|trunk native vlan|voice vlan) (\d+)",field):
            result[path+match[1].replace(" ","-")] = int(match[2])
        elif match := re.fullmatch(r"ip address ([0-9.]+) ([0-9.]+)( secondary)?",field):
            ip, mask = IPv4Address(match[1]), IPv4Address(match[2])
            leaf = f"secondary/{ip}" if match[3] else "ipv4"
            result[path+leaf] = f"{ip} {mask}"
        elif match := re.fullmatch(r"encapsulation dot1[Qq] (\d+)( native)?",field):
            result[path+"dot1q"] = int(match[1])
            result[path+"dot1q-native"] = bool(match[2])
    return result


def compare_backup(target, backup_id):
    """Compara observações do mesmo equipamento e fonte sem enviar configuração."""
    if not isinstance(backup_id,str) or not ID.fullmatch(backup_id):
        raise ArchiveError("entrada","ID da cópia inválido.",400)
    live = ios.read_source(target,"running")
    with local_errors():
        device = identity(target,live)
        folder = archive_folder(device, target.get("archive_root"))
        if not (folder/backup_id).is_dir():
            raise ArchiveError("identidade","A cópia não pertence a este equipamento cadastrado.",404)
        meta, previous, before_table = open_copy(folder,backup_id,device)
    source = meta["source"]
    if source == "startup":
        live = ios.read_source(target,"startup")
    with local_errors():
        if identity(target,live) != device:
            raise ArchiveError("identidade","A identidade da releitura diverge da cópia.")
        raw, after_table = data_from(live,source)
        both_tables = before_table is not None and after_table is not None
        expected = fields(previous, before_table if both_tables else None)
        observed = fields(raw.decode("utf-8", "surrogateescape"), after_table if both_tables else None)
        rows = []
        for key in sorted(expected.keys() | observed.keys()):
            if key not in observed:
                status = "faltando"
            elif key not in expected:
                status = "extra"
            else:
                status = "conforme" if expected[key] == observed[key] else "divergente"
            rows.append(dict(item=key,path=key,expected=expected.get(key),observed=observed.get(key),status=status))
        if not both_tables:
            rows.append(dict(item="/active/vlans",path="/active/vlans",expected=None,observed=None,status="nao_suportado"))
        states = ("conforme","faltando","divergente","extra","nao_suportado")
        counts = {s:sum(r["status"] == s for r in rows) for s in states}
        return dict(backup_id=backup_id,source=source,baseline=meta,rows=rows,counts=counts,
                    evidence_type=device["evidence_type"], full_text_sha256_matches=(meta["sha256"] == digest(raw)), coverage={
                        "source":source,"scope":"Hostname, blocos VLAN e campos explícitos de interfaces (admin, IPv4, modo de switchport, VLAN access/voz/nativa e encapsulamento dot1Q). "
                        "Tabela VLAN ativa observada em separado quando disponível nas duas leituras.",
                        "notes":["O SHA cobre o texto integral em UTF-8. Apenas os campos apresentados são comparados semanticamente.",
                                 "A ausência de uma linha da configuração indica comando não declarado; o default operacional depende do IOS.",
                                 "A tabela ativa não comprova persistência de vlan.dat nem a restauração após reboot."]})
