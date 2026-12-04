"""Prepara uma cópia .gns3 para o compute escolhido no controlador v2."""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destino", type=Path, help="caminho novo para a cópia .gns3 da bancada")
    parser.add_argument("--compute", required=True, help="ID obtido em GET /v2/computes")
    parser.add_argument("--qemu", default="qemu-system-x86_64", help="executável descoberto no compute Linux")
    parser.add_argument("--porta-navegador", type=int, metavar="PORTA",
                        help="encaminhar 127.0.0.1:PORTA do compute à NIC privativa da APP")
    args = parser.parse_args()
    if args.porta_navegador is not None and not 1024 <= args.porta_navegador <= 65535:
        parser.error("Use uma porta TCP entre 1024 e 65535 no loopback do compute.")
    if args.destino.suffix != ".gns3" or not args.compute.strip() or not args.qemu.strip():
        parser.error("Informe arquivo .gns3, identificador do compute e executável QEMU.")
    template = Path(__file__).with_name("Atlas-Linux.gns3")
    topology = json.loads(template.read_text(encoding="utf-8"))
    for node in topology["topology"]["nodes"]:
        node["compute_id"] = args.compute
        if node["node_type"] == "qemu":
            props = node["properties"]
            props["qemu_path"] = args.qemu
            if node["name"] == "APP" and args.porta_navegador is not None:
                port = args.porta_navegador
                # Slot alto deixa as NICs de rede da topologia à frente na enumeração PCI.
                opts = (f"-netdev user,id=atlasweb,restrict=on,ipv6=off,"
                        f"hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:5000 "
                        "-device virtio-net-pci,netdev=atlasweb,mac=02:41:54:4c:57:01,addr=0x1e")
                props["options"] = " ".join(filter(None, (props.get("options"), opts)))
                props["kernel_command_line"] += f" atlas.webport={port}"
    args.destino.parent.mkdir(parents=True, exist_ok=True)
    with args.destino.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(topology, output, indent=2, ensure_ascii=False)
        output.write("\n")
    print(f"Projeto {topology['project_id']} preparado em {args.destino}.")


if __name__ == "__main__":
    main()
