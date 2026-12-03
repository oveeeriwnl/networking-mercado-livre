"""Confere o par de interfaces com duas leituras NETCONF independentes do kernel."""
from . import inventory, protocol


def reciprocal(left, right):
    for a, b in ((left, right), (right, left)):
        if not isinstance(a.get("ifindex"), int) or a["ifindex"] <= 0 or a["ifindex"] != b.get("peer_ifindex"):
            return False
        if not a.get("netns") or a["netns"] != b.get("peer_netns"):
            return False
    return True


def observe(db, allowed, target, local):
    # Cada vizinho está no manifesto do operador e precisa declarar o caminho de volta.
    peers = target.get("peers", {})
    if not isinstance(peers, dict) or not peers:
        return local
    registered = {item["ip"]: item for item in inventory.list_targets(db, allowed)}
    cache = {}
    for port, spec in peers.items():
        if not isinstance(spec, dict) or not isinstance(spec.get("ip"), str):
            continue
        other_ip, other_port = spec.get("ip"), spec.get("interface")
        left = local["state"]["interfaces"].get(port)
        if not left or not isinstance(other_port, str) or other_ip == target["ip"] or other_ip not in registered:
            continue
        other = {**allowed[other_ip], **registered[other_ip]}
        back = other.get("peers", {}).get(other_port)
        if not isinstance(back, dict) or back.get("ip") != target["ip"] or back.get("interface") != port:
            continue
        if other_ip not in cache:
            try:
                cache[other_ip] = protocol.read(other)
            except protocol.ProtocolError:
                cache[other_ip] = None
        remote = cache[other_ip]
        if not remote or local["state"].get("identity_match") is False or remote["state"].get("identity_match") is False:
            continue
        right = remote["state"]["interfaces"].get(other_port, {})
        cfg = remote["config"]["interfaces"].get(other_port, {})
        if reciprocal(left, right):
            left["peer"] = dict(device=other["name"], interface=other_port, oper_status=right.get("oper_status"),
                                mode=cfg.get("mode"), access_vlan=cfg.get("access_vlan"),
                                trunk_vlans=cfg.get("trunk_vlans", []), source="NETCONF + veth recíproco")
    return local
