"""Confere o cabeamento do projeto Linux em arquivo ou no controlador GNS3 2.2."""
import argparse
import base64
from collections import Counter
from getpass import getpass
import ipaddress
import json
from pathlib import Path
import sys
from urllib import error, parse, request
from uuid import UUID


PROJECT = Path(__file__).parent / "linux" / "Atlas-Linux.gns3"
NODES = {"APP": "qemu", "S1": "qemu", "S2": "qemu", "A": "qemu",
         "B": "qemu", "MGMT": "ethernet_switch"}
# GNS3 representa cada ponta com (nome do nó, adaptador, porta do adaptador).
LINKS = (
    (("APP", 0, 0), ("MGMT", 0, 0)),
    (("S1", 0, 0), ("MGMT", 0, 1)),
    (("S2", 0, 0), ("MGMT", 0, 2)),
    (("S1", 1, 0), ("A", 0, 0)),
    (("S1", 2, 0), ("S2", 2, 0)),
    (("S2", 1, 0), ("B", 0, 0)),
)


def verify(nodes, links):
    names = {node["node_id"]: node["name"] for node in nodes}
    roles = {node["name"]: node["node_type"] for node in nodes}
    if len(nodes) != len(NODES) or len(names) != len(nodes) or roles != NODES:
        raise ValueError("Confira os seis nós APP, S1, S2, A, B e MGMT e seus tipos.")
    found = Counter()
    for link in links:
        endpoints = link["nodes"]
        if len(endpoints) != 2:
            raise ValueError("Enlace sem exatamente duas pontas.")
        pair = [(names[end["node_id"]], end["adapter_number"], end["port_number"])
                for end in endpoints]
        found[tuple(sorted(pair))] += 1
    expected = Counter(tuple(sorted(pair)) for pair in LINKS)
    if found != expected:
        raise ValueError(f"Cabos divergentes. Faltam {list((expected-found).elements())}. "
                         f"Extras {list((found-expected).elements())}.")
    return {node["name"]: node.get("status", "sem leitura operacional") for node in nodes}


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Use a URL direta do controlador, sem redirecionamento.")


def controller(api, project, username):
    url = parse.urlsplit(api)
    if (url.scheme not in ("http", "https") or not url.hostname or url.username is not None
            or url.password is not None or url.path.strip("/") or url.query or url.fragment):
        raise ValueError("Informe a origem HTTP(S) do controlador, sem caminho nem credenciais.")
    headers = {"Accept": "application/json"}
    if username:
        local = url.hostname.lower() == "localhost"
        if not local:
            try:
                local = ipaddress.ip_address(url.hostname).is_loopback
            except ValueError:
                pass
        if not local and url.scheme != "https":
            raise ValueError("Para autenticação use HTTPS ou um túnel local para o controlador.")
        if ":" in username:
            raise ValueError("Nome de usuário inválido para Basic.")
        token = base64.b64encode((username + ":" + getpass("Senha da API: ")).encode())
        headers["Authorization"] = "Basic " + token.decode("ascii")
    opener = request.build_opener(NoRedirect, request.ProxyHandler({}))
    def get(path):
        req = request.Request(api.rstrip("/") + "/v2/" + path, headers=headers)
        with opener.open(req, timeout=6) as response:
            return json.load(response)
    version = get("version")["version"]
    if not version.startswith("2.2."):
        raise ValueError(f"Este verificador usa a API do GNS3 2.2 (controlador: {version}).")
    prefix = f"projects/{project}/"
    return version, verify(get(prefix + "nodes"), get(prefix + "links"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arquivo", type=Path, help="arquivo .gns3 alternativo para conferir")
    parser.add_argument("--api", help="origem do controlador GNS3 2.2")
    parser.add_argument("--projeto", type=UUID, help="UUID do projeto já aberto")
    parser.add_argument("--usuario", help="usuário da API Basic; senha solicitada no terminal")
    args = parser.parse_args()
    if bool(args.api) != bool(args.projeto) or (args.api and args.arquivo) or (args.usuario and not args.api):
        parser.error("Escolha --arquivo ou a combinação --api e --projeto.")
    if args.api:
        version, states = controller(args.api, args.projeto, args.usuario)
        source = "API GNS3 " + version
    else:
        data = json.loads((args.arquivo or PROJECT).read_text(encoding="utf-8"))
        if data.get("type") != "topology" or data.get("revision") != 9:
            raise ValueError("Esperado projeto GNS3 2.2, formato de topologia revisão 9.")
        states = verify(data["topology"]["nodes"], data["topology"]["links"])
        source = "arquivo de topologia"
    print(f"Origem: {source}. 6 nós e 6 cabos conferidos nas duas pontas.")
    for name, status in sorted(states.items()):
        print(f"  {name}: {status}")
    print("O boot do Linux, as sessões NETCONF e o tráfego exigem sondas nos convidados.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, error.URLError) as exc:
        sys.exit(f"Falha na conferência: {exc}")
