"""Inventário privado: cadastro descritivo separado da matrícula de SSH."""
from contextlib import contextmanager
import fcntl
from ipaddress import ip_address, ip_network
import json
import os
import re
import stat
import tempfile
import uuid

from . import catalog, settings


FIELDS = {"name", "ip", "port", "platform", "role", "site"}
ROLES = {"core", "access", "router", "switch"}
ALIASES = "inventory-labels.json"
RECORDS = "catalog.json"


def _read(name, default):
    root = settings.state_dir()
    try:
        return json.loads(settings.private_text(root / name, root))
    except FileNotFoundError:
        return default


def save_private(root, filename, value):
    data = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
    if len(data) > 262144:
        raise ValueError("O inventário atingiu o limite do arquivo privado.")
    with tempfile.NamedTemporaryFile("wb", dir=root, prefix=".inventory-", delete=False) as stream:
        temporary = stream.name
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temporary, root / filename)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)


@contextmanager
def editing(root):
    fd = os.open(root / ".inventory.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600):
            raise ValueError("Confira o arquivo privado de edição do inventário.")
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _labels():
    records = _read(ALIASES, {})
    if not isinstance(records, dict) or any(
        not isinstance(key, str) or not isinstance(item, dict) or item.keys() != {"name", "platform"}
        or catalog._field(item, "name", 96) != item["name"]
        or catalog._field(item, "platform", 80) != item["platform"]
        for key, item in records.items()
    ):
        raise ValueError("Confira os rótulos privados do inventário.")
    return records


def presentation(node, labels=None):
    try:
        configured = _labels() if labels is None else labels
    except (OSError, ValueError):
        configured = {}
    override = configured.get(node["id"], {})
    return dict(node, **override)


def _form(values, sites):
    if values.keys() != FIELDS:
        raise ValueError("Preencha nome, IP, porta, modelo, papel e Site.")
    fields = {name: catalog._field(values, name, limit) for name, limit in (
        ("name", 96), ("platform", 80), ("role", 40), ("site", 64),
    )}
    if fields["site"] not in sites or fields["role"] not in ROLES:
        raise ValueError("Escolha Site e papel válidos.")
    if not isinstance(values["ip"], str):
        raise ValueError("Informe um endereço IP, sem URL ou nome DNS.")
    try:
        ip = ip_address(values["ip"])
    except ValueError:
        raise ValueError("Informe um endereço IP, sem URL ou nome DNS.") from None
    port = values["port"]
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Informe uma porta inteira entre 1 e 65535.")
    return dict(fields, ip=str(ip), port=port)


def change(values, nodes, sites, networks, key=None):
    """Só altera apresentação e catálogo. Nunca altera credenciais nem destinos."""
    root = settings.state_dir()
    item = _form(values, sites)
    with editing(root):
        records = _read(RECORDS, [])
        labels = _labels()
        active = [presentation(n, labels) for n in nodes.values()]
        existing = catalog.parse(json.dumps(records), active)
        if key in nodes:
            node = nodes[key]
            if any(item[field] != node.get(field, 22 if field == "port" else None)
                   for field in ("ip", "port", "role", "site")):
                raise ValueError("O destino e o papel são definidos pela matrícula privada do laboratório.")
            if any(n["id"] != key and n["name"].casefold() == item["name"].casefold()
                   for n in active + existing):
                raise ValueError("Já existe um equipamento com esse nome.")
            labels[key] = {field: item[field] for field in ("name", "platform")}
            save_private(root, ALIASES, labels)
            return presentation(node, labels)

        previous = None
        if key is not None:
            if not re.fullmatch(r"catalog:[a-z0-9][a-z0-9._-]{0,63}", key):
                raise KeyError(key)
            raw_key = key.removeprefix("catalog:")
            previous = next((r for r in records if r["id"].casefold() == raw_key), None)
            if previous is None:
                raise KeyError(key)
        # Um cadastro descritivo antigo continua editável com seu endereço original.
        registered = previous and all(previous.get(field) == item[field] for field in ("site", "ip"))
        if not registered:
            address = ip_address(item["ip"])
            approved = (ip_network(prefix) for prefix in networks.get(item["site"], ()))
            if not any(address in network and address not in {network.network_address, network.broadcast_address}
                       for network in approved):
                raise ValueError("Use um endereço pertencente à rede de gerência aprovada para este Site.")
        if previous is None:
            raw_key = uuid.uuid4().hex
            records.append(dict(item, id=raw_key))
        else:
            previous.update(item)

        result = catalog.parse(json.dumps(records), active)
        save_private(root, RECORDS, records)
        return next(record for record in result if record["id"] == "catalog:" + raw_key)


def update_ssh(node, fields, root):
    """Matricula ou altera acesso somente de um IOS aprovado com pin privado."""
    from paramiko import HostKeys
    from .bench_session import write_new

    username, password = fields["username"].strip(), fields["password"]
    if not username and not password:
        raise ValueError("Informe o usuário ou uma nova senha SSH.")
    if username and not re.fullmatch(r"[A-Za-z0-9_.@-]{1,128}", username):
        raise ValueError("Usuário SSH fora do formato aceito.")
    if len(password) > 512 or any(char in password for char in "\r\n\0"):
        raise ValueError("A senha SSH deve caber em uma linha.")
    with editing(root):
        manifest_path = root / "targets.json"
        try:
            manifest = json.loads(settings.private_text(manifest_path, root))
        except FileNotFoundError:
            manifest = {}
        if not isinstance(manifest, dict) or set(manifest) - settings.ROLES.keys():
            raise ValueError("Confira a matrícula privada Cisco.")
        key = node["id"]
        entry = manifest.get(key, {})
        if not isinstance(entry, dict):
            raise ValueError("Confira a matrícula privada desta caixa.")
        pin_path = root / f"{key}.known_hosts"
        if entry.get("known_hosts"):
            pin_path = type(root)(entry["known_hosts"])
        try:
            relative = pin_path.relative_to(root)
            if not relative.parts or relative.parts[0].startswith("."):
                raise ValueError()
            settings.private_text(pin_path, root)
            pinned = HostKeys(str(pin_path))
            endpoint = node["ip"] if node["port"] == 22 else f"[{node['ip']}]:{node['port']}"
            if not pinned.lookup(endpoint):
                raise ValueError()
        except Exception:
            raise ValueError("Fixe no backend a chave de host conferida na console para este endpoint.") from None

        username = username or entry.get("username")
        old = entry.get("password_file")
        if not username or (not old and not password):
            raise ValueError("A primeira matrícula exige usuário e senha SSH.")
        if not password and old:
            try:
                settings.private_text(old, root)
            except (OSError, ValueError):
                raise ValueError("A senha SSH existente não pôde ser confirmada no backend.") from None

        updated = dict(entry, username=username, known_hosts=str(pin_path))
        secret_path = None
        if password:
            secret_path = root / f"{key}.password.{uuid.uuid4().hex}"
            write_new(secret_path, password + "\n")
            updated["password_file"] = str(secret_path)
        manifest[key] = updated
        try:
            save_private(root, "targets.json", manifest)
        except Exception:
            if secret_path is not None:
                secret_path.unlink(missing_ok=True)
            raise
        if password and old and not any(
                record.get("password_file") == old for record in manifest.values() if isinstance(record, dict)):
            old_path = type(root)(old)
            if old_path.parent == root and re.fullmatch(re.escape(key) + r"\.password\.[0-9a-f]{32}", old_path.name):
                try:
                    old_path.unlink(missing_ok=True)
                except OSError:
                    pass
