"""Cadastros locais consultivos. Só o cenário define os destinos de automação."""
from ipaddress import ip_address
import json
import re

from . import settings


REQUIRED = {"id", "name", "ip", "role", "platform"}
OPTIONAL = {"serial_declared", "site", "port"}


def _field(record, key, limit):
    value = record.get(key)
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit or not value.isprintable():
        raise ValueError("campo inválido: " + key)
    return value.strip()


def parse(text, nodes):
    records = json.loads(text)
    if not isinstance(records, list) or len(records) > 1000:
        raise ValueError("use uma lista de até 1000 registros")
    identifiers = {node["id"].casefold() for node in nodes}
    addresses = {str(ip_address(node["ip"])) for node in nodes}
    names = {node["name"].casefold() for node in nodes}
    result = []
    for number, record in enumerate(records, 1):
        try:
            if not isinstance(record, dict) or not REQUIRED <= record.keys() <= REQUIRED | OPTIONAL:
                raise ValueError("confira os campos do registro")
            key = _field(record, "id", 64).casefold()
            if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", key):
                raise ValueError("id inválido")
            name = _field(record, "name", 96)
            address = _field(record, "ip", 45)
            try:
                if "%" in address:
                    raise ValueError()
                address = str(ip_address(address))
            except ValueError:
                raise ValueError("IP inválido") from None
            if key in identifiers or address in addresses or name.casefold() in names:
                raise ValueError("id, nome ou IP repetido no inventário")
            identifiers.add(key)
            addresses.add(address)
            names.add(name.casefold())
            site = _field(record, "site", 64) if "site" in record else None
            if site and not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", site):
                raise ValueError("id de localidade inválido")
            port = record.get("port", 22)
            if type(port) is not int or not 1 <= port <= 65535:
                raise ValueError("porta inválida")
            result.append({
                "site": site, "id": "catalog:" + key, "name": name, "ip": address, "port": port,
                "role": _field(record, "role", 40), "platform": _field(record, "platform", 80),
                "serial_declared": _field(record, "serial_declared", 72) if "serial_declared" in record else None,
            })
        except ValueError as exc:
            raise ValueError(f"linha lógica {number}: {exc}") from None
    return result


def load(nodes):
    try:
        contents = settings.private_text(settings.state_dir() / "catalog.json")
    except FileNotFoundError:
        return [], None
    except (OSError, ValueError):
        return [], "Confira a localização, o tamanho e as permissões de catalog.json."
    try:
        return parse(contents, nodes), None
    except (json.JSONDecodeError, RecursionError):
        return [], "Confira a sintaxe JSON de catalog.json."
    except ValueError as exc:
        return [], f"Confira catalog.json ({exc})."
