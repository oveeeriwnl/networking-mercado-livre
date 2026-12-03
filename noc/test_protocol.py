"""Contratos do modelo e cenários de RPC injetados, sem abrir sockets."""
from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from lxml import etree as E
from noc import model, protocol

T = {"id":1, "name":"s1", "ip":"198.18.68.2", "port":830, "serial":"ML-LNX-001",
     "hostkey":"apenas-fixture"}
S = """<data xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
<switch xmlns="urn:ml:linux-switch"><hostname>SW-BASE</hostname>
<vlans><vlan><id>1</id><name>DEFAULT</name></vlan><vlan><id>20</id><name>VLAN_VOZ</name></vlan></vlans>
<interfaces>
<interface><name>swp1</name><description>host</description><enabled>true</enabled><mode>access</mode><access-vlan>1</access-vlan></interface>
<interface><name>swp2</name><description>uplink</description><enabled>true</enabled><mode>trunk</mode><trunk-vlan>1</trunk-vlan></interface>
</interfaces></switch></data>"""
OP = {"kind":"hostname", "hostname":"SW-NOVO"}
B = protocol.BASE
CAPS = [model.NS, B+"writable-running:1.0", B+"rollback-on-error:1.0", B+"startup:1.0"]


class Device:
    """Apenas o RPC de edição de hostname é necessário para testar as transações."""
    def __init__(self, caps=CAPS):
        self.server_capabilities = caps
        self.stores = {k:E.fromstring(S) for k in ("running","candidate","startup")}
        self.locks = set()
        self.edits = 0
        self.copies = 0
        self.commits = 0
        self.trace = []
        self.serial = T["serial"]
        self.fail_copy = False
        self.distort_once = False
        self.fail_validate = False

    def invoke(self, op, target=""):
        self.trace.append((op,target))
        return SimpleNamespace(ok=True)

    def close_session(self):
        self.invoke("close")

    def lock(self, target):
        assert target not in self.locks
        self.locks.add(target)
        return self.invoke("lock",target)

    def unlock(self, target):
        self.locks.remove(target)
        return self.invoke("unlock",target)

    def get_config(self, source):
        self.invoke("get-config",source)
        return SimpleNamespace(ok=True, data_ele=deepcopy(self.stores[source]))

    def get(self):
        self.invoke("get")
        root = E.fromstring(S)
        live = E.SubElement(root, model.N+"state")
        if self.serial:
            E.SubElement(live,model.N+"serial").text = self.serial
        ports = E.SubElement(live,model.N+"interfaces")
        for port in ("swp1","swp2"):
            item = E.SubElement(ports,model.N+"interface")
            for k,v in {"name":port, "oper-status":"up", "rx-packets":"1","tx-packets":"2"}.items():
                E.SubElement(item,model.N+k).text=v
        return SimpleNamespace(ok=True, data_ele=root)

    def edit_config(self, target, config, **options):
        assert target in self.locks
        self.edits += 1
        val = config.find(".//"+model.N+"hostname").text
        self.stores[target].find(".//"+model.N+"hostname").text = "ERRADO" if self.distort_once else val
        self.distort_once = False
        return self.invoke("edit-config",target)

    def copy_config(self, source, target):
        assert target in self.locks
        self.copies += 1
        if self.fail_copy:
            raise TimeoutError
        self.stores[target] = deepcopy(self.stores[source])
        return self.invoke("copy-config",target)

    def validate(self, source):
        if self.fail_validate:
            raise ValueError
        return self.invoke("validate",source)

    def commit(self):
        self.commits += 1
        self.stores["running"] = deepcopy(self.stores["candidate"])
        return self.invoke("commit")

    def discard_changes(self):
        self.stores["candidate"] = deepcopy(self.stores["running"])
        return self.invoke("discard")


class ModelTest(TestCase):
    def setUp(self):
        self.cfg = model.config(E.fromstring(S))

    def test_vlan_exacta_e_xml_escapado(self):
        desired = model.desired(self.cfg, {"kind":"vlan","id":50,"name":"VLAN_SEGURANÇA"})
        self.assertEqual(model.diff(self.cfg, desired), [
                         dict(path="/vlans/50",before=None,expected="VLAN_SEGURANÇA")])
        tree = model.payload(self.cfg, desired)
        self.assertEqual(tree.find(".//"+model.N+"name").text, "VLAN_SEGURANÇA")
        desc = model.desired(self.cfg, {"kind":"description","interface":"swp1","description":"<sw>& café"})
        encoded = E.tostring(model.payload(self.cfg,desc), encoding="unicode")
        self.assertIn("&lt;sw&gt;&amp; café", encoded)
        self.assertNotIn("<sw>", encoded)

    def test_modo_trunk_remove_access_e_vice_versa(self):
        for port, op in [("swp1", {"kind":"trunk","vlans":[20,1]}), ("swp2",{"kind":"access","vlan":20})]:
            desired = model.desired(self.cfg, op | {"interface":port})
            tree = model.payload(self.cfg, desired)
            item = tree.find(".//"+model.N+"interface")
            self.assertEqual(item.get("{"+model.NC+"}operation"), "replace")
            self.assertEqual(item.findtext(model.N+"name"),port)
            self.assertEqual(bool(item.findall(model.N+"access-vlan")),op["kind"]=="access")
            self.assertEqual(bool(item.findall(model.N+"trunk-vlan")),op["kind"]=="trunk")
            self.assertEqual(len(tree.findall(".//"+model.N+"interface")),1)

    def test_rejeita_alvos_gestao_e_valores_invalidos(self):
        bad = [{"kind":"admin","interface":"mgmt0","enabled":False},
               {"kind":"admin","interface":"swp1","enabled":"false"},
               {"kind":"hostname","hostname":"A\n"},
               {"kind":"hostname","hostname":"OK","ip":"127.0.0.1"},
               {"kind":"access","interface":"swp2","vlan":14},
               {"kind":"trunk","interface":"swp2","vlans":[20,20]},
               {"kind":"vlan","id":True,"name":"x"}, {"kind":"vlan","id":50,"name":"vlan_voz"}]
        for op in bad:
            with self.subTest(op=op), self.assertRaises(model.ProtocolError):
                model.desired(self.cfg, op)

    def test_interface_com_extensao_nao_pode_ser_substituida(self):
        data = E.fromstring(S)
        E.SubElement(data.find(".//"+model.N+"interface"), "{urn:ext}private")
        with self.assertRaises(model.ProtocolError):
            model.require_writable_model(data)


class ProtocolTest(TestCase):
    def setUp(self):
        self.d = Device()
        self.enterContext(patch.object(protocol, "connect", return_value=self.d))

    def plan(self):
        return protocol.preview(T,OP)

    def run_apply(self, plan):
        return protocol.apply(T,OP,plan["revision"])

    def test_rpcs_independentes_e_idempotencia(self):
        plan = self.plan()
        self.assertEqual(self.d.edits,0)
        self.assertEqual(self.d.trace[:2],[("get-config","running"),("get","")])
        result = self.run_apply(plan)
        self.assertTrue(result["checks"][0]["ok"])
        self.assertEqual((self.d.edits,self.d.copies,self.d.commits),(1,1,0))
        result = self.run_apply(self.plan())
        self.assertEqual((result["delta"],self.d.edits,self.d.copies),([],1,1))
        self.assertEqual(self.d.locks,set())

    def test_revisao_expirada_nao_escreve(self):
        plan = self.plan()
        self.d.stores["running"].find(".//"+model.N+"hostname").text = "TERCEIRO"
        with self.assertRaises(model.ProtocolError) as error:
            self.run_apply(plan)
        self.assertEqual(error.exception.status,"obsoleto")
        self.assertEqual((self.d.edits,self.d.locks),(0,set()))

    def test_sn_divergente_informa_leitura_bloqueia_previa(self):
        self.d.serial = "OUTRO"
        snap = protocol.read(T)
        self.assertFalse(snap["state"]["identity_match"])
        with self.assertRaisesRegex(model.ProtocolError,"Serial"):
            self.plan()
        self.d.serial = None
        self.assertIsNone(protocol.read(T)["state"]["identity_match"])

    def test_concorrencia_candidate_ignora_nada(self):
        self.d.server_capabilities = CAPS + [B+"candidate:1.0"]
        E.SubElement(self.d.stores["candidate"], "{urn:outro-modelo}alteracao")
        with self.assertRaises(model.ProtocolError) as error:
            self.run_apply(self.plan())
        self.assertEqual(error.exception.status,"candidate_ocupada")
        self.assertEqual((self.d.edits,self.d.commits),(0,0))
        self.assertNotIn(("discard",""),self.d.trace)

    def test_validate_commit_quando_anunciados(self):
        self.d.server_capabilities = CAPS + [B+"candidate:1.0", B+"validate:1.1"]
        self.run_apply(self.plan())
        self.assertIn(("validate","candidate"), self.d.trace)
        self.assertEqual((self.d.commits,self.d.copies),(1,1))

    def test_recusa_validate_descarta_candidate_propria(self):
        self.d.server_capabilities = CAPS + [B+"candidate:1.0",B+"validate:1.1"]
        self.d.fail_validate = True
        with self.assertRaises(model.ProtocolError) as error:
            self.run_apply(self.plan())
        self.assertIn("restaurada",error.exception.recovery)
        self.assertEqual((self.d.commits,self.d.copies),(0,0))

    def test_restaura_running_apos_divergencia(self):
        self.d.distort_once = True
        with self.assertRaises(model.ProtocolError) as error:
            self.run_apply(self.plan())
        self.assertEqual(error.exception.status,"divergencia")
        self.assertIn("inicial conferido",error.exception.recovery)
        self.assertEqual(model.config(self.d.stores["running"])["hostname"],"SW-BASE")
        self.assertEqual(self.d.copies,0)

    def test_retomada_do_save_sem_repetir_edit(self):
        self.d.fail_copy = True
        with self.assertRaises(model.ProtocolError) as error:
            self.run_apply(self.plan())
        self.assertEqual(error.exception.status,"save")
        self.d.fail_copy = False
        self.run_apply(self.plan())
        self.assertEqual(self.d.edits,1)
        self.assertEqual(self.d.copies,2)

    def test_bloqueia_modulo_desconhecido_no_running_ou_startup_antes_do_edit(self):
        for ds in ("running","startup"):
            with self.subTest(ds=ds):
                plan = self.plan()
                extension = E.SubElement(self.d.stores[ds],"{urn:privado}servico")
                with self.assertRaises(model.ProtocolError) as error:
                    self.run_apply(plan)
                self.assertEqual(error.exception.status, "modelo")
                self.assertEqual((self.d.edits,self.d.copies),(0,0))
                self.assertEqual(self.d.locks,set())
                self.d.stores[ds].remove(extension)

    def test_mudanca_alheia_pendente_em_startup_bloqueia_save(self):
        self.d.stores["startup"].find(".//"+model.N+"description").text = "outra"
        with self.assertRaises(model.ProtocolError) as error:
            self.run_apply(self.plan())
        self.assertEqual(error.exception.status,"startup_divergente")
        self.assertEqual(self.d.edits,0)
