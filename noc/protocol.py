"""Transações NETCONF no par de switches Linux emulado com o modelo ml-linux-switch."""
from contextlib import contextmanager
from ipaddress import IPv4Address, ip_network
from pathlib import Path
import base64
import binascii
import hmac
import os
import stat
from lxml import etree as E

from . import model
from .model import ProtocolError

BASE = "urn:ietf:params:netconf:capability:"


def connect(target):
    from ncclient import manager

    try:
        address = IPv4Address(target["ip"])
        subnet = ip_network(os.environ.get("NOC_MGMT_CIDR", "198.18.68.0/29"))
        port = target["port"]
        key = Path(target["key_path"])
        pin = target["hostkey"].strip().split()
        decoded = base64.b64decode(pin[1], validate=True)
        keytype = decoded[4:4 + int.from_bytes(decoded[:4], "big")].decode("ascii")
        if (subnet.version != 4 or subnet.prefixlen < 24 or address not in subnet
                or address in {subnet.network_address, subnet.broadcast_address}
                or address.is_multicast or address.is_unspecified or not (type(port) is int and 1 <= port <= 65535)
                or not target["username"] or not key.is_absolute() or not key.is_file()
                or key.is_symlink() or pin[0] != keytype or keytype not in {"ssh-rsa", "ssh-ed25519", "ecdsa-sha2-nistp256"}):
            raise ValueError
        if os.name == "posix" and (stat.S_IMODE(key.stat().st_mode) & 0o077 or key.stat().st_uid != os.getuid()):
            raise ValueError
    except (KeyError, AttributeError, IndexError, TypeError, OSError, ValueError, binascii.Error) as exc:
        raise ProtocolError("inventario", "Confira o IP/SN do laboratório, a porta, o pin SSH e a chave privada local.") from exc
    return manager.connect(host=str(address), port=port, username=target["username"], key_filename=str(key),
        hostkey_verify=True, hostkey_b64=pin[1], unknown_host_cb=lambda *_: False,
        allow_agent=False, look_for_keys=False, timeout=8,
        manager_params={"timeout": 45 if target.get("profile") == "junos-ptx-lab" else 12})


@contextmanager
def session(target):
    try:
        cli = connect(target)
    except ProtocolError:
        raise
    except Exception as exc:
        raise ProtocolError("conexao", "A sessão NETCONF/SSH falhou. Confira alcance, chaves e subsistema.") from exc
    try:
        caps = sorted(str(c) for c in cli.server_capabilities)
        profile = target.get("profile", "ml-linux-switch")
        if profile not in {"ml-linux-switch", "junos-ptx-lab"}:
            raise ProtocolError("modelo","Perfil NETCONF desconhecido no manifesto.")
        if profile == "junos-ptx-lab" and not any("juniper.net/netconf/junos/" in c for c in caps):
            raise ProtocolError("modelo","O dispositivo não anunciou a extensão NETCONF Junos.")
        if profile == "ml-linux-switch" and model.NS not in {c.split("?")[0] for c in caps}:
            raise ProtocolError("modelo", "O equipamento não anunciou o modelo ml-linux-switch.")
        yield cli, caps
    finally:
        try:
            cli.close_session()
        except Exception:
            pass


def session_id(cli):
    """Identificador público da sessão NETCONF anunciado no hello do servidor."""
    value = str(getattr(cli, "session_id", ""))
    return int(value) if value.isascii() and value.isdigit() and 1 <= len(value) <= 10 else None


def call(cli, rpc, name, **params):
    label = name.replace("_", "-")
    ds = params.get("target", params.get("source", ""))
    event = label + (f" {ds}" if ds else "")
    try:
        reply = getattr(cli, name)(**params)
        if not reply.ok:
            raise RuntimeError("rpc-error")
    except Exception as exc:
        tag = str(getattr(exc, "tag", "") or "")
        safe_tag = tag if tag in {"access-denied","in-use","lock-denied","invalid-value","operation-failed",
            "operation-not-supported","data-exists","data-missing","unknown-element"} else type(exc).__name__
        rpc.append(f"{event}: falhou ({safe_tag})")
        raise ProtocolError("rpc", f"Falha em {event} ({safe_tag}).", rpc) from exc
    rpc.append(f"{event}: ok")
    return reply


def configuration(cli, rpc, source="running", *, strict=False):
    reply = call(cli, rpc, "get_config", source=source)
    try:
        if strict:
            model.require_writable_model(reply.data_ele)
        return model.config(reply.data_ele)
    except (TypeError, ValueError, AttributeError) as exc:
        raise ProtocolError("modelo", "A resposta get-config tem valores incompatíveis.", rpc) from exc


def snapshot(cli, rpc, caps, target, *, strict=False):
    cfg = configuration(cli, rpc, strict=strict)
    reply = call(cli, rpc, "get")
    try:
        live = model.state(reply.data_ele, target["serial"])
    except (TypeError, ValueError, AttributeError) as exc:
        raise ProtocolError("modelo", "O estado operacional tem valores incompatíveis.", rpc) from exc
    return dict(device=target["name"], profile="ml-linux-switch", allowed_operations=list(model.FIELDS),
                capabilities=caps, revision=model.revision(target, cfg, live["serial"]),
                config=cfg, state=live, rpc=list(rpc))


def read(target):
    with session(target) as (cli, caps):
        if target.get("profile") == "junos-ptx-lab":
            from . import junos
            return junos.snapshot(cli, [], caps, target)
        return snapshot(cli, [], caps, target)


def identity_guard(snap, *, require_serial=False):
    if require_serial and snap["state"]["identity_match"] is not True:
        raise ProtocolError("identidade", "A leitura não confirma o identificador virtual cadastrado.", snap["rpc"])
    if snap["state"]["identity_match"] is False:
        raise ProtocolError("identidade", "Serial declarado difere do coletado. Revise o cadastro antes de escrever.", snap["rpc"])


def preview(target, operation):
    with session(target) as (cli, caps):
        if target.get("profile") == "junos-ptx-lab":
            from . import junos
            return junos.preview(cli, caps, target, operation)
        snap = snapshot(cli, [], caps, target, strict=True)
    identity_guard(snap)
    after = model.desired(snap["config"], operation)
    return dict(before=snap["config"], expected=after, delta=model.diff(snap["config"], after),
                revision=snap["revision"], operation=operation, rpc=snap["rpc"])


def verify(before, wanted, current, operation):
    if isinstance(operation, tuple):
        rows = {row["path"]: row for item in operation
                for row in verify(before, wanted, current, item)}
        return [rows[path] for path in sorted(rows)]
    # Também verifica o valor pedido quando o delta já era vazio.
    def path_value(tree, path):
        value = tree
        for key in path.strip("/").split("/"):
            if not isinstance(value, dict):
                return None
            value = value.get(key)
        return value

    paths = {d["path"] for d in model.diff(before, wanted) + model.diff(wanted, current)}
    kind = operation["kind"]
    if kind == "hostname":
        paths.add("/hostname")
    elif kind == "vlan":
        paths.add("/vlans/" + str(model.integer(operation["id"])))
    else:
        fields = {"description":["description"], "admin":["enabled"], "access":["mode","access_vlan","trunk_vlans"],
                  "trunk":["mode","access_vlan","trunk_vlans"]}[kind]
        paths.update(f"/interfaces/{operation['interface']}/{k}" for k in fields)
    return [dict(path=p, expected=path_value(wanted,p), observed=path_value(current,p),
                 ok=path_value(wanted,p) == path_value(current,p)) for p in sorted(paths)]


def tree_value(node):
    # Compare o datastore inteiro antes de qualquer commit compartilhado,
    # incluindo módulos que a UI não apresenta. Prefixos XML são irrelevantes.
    if node.tag is E.Comment:
        return ("#comment", node.text or "")
    if node.tag is E.ProcessingInstruction:
        return ("#pi", node.target, node.text or "")
    children = [(tree_value(child), child.tail if (child.tail or "").strip() else "") for child in node]
    value = node.text or ""
    return (node.tag, sorted(node.attrib.items()), value if (not children or value.strip()) else "", children)


def transaction(cli, caps, target, operation, revision, *, save=True):
    capabilities = {v.split("?")[0] for v in caps}
    candidate = BASE+"candidate:1.0" in capabilities
    rollback = BASE+"rollback-on-error:1.0" in capabilities
    validate = any(v in capabilities for v in (BASE+"validate:1.1", BASE+"validate:1.0"))
    if (save and BASE+"startup:1.0" not in capabilities) or not (candidate or (BASE+"writable-running:1.0" in capabilities and rollback)):
        raise ProtocolError("capacidade", "A operação requer startup e candidate ou writable-running com rollback-on-error.")
    edit_ds = "candidate" if candidate else "running"
    rpc = []
    locks = []
    phase = "leitura"
    edit_sent = False
    before = wanted = observed = None
    checks = []
    recovery = ""
    try:
        stores = ["running"] + (["candidate"] if candidate else []) + (["startup"] if save else [])
        for name in stores:
            call(cli, rpc, "lock", target=name)
            locks.append(name)
        snap = snapshot(cli, rpc, caps, target, strict=True)
        before = snap["config"]
        identity_guard(snap, require_serial=bool(target.get("require_serial")))
        if not isinstance(revision, str) or not revision.isascii() or not hmac.compare_digest(snap["revision"], revision):
            raise ProtocolError("obsoleto", "A configuração mudou após a prévia. Atualize e gere outra prévia.")
        wanted = model.desired_transaction(before, operation)
        delta = model.diff(before, wanted)
        if candidate:
            full_running = call(cli, rpc, "get_config", source="running").data_ele
            full_candidate = call(cli, rpc, "get_config", source="candidate").data_ele
            if tree_value(full_running) != tree_value(full_candidate):
                raise ProtocolError("candidate_ocupada", "Há alterações pendentes na candidate. Preserve-as e coordene o commit.")
        if save:
            old_startup = configuration(cli, rpc, "startup", strict=True)
            # copy-config persiste todo o running. Preserve mudanças anteriores fora do pedido.
            old_drift = model.diff(old_startup, before)
            managed = {c["path"] for c in verify(before, wanted, before, operation)}
            foreign = [s for s in old_drift if s["path"] not in managed]
            if foreign:
                raise ProtocolError("startup_divergente", "O startup diverge do running fora do pedido. Confira a alteração pendente.")
        if delta:
            phase = "edicao"
            edit_sent = True
            options = {"error_option": "rollback-on-error"} if rollback else {}
            call(cli, rpc, "edit_config", target=edit_ds, config=model.payload(before,wanted), **options)
            if candidate:
                if validate:
                    call(cli, rpc, "validate", source="candidate")
                if configuration(cli, rpc, "candidate", strict=True) != wanted:
                    raise ProtocolError("divergencia", "A candidate após o edit não corresponde à prévia.")
                phase = "commit"
                call(cli, rpc, "commit")
        phase = "verificacao"
        # Outra RPC, após qualquer edição ou commit, confirma o estado ativo.
        after = snapshot(cli, rpc, caps, target, strict=True)
        if after["state"]["serial"] != snap["state"]["serial"]:
            phase = "identidade"
            raise ProtocolError("identidade", "A identidade mudou na releitura. Confira equipamento e cadastro por console.")
        observed = after["config"]
        checks = verify(before, wanted, observed, operation)
        if not all(c["ok"] for c in checks):
            raise ProtocolError("divergencia", "A releitura do running diverge do estado solicitado.")
        if not save:
            return dict(status="ok", message="Running validado.", before=before, expected=wanted,
                        observed=observed, checks=checks, state=after["state"], delta=delta,
                        rpc=rpc, recovery="", revision=after["revision"], startup=None)
        phase = "persistencia"
        if old_startup != wanted:
            call(cli, rpc, "copy_config", source="running", target="startup")
        saved = configuration(cli, rpc, "startup", strict=True)
        if saved != wanted:
            raise ProtocolError("save", "O startup relido diverge do running validado.")
        return dict(status="ok", message="Running validado e startup conferido.", before=before,
            expected=wanted, observed=observed, checks=checks, state=after["state"], delta=delta,
            rpc=rpc, recovery="", revision=after["revision"], startup=saved)
    except ProtocolError as exc:
        if edit_sent and phase in {"edicao", "verificacao"}:
            try:
                if candidate and phase == "edicao":
                    call(cli, rpc, "discard_changes")
                    if configuration(cli,rpc,"candidate") != before:
                        raise ProtocolError("rollback","Candidate ainda diverge.")
                    recovery = "A candidate originalmente limpa foi restaurada e conferida."
                else:
                    actual = configuration(cli, rpc, strict=True)
                    observed = actual
                    checks = verify(before, wanted, actual, operation)
                    allowed = {i["path"] for i in model.diff(before, wanted)}
                    if any(i["path"] not in allowed for i in model.diff(before, actual)):
                        raise ProtocolError("rollback", "Há mudanças fora do pedido.")
                    if actual != before:
                        call(cli, rpc, "edit_config", target=edit_ds, config=model.payload(actual, before),
                             **({"error_option":"rollback-on-error"} if rollback else {}))
                        if candidate:
                            if validate:
                                call(cli, rpc, "validate", source="candidate")
                            call(cli, rpc, "commit")
                    if configuration(cli, rpc) != before:
                        raise ProtocolError("rollback","Running ainda diverge.")
                    recovery = "Running inicial conferido após recuperação sob lock."
            except ProtocolError:
                recovery = "Recuperação incompleta. Releia running/candidate e startup por console antes de agir."
        elif phase == "commit":
            recovery = "Resultado do commit incerto. Confira running e candidate antes de repetir a operação."
        elif phase == "persistencia":
            recovery = "Running já conferido. Releia startup antes de repetir somente a persistência."
            exc.status = "save"
        exc.recovery = recovery
        exc.before, exc.expected, exc.observed, exc.checks = before, wanted, observed, checks
        exc.rpc = rpc
        raise
    finally:
        for name in reversed(locks):
            try:
                call(cli, rpc, "unlock", target=name)
            except ProtocolError:
                # close-session encerra os locks detidos por esta sessão.
                pass


def apply(target, operation, revision):
    with session(target) as (cli, caps):
        if target.get("profile") == "junos-ptx-lab":
            from . import junos
            return junos.apply(cli, caps, target, operation, revision)
        return transaction(cli, caps, target, operation, revision)
