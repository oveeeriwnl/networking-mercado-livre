"""Modelo de configuração do dataplane Linux do laboratório ML."""
import copy
import hashlib
import json
import re
from lxml import etree as E

NS = "urn:ml:linux-switch"
NC = "urn:ietf:params:xml:ns:netconf:base:1.0"
N = "{" + NS + "}"
PORTS = {"swp1", "swp2"}
HOST = re.compile(r"[A-Za-z](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")
NAME = re.compile(r"[A-Za-z0-9_Çç-]+")
FIELDS = {
    "hostname": {"hostname"}, "vlan": {"id", "name"},
    "description": {"interface", "description"}, "admin": {"interface", "enabled"},
    "access": {"interface", "vlan"}, "trunk": {"interface", "vlans"},
}


class ProtocolError(Exception):
    def __init__(self, status, message, rpc=None, recovery=""):
        super().__init__(message)
        self.status = status
        self.message = message
        self.rpc = list(rpc or [])
        self.recovery = recovery


def leaf(node, key, optional=False):
    elems = node.findall(N + key)
    if len(elems) == 1:
        return elems[0].text or ""
    if not elems and optional:
        return None
    raise ProtocolError("modelo", f"Folha ausente ou repetida no modelo do equipamento: {key}.")


def root(data, name):
    nodes = data.findall(N + name)
    if len(nodes) != 1:
        raise ProtocolError("modelo", f"Resposta NETCONF sem uma raiz {name} inequívoca.")
    return nodes[0]


def require_writable_model(data):
    # copy-config substitui todo o startup. Nenhum objeto externo à projeção
    # comparada pelo painel pode ser gravado junto com a mudança solicitada.
    schema = {"data":{"switch"}, "switch":{"hostname","vlans","interfaces"},
              "vlans":{"vlan"}, "vlan":{"id","name"}, "interfaces":{"interface"},
              "interface":{"name","description","enabled","mode","access-vlan","trunk-vlan"}}
    if data.tag != "{" + NC + "}data":
        raise ProtocolError("modelo", "O get-config não contém um datastore NETCONF reconhecido.")

    def inspect(parent, kind):
        seen = set()
        if parent.attrib or any((child.tail or "").strip() for child in parent):
            raise ProtocolError("modelo", "Datastore com metadados ou conteúdo misto fora do perfil de escrita.")
        for child in parent:
            tag = child.tag
            local = tag[len(N):] if isinstance(tag, str) and tag.startswith(N) else ""
            if local not in schema.get(kind, set()):
                raise ProtocolError("modelo", "Datastore contém dados fora do modelo. Gravação integral bloqueada.")
            if local in seen and local not in {"interface","vlan","trunk-vlan"}:
                raise ProtocolError("modelo", "Datastore contém folha ou contêiner ambíguo.")
            seen.add(local)
            inspect(child, local)
        if len(parent) and (parent.text or "").strip():
            raise ProtocolError("modelo", "Datastore contém texto fora das folhas do modelo.")

    inspect(data, "data")


def config(data):
    node = root(data, "switch")
    out = {"hostname": leaf(node, "hostname"), "vlans": {}, "interfaces": {}}
    for item in node.findall(N + "vlans/" + N + "vlan"):
        vid, name = str(int(leaf(item, "id"))), leaf(item, "name")
        if vid in out["vlans"]:
            raise ProtocolError("modelo", "ID de VLAN repetido no equipamento.")
        out["vlans"][vid] = name
    for item in node.findall(N + "interfaces/" + N + "interface"):
        port, enabled, mode = leaf(item, "name"), leaf(item, "enabled"), leaf(item, "mode")
        if port in out["interfaces"] or enabled not in ("true","false","1","0") or mode not in ("access","trunk"):
            raise ProtocolError("modelo", "Registro de porta incompatível com o modelo de escrita.")
        access = leaf(item, "access-vlan", True)
        trunk = sorted(int(x.text) for x in item.findall(N + "trunk-vlan"))
        if (mode == "access" and (access is None or trunk)) or (mode == "trunk" and (access or not trunk)):
            raise ProtocolError("modelo", "Modo ou membros VLAN inconsistentes no get-config.")
        out["interfaces"][port] = dict(enabled=enabled in ("true","1"), mode=mode,
            description=leaf(item, "description", True) or "", access_vlan=int(access) if access else None,
            trunk_vlans=trunk)
    if not PORTS <= out["interfaces"].keys():
        raise ProtocolError("modelo", "Portas do laboratório ausentes no get-config.")
    return out


def state(data, serial):
    node = root(data, "state")
    actual = leaf(node, "serial", True) or None
    match = (actual == serial) if actual and serial else None
    ports = {}
    for item in node.findall(N + "interfaces/" + N + "interface"):
        port = leaf(item, "name")
        if port in ports:
            raise ProtocolError("modelo", "Estado de interface repetido.")
        ifindex = leaf(item, "ifindex", True)
        peer = leaf(item, "peer-ifindex", True)
        ports[port] = dict(oper_status=leaf(item, "oper-status"), rx_packets=int(leaf(item, "rx-packets")),
                           tx_packets=int(leaf(item, "tx-packets")), ifindex=int(ifindex) if ifindex else None,
                           peer_ifindex=int(peer) if peer else None, netns=leaf(item, "netns", True),
                           peer_netns=leaf(item, "peer-netns", True))
    if not PORTS <= ports.keys():
        raise ProtocolError("modelo", "Portas do laboratório ausentes na telemetria.")
    return dict(serial=actual, serial_observed=actual, serial_declared=serial or None,
                identity_match=match, serial_scope="Identificador da instância virtual do laboratório.", interfaces=ports)


def revision(target, cfg, observed_serial=None):
    identity = [str(target[k]) for k in ("id", "ip", "port", "serial", "hostkey")]
    return hashlib.sha256(json.dumps([identity, observed_serial, cfg], sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def integer(raw):
    if type(raw) is int:
        return raw
    if isinstance(raw, str) and re.fullmatch(r"[0-9]{1,4}", raw):
        return int(raw)
    raise ProtocolError("entrada", "O ID de VLAN precisa ser inteiro.")


def desired(before, op):
    if type(op) is not dict or not isinstance(op.get("kind"), str) or op["kind"] not in FIELDS:
        raise ProtocolError("entrada", "Tipo de operação não reconhecido.")
    kind = op["kind"]
    if set(op) != FIELDS[kind] | {"kind"}:
        raise ProtocolError("entrada", "Campos incompatíveis com a operação.")
    after = copy.deepcopy(before)
    if kind == "hostname":
        if not isinstance(op["hostname"], str) or not HOST.fullmatch(op["hostname"]):
            raise ProtocolError("entrada", "Hostname inválido.")
        after["hostname"] = op["hostname"]
    elif kind == "vlan":
        vid, name = integer(op["id"]), op["name"]
        if not 2 <= vid <= 1001 or not isinstance(name, str) or not NAME.fullmatch(name) or len(name.encode()) > 32:
            raise ProtocolError("entrada", "Use uma VLAN de 2 a 1001 e nome válido de até 32 bytes.")
        if any(k != str(vid) and n.casefold() == name.casefold() for k,n in before["vlans"].items()):
            raise ProtocolError("entrada", "Outra VLAN já utiliza esse nome.")
        after["vlans"][str(vid)] = name
    else:
        name = op["interface"]
        if not isinstance(name, str) or name not in PORTS or name not in before["interfaces"]:
            raise ProtocolError("entrada", "Selecione swp1 ou swp2 do laboratório.")
        port = after["interfaces"][name]
        if kind == "description":
            desc = op["description"]
            if not isinstance(desc, str) or any(not c.isprintable() for c in desc) or len(desc.encode()) > 128:
                raise ProtocolError("entrada", "Descrição inválida. Use até 128 bytes de texto imprimível.")
            port["description"] = desc
        elif kind == "admin":
            if type(op["enabled"]) is not bool:
                raise ProtocolError("entrada", "O estado administrativo exige um booleano.")
            port["enabled"] = op["enabled"]
        else:
            raw = [op["vlan"]] if kind == "access" else op["vlans"]
            if type(raw) is not list or not 1 <= len(raw) <= 1000:
                raise ProtocolError("entrada", "Informe a lista de VLANs cadastradas.")
            ids = [integer(v) for v in raw]
            if len(ids) != len(set(ids)) or any(str(v) not in before["vlans"] or not 1 <= v <= 1001 for v in ids):
                raise ProtocolError("entrada", "Há VLAN ausente, repetida ou fora da faixa do laboratório.")
            port.update(mode=kind, access_vlan=ids[0] if kind == "access" else None,
                        trunk_vlans=sorted(ids) if kind == "trunk" else [])
    return after


def desired_transaction(before, operation):
    """Um lote interno tipado é uma única edição. O portal clássico usa um dict."""
    if not isinstance(operation, tuple):
        return desired(before, operation)
    # Libera os nomes das VLANs participantes para permitir troca de nomes no lote.
    # A validação de cada item continua em desired e o XML só é criado ao final.
    after = copy.deepcopy(before)
    for item in operation:
        if item["kind"] == "vlan":
            after["vlans"].pop(str(item["id"]), None)
    for item in operation:
        after = desired(after, item)
    return after


def diff(before, after, prefix=""):
    out = []
    for k in sorted(set(before) | set(after)):
        old, new = before.get(k), after.get(k)
        path = f"{prefix}/{k}"
        if isinstance(old, dict) and isinstance(new, dict):
            out.extend(diff(old, new, path))
        elif old != new:
            out.append(dict(path=path, before=old, expected=new))
    return out


def payload(current, wanted):
    tree = E.Element("{" + NC + "}config", nsmap={"nc": NC})
    sw = E.SubElement(tree, N+"switch", nsmap={None: NS})

    def add(parent, key, value):
        child = E.SubElement(parent, N+key)
        child.text = str(value)
        return child

    if current["hostname"] != wanted["hostname"]:
        add(sw, "hostname", wanted["hostname"])
    ids = [k for k in set(current["vlans"]) | set(wanted["vlans"]) if current["vlans"].get(k) != wanted["vlans"].get(k)]
    if ids:
        vlans = E.SubElement(sw, N+"vlans")
        for k in sorted(ids, key=int):
            item = E.SubElement(vlans, N+"vlan")
            add(item, "id", k)
            if k in wanted["vlans"]:
                add(item, "name", wanted["vlans"][k])
            else:
                item.set("{"+NC+"}operation", "remove")
    ports = [p for p in PORTS if current["interfaces"][p] != wanted["interfaces"][p]]
    if ports:
        ifs = E.SubElement(sw, N+"interfaces")
        for p in sorted(ports):
            item = E.SubElement(ifs, N+"interface")
            item.set("{"+NC+"}operation", "replace")
            details = wanted["interfaces"][p]
            add(item, "name", p)
            add(item, "description", details["description"])
            add(item, "enabled", str(details["enabled"]).lower())
            add(item, "mode", details["mode"])
            if details["mode"] == "access":
                add(item, "access-vlan", details["access_vlan"])
            for vid in details["trunk_vlans"]:
                add(item, "trunk-vlan", vid)
    return tree
