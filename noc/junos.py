"""Perfil nativo do cJunosEvolved PTX do laboratório. Única escrita: system/host-name."""
import copy
import hashlib
import hmac
import json
import time
from lxml import etree as E

from . import model, protocol
from .model import ProtocolError

PROFILE = "junos-ptx-lab"
XNM = "http://xml.juniper.net/xnm/1.1/xnm"
HW = "ptx10001-36mr"
RELEASE = "25.2R1.8-EVO"
B = protocol.BASE
NEEDED = ("candidate", "confirmed-commit", "validate")


def nodes(tree, name):
    return tree.xpath(".//*[local-name()=$n]", n=name)


def child(node, name):
    items = node.xpath("./*[local-name()=$n]", n=name)
    return (items[0].text or "").strip() if len(items) == 1 else None


def native(cli, trace, command, option=None):
    request = E.Element(command)
    if option:
        E.SubElement(request, option)
    try:
        reply = cli.dispatch(request)
        if not reply.ok:
            raise RuntimeError("rpc-error")
        result = E.fromstring(reply.xml.encode(), parser=E.XMLParser(resolve_entities=False, no_network=True))
    except Exception as exc:
        trace.append(f"{command}: falhou ({type(exc).__name__})")
        raise ProtocolError("rpc", f"Falha no RPC Junos {command}.", trace) from exc
    trace.append(f"{command}: ok")
    return result


def datastore(cli, trace, source):
    data = protocol.call(cli, trace, "get_config", source=source).data_ele
    trees = data.findall("{"+XNM+"}configuration")
    if len(trees) != 1 or len(data) != 1:
        raise ProtocolError("modelo","Resposta Junos sem uma configuração completa e inequívoca.",trace)
    # Junos carimba a raiz com dados do último commit. Eles não são configuração.
    tree = copy.deepcopy(trees[0])
    ignore = {"commit-seconds", "commit-localtime", "commit-user", "changed-seconds", "changed-localtime"}
    for key in list(tree.attrib):
        qualified = E.QName(key)
        if qualified.namespace == f"http://xml.juniper.net/junos/{RELEASE}/junos" and qualified.localname in ignore:
            del tree.attrib[key]
    return tree


def fingerprint(tree):
    normalized = protocol.tree_value(tree)
    return hashlib.sha256(json.dumps(normalized, ensure_ascii=True).encode()).hexdigest()


def host_leaf(tree):
    matches = tree.findall(f"{{{XNM}}}system/{{{XNM}}}host-name")
    if len(matches) != 1 or not matches[0].text:
        raise ProtocolError("modelo","Junos precisa ter um system/host-name explícito e único.")
    return matches[0]


def difference(tree, hostname):
    expected = copy.deepcopy(tree)
    host_leaf(expected).text = hostname
    return fingerprint(expected)


def edit(hostname):
    wrapper = E.Element("{"+model.NC+"}config", nsmap={"nc":model.NC})
    configuration = E.SubElement(wrapper, "configuration")
    configuration.set("xmlns", "")
    E.SubElement(E.SubElement(configuration, "system"), "host-name").text = hostname
    return wrapper


def telemetry(cli, trace):
    result = native(cli, trace, "get-interface-information", "terse")
    live_ports = {}
    config_ports = {}
    for rec in nodes(result,"physical-interface"):
        name = child(rec,"name")
        if not name or name in live_ports:
            raise ProtocolError("modelo","Identidade das interfaces ambígua.",trace)
        admin = child(rec,"admin-status")
        addresses = []
        for unit in rec.xpath("./*[local-name()='logical-interface']"):
            for address in nodes(unit,"ifa-local"):
                if address.text:
                    addresses.append(address.text.strip())
        desc = child(rec,"description")
        live_ports[name] = dict(admin_status=admin, oper_status=child(rec,"oper-status"),
            addresses=addresses, description=desc, rx_packets=None, tx_packets=None)
        config_ports[name] = dict(description=desc, enabled={"up":True,"down":False}.get(admin))
    if not live_ports:
        raise ProtocolError("modelo","Nenhuma porta física foi identificada na telemetria Junos.",trace)
    return config_ports, live_ports


def snapshot(cli, trace, caps, target, tree=None):
    if tree is None:
        tree = datastore(cli, trace, "running")
    software = native(cli,trace,"get-software-information")
    swinfo = nodes(software,"software-information")
    if len(swinfo) != 1:
        raise ProtocolError("identidade","Resposta operacional de software ambígua.",trace)
    device_model, osver = child(swinfo[0],"product-model"), child(swinfo[0],"junos-version")
    if (device_model or "").lower() != HW or osver != RELEASE:
        raise ProtocolError("identidade","Modelo ou versão do PTX diverge do perfil autorizado.",trace)
    chassis = nodes(native(cli,trace,"get-chassis-inventory"),"chassis")
    serial = child(chassis[0],"serial-number") if len(chassis)==1 else None
    observed_host = child(swinfo[0],"host-name")
    config_ports, live_ports = telemetry(cli,trace)
    # A consulta terse pode omitir descrições. Leia as declaradas na configuração.
    for rec in tree.findall(f"{{{XNM}}}interfaces/{{{XNM}}}interface"):
        port = child(rec,"name")
        description = child(rec,"description")
        if port in config_ports and description is not None:
            config_ports[port]["description"] = description
            live_ports[port]["description"] = description
    cfg = dict(hostname=host_leaf(tree).text, vlans={}, interfaces=config_ports)
    match = serial == target["serial"] if serial and target["serial"] else None
    state = dict(serial=serial, serial_observed=serial, serial_declared=target["serial"] or None,
        identity_match=match, serial_scope="Serial apresentado pelo chassis Junos emulado.",
        model=device_model, version=osver, hostname=observed_host, interfaces=live_ports)
    digest = model.revision(target, {"config_sha256":fingerprint(tree)}, serial)
    return dict(device=target["name"], profile=PROFILE, allowed_operations=["hostname"],
        capabilities=caps, revision=digest, config=cfg, state=state, rpc=list(trace))


def ready(snap, op):
    caps = snap["capabilities"]
    if not all(any(uri.startswith(B+key+":") for uri in caps) for key in NEEDED):
        raise ProtocolError("capacidade","O perfil exige candidate, validate e confirmed-commit.",snap["rpc"])
    if snap["state"]["identity_match"] is not True:
        raise ProtocolError("identidade","A escrita no PTX exige serial de chassis coletado e igual ao cadastro.",snap["rpc"])
    if not isinstance(op,dict) or op.get("kind") != "hostname":
        raise ProtocolError("entrada","O perfil PTX permite alterar somente o hostname.")
    return model.desired(snap["config"],op)


def preview(cli, caps, target, op):
    trace = []
    before = datastore(cli,trace,"running")
    snap = snapshot(cli,trace,caps,target,before)
    expected = ready(snap,op)
    if fingerprint(datastore(cli,trace,"candidate")) != fingerprint(before):
        raise ProtocolError("candidate_ocupada","O PTX tem mudanças de terceiros na candidate.",trace)
    return dict(before=snap["config"], expected=expected, revision=snap["revision"],
        delta=model.diff(snap["config"],expected), operation=op, rpc=trace, profile=PROFILE)


def check_pending(cli, trace):
    history = native(cli,trace,"get-commit-revision-information","detail")
    if not nodes(history, "revision"):
        raise ProtocolError("modelo","Junos não informou a revisão de commit em uso.",trace)
    comments = [str(el.text or "").lower() for el in nodes(history,"comment")]
    if any("commit confirmed" in txt and "rollback in" in txt for txt in comments):
        raise ProtocolError("commit_pendente","Há um commit confirmed pendente no equipamento.",trace)


def apply(cli,caps,target,op,revision):
    trace = []
    locked = False
    phase = "leitura"
    before = None
    try:
        protocol.call(cli,trace,"lock",target="candidate")
        locked = True
        before = datastore(cli,trace,"running")
        original = fingerprint(before)
        snap = snapshot(cli,trace,caps,target,before)
        expected = ready(snap,op)
        if not isinstance(revision,str) or not revision.isascii() or not hmac.compare_digest(revision,snap["revision"]):
            raise ProtocolError("obsoleto","A configuração do PTX mudou. Gere outra prévia.")
        if fingerprint(datastore(cli,trace,"candidate")) != original:
            raise ProtocolError("candidate_ocupada","Candidate Junos contém alterações fora desta sessão.",trace)
        hostname = expected["hostname"]
        wanted = difference(before,hostname)
        delta = model.diff(snap["config"],expected)
        if delta:
            check_pending(cli,trace)
            phase = "edicao"
            protocol.call(cli,trace,"edit_config",target="candidate",config=edit(hostname))
            protocol.call(cli,trace,"validate",source="candidate")
            if fingerprint(datastore(cli,trace,"candidate")) != wanted:
                raise ProtocolError("divergencia","A candidate inclui diferenças além do hostname pedido.",trace)
            phase = "confirmado_temporario"
            protocol.call(cli,trace,"commit",confirmed=True,timeout="180")
            trace.append("Commit provisório. Janela de confirmação: 180 segundos.")
            if fingerprint(datastore(cli,trace,"running")) != wanted:
                raise ProtocolError("divergencia","Running Junos divergiu após o commit provisório.",trace)
            # O nome operacional pode atualizar depois da troca da configuração.
            for attempt in range(5):
                after = snapshot(cli,trace,caps,target)
                if after["state"]["hostname"] == hostname:
                    break
                if attempt < 4:
                    time.sleep(1)
            if after["state"]["hostname"] != hostname or after["state"]["serial"] != snap["state"]["serial"]:
                raise ProtocolError("divergencia","A identidade ou o hostname operacional divergiu antes da confirmação.",trace)
            phase = "confirmacao"
            protocol.call(cli,trace,"commit")
        phase = "verificacao"
        final_tree = datastore(cli,trace,"running")
        after = snapshot(cli,trace,caps,target,final_tree)
        if (fingerprint(final_tree)!=wanted or fingerprint(datastore(cli,trace,"candidate"))!=wanted
                or after["state"]["serial"] != snap["state"]["serial"] or after["state"]["hostname"] != hostname):
            raise ProtocolError("divergencia","A leitura final da configuração ou do estado operacional divergiu.",trace)
        return dict(status="ok", profile=PROFILE, message="Hostname verificado na configuração comprometida e na telemetria Junos.",
            before=snap["config"], expected=expected, observed=after["config"], state=after["state"],
            checks=[dict(path="/hostname",expected=hostname,observed=after["config"]["hostname"],ok=True),
                    dict(path="/state/hostname",expected=hostname,observed=after["state"]["hostname"],ok=True)],
            revision=after["revision"], delta=delta, rpc=trace, recovery="")
    except ProtocolError as exc:
        if phase=="edicao":
            try:
                protocol.call(cli,trace,"discard_changes")
                if fingerprint(datastore(cli,trace,"candidate")) != fingerprint(before):
                    raise ProtocolError("rollback","Candidate ainda diverge.")
                exc.recovery="A candidate inicialmente limpa foi restaurada e relida."
            except ProtocolError:
                exc.recovery="Falha ao confirmar descarte. Confira a candidate e o running por console."
        elif phase=="confirmado_temporario":
            exc.recovery="Commit provisório sem confirmação final. Releia o running após rollback da sessão ou expiração de 180 s."
        elif phase in {"confirmacao","verificacao"}:
            exc.recovery="O resultado final exige conferência de running, candidate e histórico de commits antes de nova escrita."
        exc.rpc=trace
        raise
    finally:
        if locked:
            try:
                protocol.call(cli,trace,"unlock",target="candidate")
            except ProtocolError:
                pass
