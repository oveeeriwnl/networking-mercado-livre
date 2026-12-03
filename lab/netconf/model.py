"""Modelo XML do laboratório e aplicação de edições ao datastore em memória."""
from copy import deepcopy
from xml.etree import ElementTree as ET

from dataplane import PORTS, validate

NC = "urn:ietf:params:xml:ns:netconf:base:1.0"
NS = "urn:ml:linux-switch"


def q(name, ns=NS):
    return f"{{{ns}}}{name}"


def leaf(root, tag, value):
    el = ET.SubElement(root, q(tag))
    el.text = str(value)
    return el


def config_xml(cfg):
    root = ET.Element(q("switch"))
    leaf(root, "hostname", cfg["hostname"])
    vs = ET.SubElement(root, q("vlans"))
    for vid, name in sorted(cfg["vlans"].items(), key=lambda item: int(item[0])):
        vlan = ET.SubElement(vs, q("vlan"))
        leaf(vlan, "id", vid)
        leaf(vlan, "name", name)
    ints = ET.SubElement(root, q("interfaces"))
    for name in PORTS:
        port = ET.SubElement(ints, q("interface"))
        leaf(port, "name", name)
        d = cfg["interfaces"][name]
        leaf(port, "description", d["description"])
        leaf(port, "enabled", "true" if d["enabled"] else "false")
        leaf(port, "mode", d["mode"])
        if d["mode"] == "access":
            leaf(port, "access-vlan", d["access-vlan"])
        else:
            for vid in sorted(d["trunk-vlan"]):
                leaf(port, "trunk-vlan", vid)
    return root


def state_xml(serial, observations):
    state = ET.Element(q("state"))
    leaf(state, "serial", serial)
    ports = ET.SubElement(state, q("interfaces"))
    for name, values in observations.items():
        port = ET.SubElement(ports, q("interface"))
        leaf(port, "name", name)
        for key, value in values.items():
            leaf(port, key, value)
    return state


SHAPE = {"switch": {"hostname", "vlans", "interfaces"}, "vlans": {"vlan"},
         "vlan": {"id", "name"}, "interfaces": {"interface"},
         "interface": {"name", "description", "enabled", "mode", "access-vlan", "trunk-vlan"}}
KEY = {"interface": "name", "vlan": "id"}


def local(tag):
    if not tag.startswith("{" + NS + "}"):
        raise ValueError("namespace do modelo inválido")
    return tag[len(NS) + 2:]


def merge(parent, change, default):
    name = local(change.tag)
    if name not in SHAPE.get(local(parent.tag), set()):
        raise ValueError(f"elemento desconhecido: {name}")
    op = change.attrib.get(q("operation", NC), default)
    if set(change.attrib) - {q("operation", NC)}:
        raise ValueError("atributo fora do modelo")
    items = parent.findall(change.tag)
    if name in KEY:
        key = change.findtext(q(KEY[name]))
        if not key:
            raise ValueError("chave da lista ausente")
        items = [i for i in items if i.findtext(q(KEY[name])) == key]
    if name == "trunk-vlan":
        items = [i for i in items if i.text == change.text]
    current = items[0] if items else None
    if op in ("remove", "delete"):
        if current is None and op == "delete":
            raise ValueError(f"elemento ausente: {name}")
        if current is not None:
            parent.remove(current)
        return
    if op not in ("merge", "replace", "create", "none"):
        raise ValueError("operação de edição inválida")
    if op == "create" and current is not None:
        raise ValueError(f"elemento existente: {name}")
    if op == "replace" and current is not None:
        parent.remove(current)
        current = None
    if current is None:
        if op == "none":
            raise ValueError(f"caminho de edição ausente: {name}")
        current = ET.SubElement(parent, change.tag)
    if name in SHAPE:
        for child in change:
            merge(current, child, "none" if op == "none" else "merge")
    elif list(change):
        raise ValueError("folha com estrutura inesperada")
    elif op != "none":
        current.text = change.text or ""


def from_xml(root):
    cfg = {"hostname": root.findtext(q("hostname"), ""), "vlans": {}, "interfaces": {}}
    for vlan in root.findall(q("vlans") + "/" + q("vlan")):
        cfg["vlans"][vlan.findtext(q("id"), "")] = vlan.findtext(q("name"), "")
    for port in root.findall(q("interfaces") + "/" + q("interface")):
        name = port.findtext(q("name"))
        enabled = port.findtext(q("enabled"), "true")
        if enabled not in ("true", "false", "1", "0"):
            raise ValueError("enabled inválido")
        p = {"description": port.findtext(q("description"), ""), "enabled": enabled in ("true", "1"),
             "mode": port.findtext(q("mode"), "")}
        if port.find(q("access-vlan")) is not None:
            p["access-vlan"] = int(port.findtext(q("access-vlan")))
        trunk = port.findall(q("trunk-vlan"))
        if trunk:
            p["trunk-vlan"] = sorted(int(e.text) for e in trunk)
        cfg["interfaces"][name] = p
    validate(cfg)
    return cfg


def edit(old, changes, default):
    if changes is None or len(changes) != 1 or changes[0].tag != q("switch"):
        raise ValueError("esperado config/switch no namespace do lab")
    tree = config_xml(old)
    request = changes[0]
    root_op = request.get(q("operation", NC), default)
    if root_op not in ("merge", "replace", "none"):
        raise ValueError("operação incompatível com raiz obrigatória")
    if root_op == "replace":
        tree = ET.Element(q("switch"))
    for child in request:
        merge(tree, child, "none" if root_op == "none" else "merge")
    return from_xml(tree)


def selected(element, spec):
    """Subtree com seleção, ramos de contenção e filtros simples por valor."""
    if spec.tag != element.tag or any(element.get(k) != v for k, v in spec.attrib.items()):
        return None
    if not list(spec):
        if spec.text and spec.text.strip() and (element.text or "") != spec.text:
            return None
        return deepcopy(element)
    matches = [s for s in spec if not list(s) and s.text and s.text.strip()]
    if any(not any(selected(c, s) is not None for c in element.findall(s.tag)) for s in matches):
        return None
    if len(matches) == len(spec):
        return deepcopy(element)
    out = ET.Element(element.tag, element.attrib)
    for child in element:
        for sub in spec.findall(child.tag):
            result = selected(child, sub)
            if result is not None:
                out.append(result)
                break
    return out if len(out) else None
