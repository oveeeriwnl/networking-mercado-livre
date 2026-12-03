"""Agente de laboratório: NETCONF 1.0 sobre subsistema SSH e kernel Linux."""
import argparse
import base64
from datetime import datetime, timezone
import itertools
import json
import logging
import os
from pathlib import Path
import re
import socket
import threading
from xml.etree import ElementTree as ET

import paramiko

from dataplane import apply, baseline, observed_state, persist, read_config
from model import NC, NS, config_xml, edit, q, selected, state_xml

BASE = "urn:ietf:params:netconf:base:1.0"
CAP = "urn:ietf:params:netconf:capability:"
CAPS = (BASE, CAP + "writable-running:1.0", CAP + "startup:1.0",
        CAP + "rollback-on-error:1.0", NS + "?module=ml-linux-switch&revision=2026-12-03")
END = b"]]>]]>"
N = lambda name: q(name, NC)
ET.register_namespace("nc", NC)
ET.register_namespace("ml", NS)


AUDIT = logging.getLogger("atlas.netconf.audit")
RPC_NAMES = {N(name): name for name in ("get", "get-config", "lock", "unlock", "edit-config",
                                          "copy-config", "close-session")}


def audit(device, sid, event, **fields):
    record = dict(utc=datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                  serial=device.serial, session_id=sid, event=event)
    AUDIT.info("%s", json.dumps({**record, **fields}, sort_keys=True))


def audit_rpc(device, sid, op, result):
    # Nomes, filtros, atributos e conteúdo XML recebidos nunca vão para o log.
    fields = dict(rpc=RPC_NAMES.get(op.tag, "unknown"), result=result)
    for ds in ("source", "target"):
        container = op.find(N(ds))
        if container is not None and len(container) == 1 and container[0].tag in (N("running"), N("startup")):
            fields[ds] = container[0].tag.split("}")[-1]
    audit(device, sid, "rpc", **fields)


class RpcError(Exception):
    def __init__(self, tag, message, owner=None):
        super().__init__(message)
        self.tag = tag
        self.owner = owner


class TransportPolicy(paramiko.ServerInterface):
    def __init__(self, key, username="mlops"):
        self.key = key
        self.username = username
        self.ready = threading.Event()
        self.opened = False

    def get_allowed_auths(self, username):
        return "publickey"

    def check_auth_publickey(self, username, key):
        if username == self.username and key == self.key:
            return paramiko.AUTH_SUCCESSFUL
        return paramiko.AUTH_FAILED

    def check_channel_request(self, kind, chanid):
        if kind == "session" and not self.opened:
            self.opened = True
            return paramiko.OPEN_SUCCEEDED
        return paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

    def check_channel_subsystem_request(self, channel, name):
        if name != "netconf":
            return False
        self.ready.set()
        return True


def xml_frame(data):
    text = data.decode("utf-8", "strict")
    if "<!" in text or "\x00" in text:
        raise ValueError("declaração XML não suportada")
    return ET.fromstring(text)


def send(channel, element):
    channel.sendall(ET.tostring(element, encoding="utf-8") + END)


def store_arg(op, key):
    holder = op.find(N(key))
    if holder is None or len(holder) != 1 or holder[0].tag not in (N("running"), N("startup")):
        raise RpcError("invalid-value", f"datastore inválido em {key}")
    return holder[0].tag.split("}")[-1]


class Device:
    def __init__(self, node, directory):
        self.serial = {"s1": "ML-LNX-001", "s2": "ML-LNX-002"}[node]
        self.startup = directory / "startup.json"
        if not self.startup.exists():
            persist(self.startup, baseline(node))
        apply(self.saved())
        self.mutex = threading.Lock()
        self.locks = {}

    def saved(self):
        return json.loads(self.startup.read_text(encoding="utf-8"))

    def ensure_writable(self, ds, sid):
        holder = self.locks.get(ds)
        if holder is not None and holder != sid:
            raise RpcError("lock-denied", f"{ds} bloqueado por outra sessão", holder)

    def release(self, sid):
        with self.mutex:
            for ds in list(self.locks):
                if self.locks[ds] == sid:
                    del self.locks[ds]

    def change(self, prior, desired):
        if prior == desired:
            return
        try:
            apply(desired)
            if read_config() != desired:
                raise RuntimeError("kernel divergiu do estado solicitado")
        except (ValueError, OSError, RuntimeError) as exc:
            try:
                apply(prior)
                if read_config() != prior:
                    raise RuntimeError("releitura divergiu")
            except (ValueError, OSError, RuntimeError):
                raise RpcError("rollback-failed", "falha ao restaurar o estado anterior") from exc
            raise RpcError("operation-failed", "kernel recusou a alteração, rollback confirmado") from exc

    def rpc(self, op, sid):
        with self.mutex:
            if op.tag in (N("get"), N("get-config")):
                cfg = self.saved() if op.tag == N("get-config") and store_arg(op, "source") == "startup" else read_config()
                roots = [config_xml(cfg)]
                if op.tag == N("get"):
                    roots.append(state_xml(self.serial, observed_state()))
                data = ET.Element(N("data"))
                fil = op.find(N("filter"))
                if fil is None:
                    data.extend(roots)
                elif fil.get("type", "subtree") != "subtree":
                    raise RpcError("operation-not-supported", "somente filtro subtree")
                else:
                    for spec in fil:
                        for root in roots:
                            child = selected(root, spec)
                            if child is not None:
                                data.append(child)
                return data
            if op.tag in (N("lock"), N("unlock")):
                ds = store_arg(op, "target")
                if op.tag == N("lock"):
                    if ds in self.locks:
                        raise RpcError("lock-denied", "datastore já bloqueado", self.locks[ds])
                    self.locks[ds] = sid
                elif self.locks.get(ds) == sid:
                    del self.locks[ds]
                else:
                    raise RpcError("lock-denied", "esta sessão não possui a trava", self.locks.get(ds, 0))
            elif op.tag == N("edit-config"):
                ds = store_arg(op, "target")
                self.ensure_writable(ds, sid)
                if op.find(N("test-option")) is not None:
                    raise RpcError("operation-not-supported", "test-option indisponível")
                if op.findtext(N("error-option"), "stop-on-error") not in (
                        "stop-on-error", "rollback-on-error"):
                    raise RpcError("invalid-value", "error-option indisponível")
                old = read_config() if ds == "running" else self.saved()
                new = edit(old, op.find(N("config")), op.findtext(N("default-operation"), "merge"))
                if ds == "running":
                    self.change(old, new)
                else:
                    persist(self.startup, new)
            elif op.tag == N("copy-config"):
                target, source = store_arg(op, "target"), store_arg(op, "source")
                self.ensure_writable(target, sid)
                if source == target:
                    raise RpcError("invalid-value", "origem e destino iguais")
                if target == "startup":
                    persist(self.startup, read_config())
                else:
                    self.change(read_config(), self.saved())
            elif op.tag != N("close-session"):
                raise RpcError("operation-not-supported", "RPC indisponível no agente de laboratório")
            return ET.Element(N("ok"))


def serve_session(sock, host, client, sid, device, username="mlops"):
    transport = paramiko.Transport(sock)
    try:
        transport.add_server_key(host)
        policy = TransportPolicy(client, username)
        transport.start_server(server=policy)
        channel = transport.accept(15)
        if channel is None or not policy.ready.wait(10):
            return
        if not transport.is_authenticated() or transport.get_username() != username:
            return
        # A igualdade da conta foi conferida acima. O identificador privado fica fora do log.
        audit(device, sid, "ssh-authenticated", username="AUTOMACAO_LAB", method="publickey", subsystem="netconf")
        channel.settimeout(90)
        hello = ET.Element(N("hello"))
        caps = ET.SubElement(hello, N("capabilities"))
        for cap in CAPS:
            ET.SubElement(caps, N("capability")).text = cap
        ET.SubElement(hello, N("session-id")).text = str(sid)
        send(channel, hello)
        buf = b""
        greeted = False
        while True:
            piece = channel.recv(16384)
            if not piece:
                break
            buf += piece
            if len(buf) > 524288:
                break
            while END in buf:
                frame, buf = buf.split(END, 1)
                root = xml_frame(frame)
                if not greeted:
                    capabilities = root.findall(N("capabilities") + "/" + N("capability"))
                    if root.tag != N("hello") or not any(c.text == BASE for c in capabilities):
                        return
                    greeted = True
                    continue
                if root.tag != N("rpc") or len(root) != 1 or not root.get("message-id"):
                    return
                reply = ET.Element(N("rpc-reply"), {"message-id": root.get("message-id")})
                result = "ok"
                try:
                    reply.append(device.rpc(root[0], sid))
                except (ValueError, RuntimeError, OSError, KeyError, RpcError) as exc:
                    error = ET.SubElement(reply, N("rpc-error"))
                    tag = exc.tag if isinstance(exc, RpcError) else "invalid-value"
                    result = tag
                    for k, v in (("error-type", "application"), ("error-tag", tag),
                                 ("error-severity", "error"), ("error-message", str(exc)[:300])):
                        ET.SubElement(error, N(k)).text = v
                    if isinstance(exc, RpcError) and exc.owner is not None:
                        info = ET.SubElement(error, N("error-info"))
                        ET.SubElement(info, N("session-id")).text = str(exc.owner)
                audit_rpc(device, sid, root[0], result)
                send(channel, reply)
                if root[0].tag == N("close-session"):
                    return
    except (socket.error, EOFError, paramiko.SSHException, ET.ParseError, ValueError):
        pass
    finally:
        device.release(sid)
        transport.close()
        sock.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("node", choices=("s1", "s2"))
    parser.add_argument("state", type=Path)
    parser.add_argument("--usuario", default="mlops", help="Conta dedicada ao subsistema NETCONF do laboratório")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,30}", args.usuario):
        parser.error("Use um nome de conta de laboratório válido.")
    AUDIT.setLevel(logging.INFO)
    AUDIT.addHandler(logging.StreamHandler())
    AUDIT.propagate = False
    # Garante que um uso direto não renomeie o WSL nem edite a rede externa.
    if os.stat("/proc/self/ns/net").st_ino != os.stat("/run/netns/mlnc-" + args.node).st_ino:
        raise SystemExit("namespace de rede inesperado")
    if os.stat("/proc/self/ns/uts").st_ino == os.stat("/proc/1/ns/uts").st_ino:
        raise SystemExit("namespace UTS não isolado")
    os.umask(0o077)
    directory = args.state / args.node
    device = Device(args.node, directory)
    host = paramiko.ECDSAKey.from_private_key_file(str(directory / "host-ecdsa.pem"))
    text = (args.state / "client.pub").read_text().split()
    client = paramiko.RSAKey(data=base64.b64decode(text[1]))
    ip = {"s1": "198.18.68.2", "s2": "198.18.68.3"}[args.node]
    slots = threading.BoundedSemaphore(10)
    with socket.create_server((ip, 830), family=socket.AF_INET) as server:
        for sid in itertools.count(1):
            sock, _addr = server.accept()
            if not slots.acquire(False):
                sock.close()
                continue
            def session(conn=sock, n=sid):
                try:
                    serve_session(conn, host, client, n, device, args.usuario)
                finally:
                    slots.release()
            threading.Thread(target=session, daemon=True).start()


if __name__ == "__main__":
    main()
