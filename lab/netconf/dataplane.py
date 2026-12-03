"""Estado de configuração e contadores extraídos por netlink do Linux isolado."""
import json
import os
import re
import socket
import subprocess

PORTS = ("swp1", "swp2")


def run(*args):
    try:
        p = subprocess.run(args, text=True, capture_output=True, timeout=8)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"tempo de resposta excedido em {args[0]}") from exc
    if p.returncode:
        raise RuntimeError(p.stderr.strip()[:300] or f"falha no comando {args[0]}")
    return p.stdout


def baseline(node):
    return {"hostname": f"ML-{node.upper()}",
            "vlans": {"1": "DEFAULT"},
            "interfaces": {"swp1": {"description": "host", "enabled": True, "mode": "access",
                                    "access-vlan": 1},
                           "swp2": {"description": "uplink", "enabled": True, "mode": "trunk",
                                    "trunk-vlan": [1]}}}


def validate(cfg):
    host = cfg["hostname"]
    if not re.fullmatch(r"[a-zA-Z](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", host):
        raise ValueError("hostname inválido")
    vlans = cfg["vlans"]
    if "1" not in vlans or len(vlans) > 256:
        raise ValueError("VLAN 1 obrigatória e limite de 256 VLANs por instância")
    if len(set(vlans.values())) != len(vlans):
        raise ValueError("nomes de VLAN duplicados")
    for vid, name in vlans.items():
        if not vid.isdecimal() or not 1 <= int(vid) <= 4094 or vid != str(int(vid)):
            raise ValueError("ID de VLAN inválido")
        if not re.fullmatch(r"[\w .-]{1,64}", name) or not name.strip():
            raise ValueError("nome de VLAN inválido")
    if set(cfg["interfaces"]) != set(PORTS):
        raise ValueError("interfaces suportadas: swp1 e swp2")
    for port in cfg["interfaces"].values():
        desc = port["description"]
        if len(desc.encode()) > 128 or any(ord(c) < 32 or ord(c) == 127 for c in desc):
            raise ValueError("descrição inválida")
        if type(port["enabled"]) is not bool:
            raise ValueError("enabled deve ser booleano")
        if port["mode"] == "access":
            ids = [port.get("access-vlan")]
            if "trunk-vlan" in port:
                raise ValueError("trunk-vlan em porta access")
        elif port["mode"] == "trunk":
            ids = port.get("trunk-vlan", [])
            if "access-vlan" in port or not ids or len(set(ids)) != len(ids):
                raise ValueError("lista de VLANs de trunk inválida")
        else:
            raise ValueError("modo de interface inválido")
        if any(str(vid) not in vlans for vid in ids):
            raise ValueError("VLAN referenciada não existe")


def links():
    return {row["ifname"]: row for row in json.loads(run("ip", "-s", "-d", "-j", "link", "show"))}


def memberships():
    result = {}
    for row in json.loads(run("bridge", "-j", "vlan", "show")):
        group = {}
        for e in row.get("vlans", []):
            for vid in range(e["vlan"], e.get("vlanEnd", e["vlan"]) + 1):
                group[vid] = set(e.get("flags", []))
        result[row["ifname"]] = group
    return result


def read_config():
    ports = {}
    vlans = {}
    devs, membership = links(), memberships()
    for name, row in devs.items():
        info = row.get("linkinfo", {})
        if info.get("info_kind") == "vlan" and name.startswith("mlv"):
            vid = info["info_data"]["id"]
            if vid not in membership.get("br0", {}):
                raise ValueError(f"VLAN {vid} sem associação local na bridge")
            vlans[str(vid)] = row.get("ifalias", "")
    if set(map(int, vlans)) != set(membership.get("br0", {})):
        raise ValueError("base de VLAN da bridge diverge das interfaces de identificação")
    for name in PORTS:
        row = devs[name]
        vids = membership.get(name, {})
        access = [vid for vid, flags in vids.items() if {"PVID", "Egress Untagged"} <= flags]
        port = {"description": row.get("ifalias", ""), "enabled": "UP" in row["flags"]}
        if len(access) == 1 and len(vids) == 1:
            port.update(mode="access", **{"access-vlan": access[0]})
        elif all(not flags for flags in vids.values()):
            port.update(mode="trunk", **{"trunk-vlan": sorted(vids)})
        else:
            raise ValueError(f"associação híbrida fora do modelo: {name}")
        ports[name] = port
    return {"hostname": socket.gethostname(), "vlans": vlans, "interfaces": ports}


def observed_state():
    rows = links()
    ns = run("ip", "netns", "identify").strip()
    known = {"mlnc-s1", "mlnc-s2", "mlnc-a", "mlnc-b"}
    peers = {r["nsid"]: r.get("name") for r in json.loads(run("ip", "-j", "netns", "list-id"))}
    result = {}
    for name in PORTS:
        row = rows[name]
        stats = row.get("stats64") or row["stats"]
        state = row.get("operstate", "UNKNOWN").lower()
        if state in ("lowerlayerdown", "notpresent"):
            state = "down"
        elif state not in ("up", "down", "dormant"):
            state = "unknown"
        result[name] = {"oper-status": state,
                        "rx-packets": stats["rx"]["packets"], "tx-packets": stats["tx"]["packets"]}
        result[name]["ifindex"] = row["ifindex"]
        if ns in known:
            result[name]["netns"] = ns
        if "link_index" in row and row.get("linkinfo", {}).get("info_kind") == "veth":
            result[name]["peer-ifindex"] = row["link_index"]
            peer = peers.get(row.get("link_netnsid"))
            if peer in known:
                result[name]["peer-netns"] = peer
    return result


def apply(cfg):
    validate(cfg)
    devs, member = links(), memberships()
    for vid, name in cfg["vlans"].items():
        dev = "mlv" + vid
        if int(vid) not in member.get("br0", {}):
            run("bridge", "vlan", "add", "vid", vid, "dev", "br0", "self")
        if dev not in devs:
            run("ip", "link", "add", "link", "br0", "name", dev, "type", "vlan", "id", vid)
        if devs.get(dev, {}).get("ifalias") != name:
            run("ip", "link", "set", "dev", dev, "alias", name)
    for name, port in cfg["interfaces"].items():
        existing = member.get(name, {})
        wanted = ({port["access-vlan"]: {"PVID", "Egress Untagged"}} if port["mode"] == "access"
                  else {vid: set() for vid in port["trunk-vlan"]})
        for vid, flags in existing.items():
            if vid not in wanted or wanted[vid] != flags:
                run("bridge", "vlan", "del", "vid", str(vid), "dev", name)
        for vid, flags in wanted.items():
            if existing.get(vid) != flags:
                options = ["pvid", "untagged"] if flags else []
                run("bridge", "vlan", "add", "vid", str(vid), "dev", name, *options)
        row = devs[name]
        if row.get("ifalias", "") != port["description"]:
            run("ip", "link", "set", "dev", name, "alias", port["description"])
        if ("UP" in row["flags"]) != port["enabled"]:
            run("ip", "link", "set", "dev", name, "up" if port["enabled"] else "down")
    for dev, row in devs.items():
        if re.fullmatch(r"mlv[0-9]+", dev) and dev[3:] not in cfg["vlans"]:
            run("ip", "link", "del", "dev", dev)
    for vid in member.get("br0", {}):
        if str(vid) not in cfg["vlans"]:
            run("bridge", "vlan", "del", "vid", str(vid), "dev", "br0", "self")
    if socket.gethostname() != cfg["hostname"]:
        socket.sethostname(cfg["hostname"].encode("ascii"))


def persist(path, cfg):
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as output:
        json.dump(cfg, output, ensure_ascii=False)
        output.flush()
        os.fsync(output.fileno())
    os.replace(tmp, path)
    directory = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
