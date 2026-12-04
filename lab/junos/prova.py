"""Prova de identidade e transação no PTX de laboratório registrado, via SSH fixado."""
import argparse
import json
from pathlib import Path

from lxml import etree
from ncclient import manager

PRIVATE = Path.home() / ".local/state/ml-netconf/junos"
BASELINE = "ML-JUNOS-PROVA"
TEMP = "ML-JUNOS-CANDIDATO"


def connect():
    return manager.connect(host="198.18.68.1", port=1830, username="operador",
                           key_filename=str(PRIVATE / "client"), hostkey_verify=True,
                           hostkey_b64=(PRIVATE / "hostkey").read_text().strip(),
                           allow_agent=False, look_for_keys=False, timeout=40)


def root(reply):
    return etree.fromstring(reply.xml.encode())


def text(node, name):
    return node.xpath(f'string(./*[local-name()="{name}"])').strip()


def hostname(session, datastore):
    reply = session.get_config(datastore, filter=("subtree", "<configuration><system><host-name/></system></configuration>"))
    return root(reply).xpath('string(//*[local-name()="configuration"]/*[local-name()="system"]/*[local-name()="host-name"])').strip()


def identity(session):
    sw = root(session.dispatch(etree.Element("get-software-information")))
    sw = sw.xpath('//*[local-name()="software-information"]')[0]
    physical = root(session.dispatch(etree.Element("get-chassis-inventory")))
    chassis = physical.xpath('//*[local-name()="chassis"]')[0]
    return {"model":text(sw, "product-model"), "version":text(sw, "junos-version"),
            "hostname":text(sw, "host-name"), "serial":text(chassis, "serial-number")}


def expect(actual, expected):
    if actual != expected:
        raise ValueError(f"Esperado {expected!r}, observado {actual!r}.")
    return actual


def transaction(session):
    details = identity(session)
    print(json.dumps(details, ensure_ascii=False))
    expect(details["model"], "ptx10001-36mr")
    expect(details["hostname"], BASELINE)
    caps = set(session.server_capabilities)
    for suffix in ("candidate:1.0", "confirmed-commit:1.0", "validate:1.0"):
        expect(any(c.endswith(":" + suffix) for c in caps), True)
    cfg = (f'<config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"><configuration xmlns="">'
           f'<system><host-name>{TEMP}</host-name></system></configuration></config>')
    with session.locked("candidate"):
        history = root(session.dispatch(etree.Element("get-commit-information")))
        if any("rollback in" in str(t).lower() or "commit confirmed" in str(t).lower()
               for t in history.xpath('//*[local-name()="commit-history"][1]/*[local-name()="comment"]/text()')):
            raise ValueError("O último commit indica confirmação pendente. Inspecione a console.")
        diff = session.dispatch(etree.Element("get-configuration", compare="rollback", rollback="0", format="text"))
        if any(t.strip() for t in root(diff).xpath('//*[local-name()="configuration-output"]/text()')):
            raise ValueError("Há edições pendentes no candidato.")
        expect(hostname(session, "running"), BASELINE)
        expect(hostname(session, "candidate"), BASELINE)
        modified = False
        try:
            modified = True
            session.edit_config(target="candidate", config=cfg, default_operation="merge")
            print("candidate", expect(hostname(session, "candidate"), TEMP))
            print("running antes do commit", expect(hostname(session, "running"), BASELINE))
            session.validate(source="candidate")
            session.commit(confirmed=True, timeout="180")
            print("running após commit confirmed 180 s", expect(hostname(session, "running"), TEMP))
            session.dispatch(etree.Element("load-configuration", rollback="1"))
            print("candidate após rollback 1", expect(hostname(session, "candidate"), BASELINE))
            session.validate(source="candidate")
            session.commit()
            print("running final", expect(hostname(session, "running"), BASELINE))
            print("candidate final", expect(hostname(session, "candidate"), BASELINE))
            modified = False
        finally:
            if modified:
                session.discard_changes()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("acao", choices=("identidade", "transacao"))
    action = parser.parse_args().acao
    with connect() as device:
        if action == "identidade":
            print(json.dumps(identity(device), ensure_ascii=False))
        else:
            transaction(device)
