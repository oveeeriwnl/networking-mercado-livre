"""Cadastro privado e fronteira de confiança dos alvos permitidos pelo operador."""
import ipaddress
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import time
import secrets

DEFAULT_DIR = Path.home() / ".local/state/ml-netconf"
LABEL = re.compile(r"[\w .-]{1,48}", re.UNICODE)
SERIAL = re.compile(r"[a-zA-Z0-9._:-]{0,72}")


class InventoryError(ValueError):
    pass


def directory():
    directory = Path(os.environ.get("NOC_STATE_DIR", DEFAULT_DIR))
    if not directory.is_absolute():
        raise InventoryError("Use um diretório de estado absoluto.")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    private(directory)
    return directory


def private(path):
    info = path.lstat()
    if info.st_uid != os.geteuid() or info.st_mode & 0o077 or stat.S_ISLNK(info.st_mode):
        raise InventoryError("O estado, o manifesto e a chave precisam ser privados e pertencer ao usuário do painel.")


def fields(name, serial):
    if not isinstance(name, str) or not LABEL.fullmatch(name) or not name.strip():
        raise InventoryError("Nome inválido. Use de 1 a 48 letras, espaços, pontos, hífens ou dígitos.")
    if not isinstance(serial, str) or not SERIAL.fullmatch(serial):
        raise InventoryError("Serial inválido. Use até 72 caracteres de identificação ou deixe em branco.")
    return name.strip(), serial


def profiles():
    path = Path(os.environ.get("NOC_MANIFEST", DEFAULT_DIR / "targets.json"))
    if not path.is_absolute():
        raise InventoryError("Use caminho absoluto para o manifesto.")
    private(path)
    subnet = ipaddress.ip_network(os.environ.get("NOC_MGMT_CIDR", "198.18.68.0/29"))
    if subnet.version != 4 or subnet.prefixlen < 24 or subnet.is_multicast or subnet.is_unspecified:
        raise InventoryError("A sub-rede IPv4 de gestão deve ser /24 ou menor em tamanho.")
    values = json.loads(path.read_text(encoding="utf-8"))
    extra_path = os.environ.get("NOC_EXTRA_MANIFEST")
    extra = Path(extra_path) if extra_path else path.with_name("junos-targets.json")
    if extra_path or (extra != path and extra.exists()):
        if not extra.is_absolute() or extra == path:
            raise InventoryError("Caminho inválido para o manifesto adicional.")
        private(extra)
        supplemental = json.loads(extra.read_text(encoding="utf-8"))
        if not isinstance(values, list) or not isinstance(supplemental, list):
            raise InventoryError("Os manifestos devem conter listas de endpoints.")
        values = values + supplemental
    if not isinstance(values, list) or not 1 <= len(values) <= 32:
        raise InventoryError("O manifesto precisa listar de 1 a 32 endpoints.")
    result = {}
    for value in values:
        if not isinstance(value, dict):
            raise InventoryError("Perfil de conexão inválido.")
        address = ipaddress.IPv4Address(value["ip"])
        if address not in subnet or address in {subnet.network_address, subnet.broadcast_address} or address.is_multicast or address.is_unspecified:
            raise InventoryError("Endpoint fora dos endereços utilizáveis da gestão.")
        if str(address) in result:
            raise InventoryError("IP repetido no manifesto.")
        port = value["port"]
        if type(port) != int or not 1 <= port <= 65535:
            raise InventoryError("Porta TCP inválida no manifesto.")
        key = Path(value["key_path"])
        if not key.is_absolute() or not key.is_file():
            raise InventoryError("A chave de acesso do lab precisa ser um arquivo absoluto.")
        private(key)
        if not isinstance(value["hostkey"], str) or len(value["hostkey"].split()) < 2:
            raise InventoryError("Falta a chave pública fixada do endpoint.")
        if not re.fullmatch(r"[a-zA-Z0-9._-]{1,32}", value["username"]):
            raise InventoryError("Usuário NETCONF inválido.")
        name, serial = fields(value["name"], value.get("serial", ""))
        result[str(address)] = dict(value, ip=str(address), name=name, serial=serial)
    return result


def connect():
    path = directory() / "panel.sqlite"
    db = sqlite3.connect(path, timeout=8)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS targets (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, ip TEXT UNIQUE NOT NULL, serial TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS previews (
            token TEXT PRIMARY KEY, session TEXT NOT NULL, target INTEGER NOT NULL,
            binding TEXT NOT NULL, revision TEXT NOT NULL, operation TEXT NOT NULL, expires INTEGER NOT NULL);
    """)
    return db


def list_targets(db, allowed):
    with db:
        for ip, item in allowed.items():
            db.execute("INSERT OR IGNORE INTO targets(name,ip,serial) VALUES(?,?,?)",
                       (item["name"], ip, item["serial"]))
    return [dict(row) for row in db.execute("SELECT id,name,ip,serial FROM targets ORDER BY id")
            if row["ip"] in allowed]


def save_target(db, allowed, data):
    if set(data) != {"name", "ip", "serial"} or not isinstance(data.get("ip"), str) or data["ip"] not in allowed:
        raise InventoryError("Escolha um endereço permitido pelo manifesto do laboratório.")
    name, serial = fields(data["name"], data["serial"])
    with db:
        db.execute("""INSERT INTO targets(name,ip,serial) VALUES(?,?,?)
                      ON CONFLICT(ip) DO UPDATE SET name=excluded.name, serial=excluded.serial""",
                   (name, data["ip"], serial))
        row = db.execute("SELECT id,name,ip,serial FROM targets WHERE ip=?", (data["ip"],)).fetchone()
        db.execute("DELETE FROM previews WHERE target=?", (row["id"],))
    return dict(row)


def get_target(db, allowed, tid):
    row = db.execute("SELECT id,name,ip,serial FROM targets WHERE id=?", (tid,)).fetchone()
    if row is None or row["ip"] not in allowed:
        raise InventoryError("Este equipamento não consta no inventário permitido.")
    return {**allowed[row["ip"]], **dict(row)}


def signature(target):
    import hashlib
    data = json.dumps(target, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def issue(db, sid, target, plan):
    now = int(time.time())
    token = secrets.token_urlsafe(32)
    with db:
        db.execute("DELETE FROM previews WHERE expires<=? OR (session=? AND target=?)", (now, sid, target["id"]))
        db.execute("INSERT INTO previews VALUES(?,?,?,?,?,?,?)",
                   (token, sid, target["id"], signature(target), plan["revision"],
                    json.dumps(plan["operation"], ensure_ascii=False), now + 300))
    return token


def take(db, sid, target, token):
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT * FROM previews WHERE token=? AND session=? AND target=?
                            AND binding=? AND expires>?""",
                         (token, sid, target["id"], signature(target), int(time.time()))).fetchone()
        if row is None:
            raise InventoryError("Prévia expirada, consumida ou vinculada a outro alvo. Gere uma nova prévia.")
        db.execute("DELETE FROM previews WHERE token=?", (token,))
    return json.loads(row["operation"]), row["revision"]
