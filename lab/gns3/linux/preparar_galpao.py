"""Gera mídias derivadas e mapa GNS3 do galpão a partir de uma mídia Linux da banca."""
import argparse
import gzip
import io
import json
from pathlib import Path
import shutil
import uuid
import zipfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]


def newc(entries):
    out = io.BytesIO()
    for ino, (name, data, mode) in enumerate([*entries, ("TRAILER!!!", b"", 0)], 1):
        name = name.encode() + b"\0"
        fields = (ino, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name), 0)
        out.write(b"070701" + b"".join(f"{v:08x}".encode() for v in fields) + name)
        out.write(b"\0" * (-out.tell() % 4))
        out.write(data)
        out.write(b"\0" * (-out.tell() % 4))
    return out.getvalue()


def prepare(media, dest):
    if dest.exists():
        raise ValueError("Escolha um diretório de saída novo.")
    sources = ["atlas-vmlinuz", "atlas-initrd.gz", "atlas-state.qcow2"]
    if not all((media / s).is_file() for s in sources):
        raise ValueError("Faltam arquivos da mídia Linux da banca.")
    # Overlay unicamente de código público. Os discos de estado são clones individuais.
    init = (HERE/"init-guest.sh").read_text()
    start = '''if grep -qw atlas.galpao=1 /proc/cmdline; then
    umask 077
    case "$role" in
        S1|S2) if [ -s /var/lib/atlas-gns3/client.pub ]; then
            python3 lab/gns3/linux/guest.py "$role" start >>/var/lib/atlas-gns3/agente.log 2>&1 </dev/null &
        fi ;;
    esac
fi
'''
    marker = 'echo "ATLAS_READY $role"'
    if init.count(marker) != 1:
        raise ValueError("Inicializador incompatível com esta versão.")
    entries = [("init", init.replace(marker, start + marker).encode(), 0o100755)]
    for source in (HERE/"guest.py", REPO/"lab/netconf/server.py"):
        entries.append(("opt/atlas/" + source.relative_to(REPO).as_posix(), source.read_bytes(), 0o100644))
    dest.mkdir(mode=0o700, parents=True)
    for s in sources:
        shutil.copyfile(media/s, dest/("atlas-galpao-cfg.gz" if s == "atlas-initrd.gz" else s))
    with (dest/"atlas-galpao-cfg.gz").open("ab") as output:
        output.write(gzip.compress(newc(entries), mtime=0))
    topo = json.loads((HERE/"Atlas-Linux.gns3").read_text())
    topo.update(project_id=str(uuid.uuid4()), name="Atlas-Galpao-S1-S2")
    node_ids = {n["node_id"]: str(uuid.uuid4()) for n in topo["topology"]["nodes"]}
    for link in topo["topology"]["links"]:
        link["link_id"] = str(uuid.uuid4())
        for end in link["nodes"]:
            end["node_id"] = node_ids[end["node_id"]]
    for n in topo["topology"]["nodes"]:
        n["node_id"] = node_ids[n["node_id"]]
        if n["node_type"] != "qemu":
            continue
        n["properties"]["kernel_command_line"] += " atlas.galpao=1"
        n["properties"]["initrd"] = "atlas-galpao-cfg.gz"
    mgmt = next(n for n in topo["topology"]["nodes"] if n["name"] == "MGMT")
    ports = mgmt["properties"]["ports_mapping"]
    ports.append(dict(ports[-1], name="Ethernet3", port_number=3))
    cloud = {"node_id": str(uuid.uuid4()), "name": "MGMT-ATLAS", "node_type": "cloud",
             "compute_id": "local", "properties": {"ports_mapping": [
                 {"type":"udp", "name":"Atlas local", "port_number":0, "lport":18841,
                  "rhost":"127.0.0.1", "rport":18840}]},
             "symbol": ":/symbols/cloud.svg", "x":-170, "y":-120, "z":1,
             "label":{"text":"MGMT-ATLAS","x":0,"y":-22,"rotation":0}}
    topo["topology"]["nodes"].append(cloud)
    topo["topology"]["links"].append({"link_id":str(uuid.uuid4()), "nodes":[
        {"node_id":cloud["node_id"],"adapter_number":0,"port_number":0},
        {"node_id":mgmt["node_id"],"adapter_number":0,"port_number":3}]})
    text = json.dumps(topo, ensure_ascii=False, indent=2).encode()
    (dest/"Atlas-Galpao.gns3").write_bytes(text)
    with zipfile.ZipFile(dest/"Atlas-Galpao.gns3project", "x") as archive:
        archive.writestr("project.gns3", text)
    return topo["project_id"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("midia", type=Path)
    parser.add_argument("saida", type=Path)
    args = parser.parse_args()
    print(prepare(args.midia, args.saida))
