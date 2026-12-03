"""Aceite HTTP da APP isolada do projeto GNS3 Linux."""
import argparse
import http.cookiejar
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, ProxyHandler, Request, build_opener

# Usa a mesma vinculação entre endpoint, pin, serial e leitura que a prévia do painel.
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from noc.model import revision

MANIFESTO = Path("/var/lib/atlas-gns3/targets.json")
ALVOS = {"198.18.68.2": "ML-LNX-001", "198.18.68.3": "ML-LNX-002"}
VLANS = {10: "VLAN_DADOS", 20: "VLAN_VOZ", 50: "VLAN_SEGURANÇA"}
LEITURAS = {"get: ok", "get-config running: ok", "get-config startup: ok"}
GRAVA = {"edit-config running: ok", "copy-config startup: ok"}
CONTAGENS = ("conforme", "faltando", "divergente", "extra", "nao_suportado")


class Falha(Exception):
    """Somente mensagens controladas podem chegar ao recibo."""


def exigir(condicao, mensagem):
    if not condicao:
        raise Falha(mensagem)


def registrar(etapa, **campos):
    print(json.dumps({"etapa": etapa, **campos}, ensure_ascii=True), flush=True)


class TokenHTML(HTMLParser):
    valor = ""

    def handle_starttag(self, tag, attrs):
        campos = dict(attrs)
        if tag == "meta" and campos.get("name") == "noc-token":
            self.valor = campos.get("content", "")


class SemRedirecionamento(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Portal:
    def __init__(self):
        self.http = build_opener(ProxyHandler({}), SemRedirecionamento(),
                                 HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.token = ""
        parser = TokenHTML()
        parser.feed(self.enviar("/", html=True))
        exigir(re.fullmatch(r"[A-Za-z0-9_-]{32,128}", parser.valor), "Página local sem token do painel.")
        self.token = parser.valor

    def enviar(self, caminho, dados=None, *, html=False):
        headers = {"Accept": "text/html" if html else "application/json"}
        body = None
        if dados is not None:
            body = json.dumps(dados).encode()
            headers.update({"Content-Type": "application/json", "X-NOC-Token": self.token})
        req = Request("http://127.0.0.1:5000" + caminho, data=body, headers=headers)
        try:
            with self.http.open(req, timeout=60) as resp:
                raw = resp.read(1024 * 1024 + 1)
                exigir(len(raw) <= 1024 * 1024, "Resposta acima do limite do ensaio.")
                return raw.decode() if html else json.loads(raw)
        except HTTPError as exc:
            raise Falha(f"HTTP {exc.code} em {caminho}. Releia o estado antes de repetir.") from None
        except (URLError, TimeoutError) as exc:
            raise Falha(f"Sem confirmação HTTP em {caminho}. Confira a APP e releia os alvos.") from exc


def ambiente():
    info = MANIFESTO.lstat()
    exigir(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o077,
           "Manifesto da APP ausente, não privado ou de outro usuário.")
    alvos = json.loads(MANIFESTO.read_bytes())
    exigir(isinstance(alvos, list) and len(alvos) == 2, "O manifesto precisa ter exatamente S1 e S2.")
    por_ip = {item["ip"]: item for item in alvos}
    exigir(set(por_ip) == set(ALVOS), "Os endereços divergem do projeto GNS3.")
    pins = set()
    for ip, s in ALVOS.items():
        item = por_ip[ip]
        exigir(item["serial"] == s and item["port"] == 830
               and item.get("profile", "ml-linux-switch") == "ml-linux-switch",
               "Perfil, serial ou porta diferentes da bancada GNS3.")
        pin = item["hostkey"].split()
        exigir(len(pin) >= 2 and pin[0] in {"ssh-ed25519", "ecdsa-sha2-nistp256", "ssh-rsa"},
               "Chave SSH pública sem pin válido no manifesto da APP.")
        pins.add(pin[1])
    exigir(len(pins) == 2, "É necessária uma chave SSH exclusiva em cada switch.")
    interfaces = subprocess.run(["ip", "-j", "-4", "addr", "show"], check=True, timeout=8,
                                capture_output=True)
    exigir(any(addr["local"] == "198.18.68.1" and addr["prefixlen"] == 29
               for iface in json.loads(interfaces.stdout) for addr in iface["addr_info"]),
           "A APP precisa de 198.18.68.1/29 no enlace de gestão.")
    return por_ip


def caminho(alvo):
    return f"/api/targets/{alvo['id']}"


def ler(painel, alvo):
    dado = painel.enviar(caminho(alvo))
    estado = dado["state"]
    exigir(dado["profile"] == "ml-linux-switch" and estado["serial_observed"] == alvo["serial"]
           and estado["identity_match"] is True, "Identidade observada diferente do pin/serial esperado.")
    exigir(dado["revision"] == revision(alvo, dado["config"], alvo["serial"]),
           "A revisão do painel não corresponde à chave SSH inscrita nesta APP.")
    exigir({"get: ok", "get-config running: ok"} <= set(dado["rpc"]),
           "Leitura sem prova de get e get-config independentes.")
    exigir(set(estado["interfaces"]) == {"swp1", "swp2"}, "Interfaces incompatíveis com o cenário.")
    return dado


def estado_vinte(dado):
    cfg, ops = dado["config"], dado["state"]["interfaces"]
    a, t = (cfg["interfaces"][n] for n in ("swp1", "swp2"))
    return (all(cfg["vlans"].get(str(k)) == v for k, v in VLANS.items())
            and a["mode"] == "access" and a["access_vlan"] == 20 and t["mode"] == "trunk"
            and set(VLANS) <= set(t["trunk_vlans"]) and a["enabled"] and t["enabled"]
            and all(ops[n]["oper_status"] == "up" for n in ("swp1", "swp2")))


def aplicar(painel, alvo, op, *, repeticao=False):
    route = caminho(alvo)
    plano = painel.enviar(route + "/preview", op)
    exigir(plano["operation"] == op and plano["revision"] == revision(alvo, plano["before"], alvo["serial"]),
           "Prévia vinculada a outra identidade ou operação.")
    exigir(not repeticao or not plano["delta"], "A reaplicação ainda apresentou delta.")
    res = painel.enviar(route + "/apply", {"token": plano["token"]})
    exigir(res["status"] == "ok" and res["state"]["serial_observed"] == alvo["serial"]
           and res["checks"] and all(c["ok"] is True for c in res["checks"])
           and res["delta"] == plano["delta"] and res["startup"] == res["observed"] == plano["expected"],
           "A resposta ao apply não comprovou a configuração desejada e a startup.")
    rpc = set(res["rpc"])
    exigir(LEITURAS <= rpc, "Faltou releitura de running, startup ou telemetria.")
    exigir(not repeticao or not GRAVA.intersection(rpc), "RPC de escrita na reaplicação sem delta.")
    registrar("reaplicação" if repeticao else "aplicação", alvo=alvo["serial"], tipo=op["kind"],
              delta=len(res["delta"]), edit_config="edit-config running: ok" in rpc,
              copy_config="copy-config startup: ok" in rpc)


def backup(painel, alvo, origem):
    b = painel.enviar(caminho(alvo) + "/backups", {"source": origem})["backup"]
    exigir(b["serial"] == alvo["serial"] and b["source"] == origem and b["bytes"] > 0
           and re.fullmatch("[0-9a-f]{64}", b["sha256"]) and re.fullmatch("[0-9a-f]{32}", b["id"])
           and set(b["rpc"]) <= LEITURAS, "Recibo de backup sem origem, integridade ou RPC de leitura.")
    registrar("backup", alvo=alvo["serial"], origem=origem, bytes=b["bytes"], sha256=b["sha256"])
    return b


def comparar(painel, alvo, b):
    r = painel.enviar(caminho(alvo) + "/compare", {"baseline": "backup", "backup_id": b["id"]})
    cont = {k: r["counts"][k] for k in CONTAGENS}
    exigir(r["baseline"]["sha256"] == b["sha256"] and r["baseline"]["source"] == b["source"]
           and all(type(v) is int and v >= 0 for v in cont.values()) and cont["conforme"] > 0
           and set(r["rpc"]) <= LEITURAS, "Comparação sem vínculo ao backup ou com RPC inesperado.")
    registrar("comparação", alvo=alvo["serial"], origem=b["source"], **cont)
    return any(cont[k] for k in CONTAGENS if k != "conforme")


def ensaiar(escrever):
    seguros = ambiente()
    painel = Portal()
    inv = painel.enviar("/api/inventory")
    exigir(set(inv["endpoints"]) == set(ALVOS) and len(inv["targets"]) == 2,
           "O painel não pertence exclusivamente a S1 e S2.")
    targets = {}
    for row in inv["targets"]:
        ip, tid = row["ip"], row["id"]
        exigir(ip in ALVOS and row["serial"] == ALVOS[ip] and type(tid) is int and tid > 0
               and tid not in targets, "Cadastro incompatível com o manifesto.")
        alvo = {**seguros[ip], "id": tid}
        targets[tid] = alvo
    exigir({t["ip"] for t in targets.values()} == set(ALVOS), "Alvo ausente no inventário.")
    iniciais = {tid: ler(painel, alvo) for tid, alvo in targets.items()}
    for tid, alvo in targets.items():
        snap = iniciais[tid]
        exigir(snap["config"]["interfaces"]["swp2"]["mode"] == "trunk", "swp2 precisa do perfil trunk nesta bancada.")
        registrar("leitura", alvo=alvo["serial"], get=True, get_config=True, vlan20_pronta=estado_vinte(snap))
    if not escrever:
        return
    previos = {tid: backup(painel, alvo, "running") for tid, alvo in targets.items()}
    for tid, alvo in targets.items():
        for vid, nome in VLANS.items():
            aplicar(painel, alvo, {"kind": "vlan", "id": vid, "name": nome})
        # Preserva a VLAN 1 e os demais membros já existentes no tronco.
        trunk = iniciais[tid]["config"]["interfaces"]["swp2"]
        aplicar(painel, alvo, {"kind": "trunk", "interface": "swp2", "vlans": sorted(set(trunk["trunk_vlans"]) | set(VLANS))})
        acesso = {"kind": "access", "interface": "swp1", "vlan": 20}
        aplicar(painel, alvo, acesso)
        aplicar(painel, alvo, acesso, repeticao=True)
        final = ler(painel, alvo)
        exigir(estado_vinte(final), "Conferir VLANs, membros e oper-status dos cabos de dados no GNS3.")
        mudou = final["config"] != iniciais[tid]["config"]
        exigir(comparar(painel, alvo, previos[tid]) == mudou, "Diff do backup inicial não confirmou a mudança observada.")
        exigir(not comparar(painel, alvo, backup(painel, alvo, "startup")), "Backup final da startup divergiu.")
        registrar("configuração final", alvo=alvo["serial"], access20="swp1", trunk20="swp2", oper="up")


def main():
    parser = argparse.ArgumentParser(description="Na console da APP GNS3, confirme os pins de S1 e S2 e inicie noc.app em loopback:5000. Sem flag, consulta os dois agentes e informa se a VLAN 20 está pronta.")
    parser.add_argument("--aplicar", action="store_true", help="confirma a escrita em S1/S2 do projeto: VLANs 10/20/50, swp1 access 20 e swp2 trunk; persiste startup e backups privados. Depois teste ICMP de A e B.")
    args = parser.parse_args()
    print("ATLAS_ACEITE_START", flush=True)
    registrar("início", utc=datetime.now(timezone.utc).isoformat(), modo="aplicar" if args.aplicar else "ler")
    try:
        ensaiar(args.aplicar)
    except (Falha, KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError) as exc:
        detalhe = str(exc) if isinstance(exc, Falha) else "Confira a APP, o manifesto privado e a resposta do painel."
        registrar("interrompido", motivo=detalhe)
        print("ATLAS_ACEITE_END FALHA", flush=True)
        return 1
    print("ATLAS_ACEITE_END OK", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
