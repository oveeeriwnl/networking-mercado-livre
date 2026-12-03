"""Adaptador Atlas do modelo ml-linux-switch, servido pelo subsistema NETCONF do lab."""
from ipaddress import IPv4Address, ip_network
import json
import os
from pathlib import Path
import re
import stat

from lab.campus.private_state import state_root
from noc import backups, compare, model, protocol
from . import ios, settings

PROFILE = "ml-linux-switch"
TRANSPORT = "NETCONF / SSH"
SITE = "galpao-lab"
PLATFORM = "Linux bridge"
ALLOWED_NETWORKS = tuple(ip_network(cidr) for cidr in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "198.18.0.0/15", "127.0.0.0/8"))


def profiles():
    """Só o operador pode matricular os endpoints. Nenhum dado da requisição entra aqui."""
    try:
        manifest = Path(os.environ.get("CAMPUS_LINUX_MANIFEST") or os.environ["NOC_MANIFEST"])
        root = manifest.parent
        if (not manifest.is_absolute() or manifest.resolve() != manifest
                or any((p / ".git").exists() for p in (root, *root.parents))):
            raise ValueError
        if not root.is_dir():
            raise ValueError
        state_root(root)
        entries = json.loads(settings.private_text(manifest, root))
        subnet = ip_network(os.environ.get("NOC_MGMT_CIDR", "198.18.68.0/29"))
        if (not any(subnet.version == net.version and subnet.subnet_of(net) for net in ALLOWED_NETWORKS)
                or subnet.prefixlen < 24 or not isinstance(entries, list) or not 1 <= len(entries) <= 2):
            raise ValueError
        result, endpoints, hostkeys, serials = {}, set(), set(), set()
        for entry in entries:
            name = entry["name"].lower()
            ip = IPv4Address(entry["ip"])
            port = entry["port"]
            serial = entry["serial"]
            pin = entry["hostkey"].split()
            key = Path(entry["key_path"])
            if (name not in {"s1", "s2"} or name in result or ip not in subnet
                    or ip in (subnet.broadcast_address, subnet.network_address) or (ip, port) in endpoints
                    or type(port) is not int or not 1 <= port <= 65535 or len(pin) < 2 or pin[1] in hostkeys
                    or not re.fullmatch(r"[a-z][a-z0-9_-]{0,30}", entry["username"])
                    or entry["username"] in {"root", "admin"} or entry.get("profile", PROFILE) != PROFILE
                    or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,72}", serial) or serial in serials
                    or not key.is_absolute() or key.resolve() != key or key.parent != root):
                raise ValueError
            attr = key.stat()
            if (not stat.S_ISREG(attr.st_mode) or stat.S_IMODE(attr.st_mode) != 0o600
                    or attr.st_uid != os.getuid() or attr.st_nlink != 1):
                raise ValueError
            endpoints.add((ip, port))
            hostkeys.add(pin[1])
            serials.add(serial)
            result[name] = dict(id=name, name=name.upper(), ip=str(ip), port=port, username=entry["username"],
                                hostkey=" ".join(pin[:2]), key_path=str(key), serial=serial, profile=PROFILE,
                                require_serial=True, archive_root=str(settings.state_dir()))
        return result
    except (OSError, ValueError, KeyError, TypeError, AttributeError, model.ProtocolError):
        raise settings.SetupError("Confira o manifesto privado Linux, a rede de gerência, as séries e a matrícula SSH.") from None


def evidence_type():
    return "linux_gns3" if os.environ.get("CAMPUS_LINUX_RUNTIME") == "gns3" else "linux_netconf"


def scenario():
    targets = profiles()
    nodes = [dict(id=t["id"], name=t["name"], ip=t["ip"], port=t["port"], role="switch", platform=PLATFORM,
                  type="linux-bridge", profile=PROFILE, transport=TRANSPORT, mgmt_interface="mgmt0",
                  serial_declared=t["serial"], site=SITE, evidence_type=evidence_type())
             for t in targets.values()]
    links = [dict(a="s1", a_port="swp2", b="s2", b_port="swp2", mode="trunk", site=SITE,
                  source="declarado")] if {"s1", "s2"} <= targets.keys() else []
    return dict(name="Atlas Linux", nodes=nodes, links=links, sites=[dict(id=SITE, name="Galpão de laboratório")],
                default_site=SITE, mgmt=dict(subnet=os.environ.get("NOC_MGMT_CIDR", "198.18.68.0/29")))


def target(node):
    current = profiles().get(node["id"])
    if not current or (node["ip"], node["port"], node["serial_declared"]) != (
            current["ip"], current["port"], current["serial"]):
        raise settings.SetupError("O cadastro Linux mudou. Reinicie o Atlas e confira o alvo.")
    return current


def read(target):
    with protocol.session(target) as (cli, caps), backups.quiet_session(cli):
        snap = protocol.snapshot(cli, [], caps, target)
        sid = protocol.session_id(cli)
    cfg, live = snap["config"], snap["state"]
    ports = {}
    for name, cfg_port in cfg["interfaces"].items():
        observed = live["interfaces"].get(name, {})
        ports[name] = dict(admin="up" if cfg_port["enabled"] else "down",
                           oper=observed.get("oper_status", "unknown"), mode=cfg_port["mode"],
                           description=cfg_port["description"], access_vlan=cfg_port["access_vlan"],
                           trunk_vlans=cfg_port["trunk_vlans"], allowed_vlans=",".join(map(str, cfg_port["trunk_vlans"])),
                           rx_packets=observed.get("rx_packets"), tx_packets=observed.get("tx_packets"))
    return dict(hostname=cfg["hostname"], serial=live["serial"], interfaces=ports, vlans=cfg["vlans"],
                neighbors=[], discovery={}, switchport_discovery="observado", platform=PLATFORM, profile=PROFILE,
                model_observed=None, version=None, transport=TRANSPORT, evidence_type=evidence_type(),
                identity=dict(scope="serial_virtual_observado" if live["serial"] else "endpoint_ssh",
                              serial_declared=target["serial"], serial_match=live["identity_match"]),
                revision=snap["revision"], capabilities=caps, rpc=snap["rpc"], netconf_session_id=sid)


def full_running(target):
    with backups.safe_errors():
        live, raw = backups.collect(target, "running")
        rev = backups.digest(raw)
        return dict(content=raw.decode("utf8"), hostname=live["hostname"], source="NETCONF get-config running",
                    revision=rev, rpc=live["rpc"], netconf_session_id=live.get("netconf_session_id"))


def typed_request(form):
    if not isinstance(form, dict) or set(form) - {"hostname", "vlans"}:
        raise model.ProtocolError("entrada", "Use apenas os campos do formulário.")
    operations = []
    if "hostname" in form:
        operations.append(dict(kind="hostname", hostname=form["hostname"]))
    rows = form.get("vlans", [])
    if not isinstance(rows, list) or len(rows) > 128:
        raise model.ProtocolError("entrada", "Use até 128 linhas de VLAN.")
    vlans = {}
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {"id", "name"} or type(row["id"]) is not int
                or row["id"] in vlans):
            raise model.ProtocolError("entrada", "Cada VLAN precisa de um ID inteiro único e um nome.")
        vlans[row["id"]] = row["name"]
        operations.append(dict(kind="vlan", **row))
    if not operations:
        raise model.ProtocolError("entrada", "Informe hostname ou ao menos uma VLAN.")
    return tuple(operations), vlans


def patch_lines(delta):
    return [f'{row["path"]} ← {row["expected"]}' for row in delta]


def prepare(target, form):
    ops, vlans = typed_request(form)
    with protocol.session(target) as (cli, caps), backups.quiet_session(cli):
        snap = protocol.snapshot(cli, [], caps, target, strict=True)
        protocol.identity_guard(snap, require_serial=True)
        sid = protocol.session_id(cli)
    cfg = snap["config"]
    desired = model.desired_transaction(cfg, ops)
    return dict(hostname=cfg["hostname"], serial=snap["state"]["serial"], revision=snap["revision"],
                patch=patch_lines(model.diff(cfg, desired)), rows=ios.comparison(cfg, form.get("hostname"), vlans),
                rpc=snap["rpc"], netconf_session_id=sid)


def apply(target, form, revision, *, save):
    ops, vlans = typed_request(form)
    with protocol.session(target) as (cli, caps), backups.quiet_session(cli):
        result = protocol.transaction(cli, caps, target, ops, revision, save=save)
        sid = protocol.session_id(cli)
    observed = result["observed"]
    return dict(hostname=observed["hostname"], serial=result["state"]["serial"], status=result["status"],
                message=result["message"], rows=ios.comparison(observed, form.get("hostname"), vlans, result["before"]),
                revision=result["revision"], patch=patch_lines(result["delta"]), rpc=result["rpc"], netconf_session_id=sid, saved=save,
                persistence="startup_conferido" if save else "nao_solicitada", evidence_type=evidence_type())


def capture(target, source):
    return dict(backups.capture(target, source), evidence_type=evidence_type())


def download(target, backup_id):
    return backups.download(target, backup_id)


def list_backups(target):
    return [dict(record, evidence_type=evidence_type()) for record in backups.list_backups(target)]


def compare_backup(target, backup_id):
    return compare.compare(target, dict(baseline="backup", backup_id=backup_id))
