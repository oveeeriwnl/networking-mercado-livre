"""Localidades do inventário. Não concedem acesso nem definem destinos de rede."""
import json
import re
import unicodedata
import uuid

from . import inventory, settings


SITE_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}\Z")


def parse(spec, data):
    if not isinstance(data, dict) or set(data) - {"sites", "default_site", "assignments"}:
        raise ValueError("formato de localidades inválido")
    entries = data.get("sites")
    if not isinstance(entries, list) or len(entries) > 1000:
        raise ValueError("a lista sites deve ter até 1000 localidades")
    names = {}
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {"id", "name"}:
            raise ValueError("cada localidade precisa de id e name")
        key, name = entry["id"], entry["name"]
        if (not isinstance(key, str) or not SITE_ID.fullmatch(key) or key in names
                or not isinstance(name, str) or not 1 <= len(name.strip()) <= 96 or not name.isprintable()):
            raise ValueError("id duplicado ou localidade inválida")
        names[key] = name.strip()
    default = data.get("default_site")
    if default is not None and (not isinstance(default, str) or default not in names):
        raise ValueError("default_site precisa constar em sites")
    assignments = data.get("assignments", {})
    targets = {node["id"] for node in spec["nodes"]}
    if (not isinstance(assignments, dict) or not assignments.keys() <= targets
            or any(not isinstance(key, str) or key not in names for key in assignments.values())):
        raise ValueError("atribuição fora do cenário")
    nodes = []
    for node in spec["nodes"]:
        key = assignments.get(node["id"], node.get("site"))
        nodes.append(dict(node, site=key if key in names else None))
    # A UI mostra os cadastros sem atribuição em um grupo próprio.
    return dict(spec, sites=[{"id": key, "name": name} for key, name in names.items()],
                default_site=default, nodes=nodes)


def load(spec):
    try:
        data = json.loads(settings.private_text(settings.state_dir() / "sites.json"))
    except FileNotFoundError:
        return spec
    except (ValueError, OSError, RecursionError):
        raise settings.SetupError("Confira o JSON e as permissões de sites.json.") from None
    try:
        return parse(spec, data)
    except ValueError as exc:
        raise settings.SetupError(f"Confira sites.json ({exc}).") from None


REGISTRY = "site-registry.json"
SITE_LIMIT = 1000


class Conflict(ValueError):
    """Um nome ou cadastro existente impede a operação."""


def _name_key(name):
    return " ".join(unicodedata.normalize("NFC", name).casefold().split())


def registered(spec, root=None):
    """Leia os novos sites sem reatribuir nós ou alterar o site inicial."""
    root = settings.state_dir() if root is None else root
    try:
        records = json.loads(settings.private_text(root / REGISTRY, root))
    except FileNotFoundError:
        return []
    except (ValueError, OSError, RecursionError):
        raise settings.SetupError("Confira o arquivo privado de sites criados no Atlas.") from None
    try:
        records = parse({"nodes": []}, {"sites": records})["sites"]
        existing = spec.get("sites") or []
        ids = {site["id"] for site in existing}
        names = {_name_key(site["name"]) for site in existing}
        for site in records:
            identity = _name_key(site["name"])
            if site["id"] in ids or identity in names:
                raise ValueError()
            ids.add(site["id"])
            names.add(identity)
        if len(records) + len(existing) > SITE_LIMIT:
            raise ValueError()
    except ValueError:
        raise settings.SetupError("O cadastro privado de sites conflita com o cenário do Atlas.") from None
    return records


def create(spec, name):
    if not isinstance(name, str) or not name.isprintable():
        raise ValueError("Informe um nome de site sem caracteres de controle.")
    name = unicodedata.normalize("NFC", name.strip())
    if not 1 <= len(name) <= 96:
        raise ValueError("Use de 1 a 96 caracteres no nome do site.")
    root = settings.state_dir()
    with inventory.editing(root):
        records = registered(spec, root)
        existing = (spec.get("sites") or []) + records
        if any(_name_key(site["name"]) == _name_key(name) for site in existing):
            raise Conflict("Já existe um site com esse nome.")
        if len(existing) >= SITE_LIMIT:
            raise Conflict("O Atlas atingiu o limite de sites neste cenário.")
        site = {"id": "site-" + uuid.uuid4().hex, "name": name}
        inventory.save_private(root, REGISTRY, records + [site])
        return site


def visitor_scenario():
    # O desenho distribuído com o projeto independe de ajustes de GNS3 e de matrículas.
    from lab.campus.campus import read
    design = read(gns3_enabled=False)
    nodes = [{field: node[field] for field in ("id", "name", "role", "platform", "ip")}
             for node in design["nodes"]]
    links = [{field: link[field] for field in ("a", "a_port", "b", "b_port")}
             for link in design["links"]]
    return dict(name="Visita ao Site Demo", mode="visita", default_site="site-demo",
                sites=[dict(id="site-demo", name="Site Demo Cisco")],
                nodes=[dict(node, site="site-demo", profile="cisco-ios") for node in nodes],
                links=links, loopback={k: design["loopback"][k] for k in ("node", "interface", "prefix")})


def integrated(cisco, previously_configured):
    """Adiciona o site de apresentação sem alterar os IDs e as atribuições dos outros sites."""
    demo_id = "site-demo"
    if (any(s["id"] == demo_id for s in previously_configured["sites"])
            or any(n.get("site") == demo_id for n in previously_configured["nodes"])):
        raise settings.SetupError("O ID reservado site-demo já identifica outro site. Confira sites.json.")
    cisco_nodes = [dict(n, site=demo_id, profile="cisco-ios", transport="SSH / Netmiko")
                   for n in cisco["nodes"]]
    nodes = cisco_nodes + previously_configured["nodes"]
    if len({n["id"] for n in nodes}) != len(nodes):
        raise settings.SetupError("Há IDs de equipamentos repetidos entre os cenários.")
    return dict(name="Atlas integrado", sites=[{"id": demo_id, "name": "Site Demo Cisco"},
                                              *previously_configured["sites"]],
                default_site=demo_id, nodes=nodes, loopback=cisco.get("loopback"),
                links=[*(dict(link, site=demo_id, source="declarado") for link in cisco["links"]),
                       *previously_configured["links"]])
