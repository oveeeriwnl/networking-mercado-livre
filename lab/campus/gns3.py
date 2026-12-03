"""Preparação offline de console para compute GNS3 IOU ou QEMU. Não acessa a rede."""
import argparse
import ipaddress
import os
from pathlib import Path
import re

RFC1918 = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
PORT_PREFIX = {"iou": "Ethernet", "iosv": "GigabitEthernet"}


def management(network):
    if network.version != 4 or not any(network.subnet_of(block) for block in RFC1918):
        raise ValueError("Use uma sub-rede IPv4 de gerência RFC1918.")
    return network


def port_list(profile, value, count):
    prefix = PORT_PREFIX[profile]
    names = value.split(",") if value is not None else [f"{prefix}0/{i}" for i in range(count)]
    pattern = rf"{prefix}(?:0|[1-9][0-9]?)/(?:0|[1-9][0-9]?)"
    if len(names) != count or len(set(names)) != count or any(not re.fullmatch(pattern, n) for n in names):
        raise ValueError(f"Informe {count} portas {prefix} distintas por perfil, no formato completo slot/porta.")
    return names


def campus_design(s, profile):
    if profile not in PORT_PREFIX:
        raise ValueError("CAMPUS_GNS3_PROFILE aceita iou ou iosv.")
    subnet = management(ipaddress.ip_network(os.environ.get("CAMPUS_GNS3_MGMT", s["mgmt"]["subnet"])))
    if not 24 <= subnet.prefixlen <= 29:
        raise ValueError("Gerência GNS3 requer um prefixo entre /24 e /29.")
    sw = port_list(profile, os.environ.get("CAMPUS_GNS3_SWITCH_PORTS"), 4)
    rt = port_list(profile, os.environ.get("CAMPUS_GNS3_ROUTER_PORTS"), 2)
    encap = os.environ.get("CAMPUS_GNS3_TRUNK", "selectable")
    if encap not in ("selectable", "fixed"):
        raise ValueError("CAMPUS_GNS3_TRUNK aceita selectable ou fixed.")
    s["runtime"] = "gns3"
    s["mgmt"] = dict(network="gns3-campus-mgmt", subnet=str(subnet), vlan=99, vrf="CAMPUS-MGMT",
                     ssh_port=22, app_ip=str(subnet[1]))
    for i, n in enumerate(s["nodes"], 2):
        router = n["role"] == "router"
        n.update(ip=str(subnet[i]), mgmt_interface=(rt if router else sw)[0], mgmt_vlan=99,
                 platform=(("Cisco IOL L3" if router else "Cisco IOL L2") if profile == "iou" else
                           ("Cisco IOSv" if router else "Cisco IOSvL2")),
                 kind="iou" if profile == "iou" else "qemu", type="router" if router else "switch")
        del n["mgmt_ipv6"]
    for link in s["links"]:
        for side in ("a", "b"):
            ports = rt if link[side] == "r1" else sw
            index = int(link[side + "_port"].split("/")[-1])
            link[side + "_port"] = ports[index]
    s["trunk_encapsulation"] = encap
    return s


def minimal(args):
    ip = ipaddress.ip_interface(args.mgmt)
    subnet = management(ip.network)
    if subnet.prefixlen > 30 or ip.ip in (subnet.network_address, subnet.broadcast_address):
        raise ValueError("A SVI precisa de IPv4 de host na sub-rede de gerência.")
    port = port_list(args.profile, args.interface, 1)[0]
    template = Path(__file__).resolve().parents[1] / "gns3" / "bootstrap.cfg.in"
    result = template.read_text(encoding="utf-8")
    for field, value in {"MGMT_PORT": port, "MGMT_IP": ip.ip, "MGMT_MASK": subnet.netmask}.items():
        result = result.replace(f"@@{field}@@", str(value))
    print(result, end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PORT_PREFIX, required=True)
    parser.add_argument("--mgmt", required=True, help="IPv4/prefixo da SVI 99")
    parser.add_argument("--interface", required=True, help="porta de gerência conforme show interfaces")
    try:
        minimal(parser.parse_args())
    except (ValueError, OSError) as exc:
        parser.exit(2, f"GNS3: {exc}\n")
