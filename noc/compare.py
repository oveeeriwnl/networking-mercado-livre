"""Comparação local de projeções tipadas de get-config, usando apenas RPCs de leitura."""
from . import backups, model
from .model import ProtocolError

LINUX = "ml-linux-switch"
PTX = "junos-ptx-lab"
PDF_VLANS = {"10": "VLAN_DADOS", "20": "VLAN_VOZ", "50": "VLAN_SEGURANÇA"}
HOSTNAME = "SWITCH-AUTOMATIZADO"
PORT_FIELDS = ("description", "enabled", "mode", "access_vlan", "trunk_vlans")
STATUSES = ("conforme", "faltando", "divergente", "extra", "nao_suportado")
ABSENT = object()


def row(item, expected=ABSENT, observed=ABSENT, *, unsupported=False):
    if unsupported:
        status = "nao_suportado"
    elif observed is ABSENT:
        status = "faltando"
    elif expected is ABSENT:
        status = "extra"
    elif expected == observed and type(expected) is type(observed):
        status = "conforme"
    else:
        status = "divergente"
    return {"item": item.replace("~1", "/").replace("~0", "~"), "path": item,
            "expected": None if expected is ABSENT else expected,
            "observed": None if observed is ABSENT else observed, "status": status}


def projected(cfg, profile):
    """Folhas declaradas, com tipos canônicos. Um membro de trunk é um ID de conjunto."""
    items = {}
    if cfg.get("hostname") is not None:
        items["/hostname"] = cfg["hostname"]
    if profile == LINUX:
        for vid, name in cfg["vlans"].items():
            if name is not None:
                items[f"/vlans/{int(vid)}/name"] = name
    for name, port in cfg["interfaces"].items():
        pointer_name = name.replace("~", "~0").replace("/", "~1")
        base = f"/interfaces/{pointer_name}"
        items[base] = name
        for field in PORT_FIELDS if profile == LINUX else ("description", "enabled"):
            value = port.get(field)
            if value is None:
                continue
            if field == "access_vlan":
                if port.get("mode") != "access":
                    continue
                value = int(value)
            elif field == "trunk_vlans":
                if port.get("mode") != "trunk":
                    continue
                ids = [int(v) for v in value]
                if len(ids) != len(set(ids)):
                    raise ProtocolError("modelo", "Resposta de configuração com VLAN repetida no trunk.")
                value = sorted(ids)
            items[f"{base}/{field}"] = value
    return items


def all_rows(wanted, actual):
    # Uma porta totalmente nova/ausente tem uma única linha de presença.
    changed_ports = {p for p in wanted.keys() ^ actual.keys()
                     if p.startswith("/interfaces/") and p.count("/") == 2}
    return [row(p, wanted.get(p, ABSENT), actual.get(p, ABSENT))
            for p in sorted(wanted.keys() | actual.keys())
            if p.rsplit("/", 1)[0] not in changed_ports]


def pdf_rows(actual, profile):
    rows = [row("/hostname", HOSTNAME, actual.get("/hostname", ABSENT))]
    for vid, name in PDF_VLANS.items():
        path = f"/vlans/{vid}/name"
        rows.append(row(path, name, actual.get(path, ABSENT), unsupported=profile == PTX))
    for path, value in sorted(actual.items()):
        if path.startswith("/vlans/") and path.split("/")[2] not in PDF_VLANS:
            rows.append(row(path, observed=value))
        elif path.startswith("/interfaces/") and path.count("/") == 2:
            rows.append(row(path, observed=value))
    return rows


def check_proposal(op, profile):
    if (not isinstance(op, dict) or not isinstance(op.get("kind"), str)
            or op["kind"] not in model.FIELDS or set(op) != {"kind"} | model.FIELDS[op["kind"]]):
        raise ProtocolError("entrada", "Estrutura de proposta inválida.")
    kind = op["kind"]
    if kind == "hostname":
        valid = isinstance(op["hostname"], str) and model.HOST.fullmatch(op["hostname"])
    elif kind == "vlan":
        name = op["name"]
        valid = (2 <= model.integer(op["id"]) <= 1001 and isinstance(name, str)
                 and model.NAME.fullmatch(name) and len(name.encode()) <= 32)
    else:
        port = op["interface"]
        valid = isinstance(port, str) and bool(port) and port.isprintable() and len(port.encode()) <= 128
        if profile == LINUX:
            valid = valid and port in model.PORTS
        if kind == "description":
            value = op["description"]
            valid = valid and isinstance(value, str) and all(c.isprintable() for c in value) and len(value.encode()) <= 128
        elif kind == "admin":
            valid = valid and type(op["enabled"]) is bool
        else:
            values = [op["vlan"]] if kind == "access" else op["vlans"]
            if not isinstance(values, list) or not 1 <= len(values) <= 1000:
                raise ProtocolError("entrada", "Lista de VLANs inválida.")
            ids = [model.integer(v) for v in values]
            valid = valid and len(set(ids)) == len(ids) and all(1 <= v <= 1001 for v in ids)
    if not valid:
        raise ProtocolError("entrada", "Valor incompatível com a operação da proposta.")


def proposal_rows(cfg, actual, op, profile):
    kind = op["kind"]
    if profile == PTX and kind != "hostname":
        field = {"vlan": "/vlans", "description": "/interfaces/*/description",
                 "admin": "/interfaces/*/enabled", "access": "/interfaces/*/access_vlan",
                 "trunk": "/interfaces/*/trunk_vlans"}[kind]
        return [row(field, unsupported=True)]
    expected = projected(model.desired(cfg, op), profile)
    if kind == "hostname":
        paths = ["/hostname"]
    elif kind == "vlan":
        paths = [f"/vlans/{int(op['id'])}/name"]
    else:
        base = f"/interfaces/{op['interface']}/"
        fields = {"description": ["description"], "admin": ["enabled"],
                  "access": ["mode", "access_vlan", "trunk_vlans"],
                  "trunk": ["mode", "access_vlan", "trunk_vlans"]}[kind]
        paths = [base + f for f in fields if base + f in actual or base + f in expected]
    return [row(p, expected.get(p, ABSENT), actual.get(p, ABSENT)) for p in paths]


def compare(target, payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("baseline"), str):
        raise ProtocolError("entrada", "Escolha um perfil, um backup ou uma proposta.")
    kind = payload["baseline"]
    fields = {"pdf": {"baseline"}, "backup": {"baseline", "backup_id"},
              "proposal": {"baseline", "operation"}}
    if kind not in fields or set(payload) != fields[kind]:
        raise ProtocolError("entrada", "Campos incompatíveis com a referência de comparação.")
    profile = target.get("profile", LINUX)
    if profile not in (LINUX, PTX):
        raise ProtocolError("modelo", "Perfil sem projeção de configuração suportada.")
    if kind == "proposal":
        check_proposal(payload["operation"], profile)
    source, saved, rpc = "running", None, []
    if kind == "backup":
        saved = backups.load_baseline(target, payload["backup_id"])
        if saved["profile"] != profile or saved["source"] not in ("running", "startup"):
            raise ProtocolError("identidade", "O perfil ou datastore da captura é incompatível.")
        source = saved["source"]
        rpc.extend(saved.get("rpc", []))
        if not saved.get("serial"):
            raise ProtocolError("identidade", "A comparação com backup exige serial observado na captura. O pin SSH identifica apenas o endpoint.", rpc)
    live = backups.read_live(target, source)
    rpc.extend(live["rpc"])
    if live["source"] != source or live["profile"] != profile:
        raise ProtocolError("identidade", "A leitura foi obtida de outro perfil ou datastore.", rpc)
    if saved and saved["serial"] != live.get("serial"):
        raise ProtocolError("identidade", "A comparação com backup exige o mesmo serial observado nas duas leituras. O pin SSH identifica apenas o endpoint.", rpc)

    cfg = live["config"]
    actual = projected(cfg, profile)
    notes = ["A comparação usa configuração do datastore. Estado de portadora e contadores pertencem à telemetria."]
    if not live.get("serial"):
        notes.append("A sessão autenticou o endpoint pelo pin SSH. A resposta do equipamento não informou um número de série.")
    meta = {"kind": kind, "source": source}
    if kind == "pdf":
        meta["label"] = "Perfil do desafio"
        scope = "Hostname do projeto e nomes das VLANs 10, 20 e 50."
        notes += ["Os três nomes têm a grafia literal da página 2. O hostname com hífen é a escolha compatível do projeto.",
                  "Outras VLANs e interfaces declaradas aparecem como extras informativos fora do pedido."]
        rows = pdf_rows(actual, profile)
    elif kind == "backup":
        meta.update(label="Backup do mesmo equipamento", id=saved["id"], created_at=saved["created_at"])
        if saved.get("sha256"):
            meta["sha256"] = saved["sha256"]
        scope = "Folhas de configuração do mesmo perfil e datastore em dois instantes."
        rows = all_rows(projected(saved["config"], profile), actual)
        if profile == PTX:
            rows.extend([row("/vlans", unsupported=True), row("/interfaces/*/mode", unsupported=True)])
    else:
        meta["label"] = "Proposta do formulário"
        scope = "Somente os campos abrangidos pela operação proposta."
        rows = proposal_rows(cfg, actual, payload["operation"], profile)
    if profile == PTX:
        notes.append("No PTX a projeção lê hostname e propriedades explícitas de interfaces. VLANs e modos L2 estão fora do perfil. A proposta do formulário admite hostname.")
    coverage = {"profile": profile, "source": source, "scope": scope, "notes": notes,
                "identity_scope": "serial_observado" if live.get("serial") else "endpoint_ssh"}
    counts = {name: sum(r["status"] == name for r in rows) for name in STATUSES}
    return {"device": target["name"], "profile": profile, "rows": rows, "baseline": meta,
            "coverage": coverage, "counts": counts, "rpc": rpc}
