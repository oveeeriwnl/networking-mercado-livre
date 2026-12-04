"""Regressões do perfil nativo Junos. Não dependem de emulação ou credenciais."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from lxml import etree as E
from noc import junos, model, protocol

TARGET = dict(id=3,name="PTX de teste",ip="198.18.68.1",port=1830,serial="SN-VIRTUAL",
              hostkey="pin somente da fixture",profile=junos.PROFILE)
CAPS = ["http://xml.juniper.net/netconf/junos/1.0", protocol.BASE+"candidate:1.0",
        protocol.BASE+"validate:1.0",protocol.BASE+"confirmed-commit:1.0"]
OP = dict(kind="hostname", hostname="PTX-NOVO")
ROOTMETA = "{http://xml.juniper.net/junos/" + junos.RELEASE + "/junos}"


class JunosFixture:
    def __init__(self):
        self.running = E.fromstring(
            f'<configuration xmlns="{junos.XNM}"><system><host-name>PTX-BASE</host-name>'
            '<services><netconf><ssh/></netconf></services></system>'
            '<interfaces><interface><name>et-0/0/0</name><description>Teste</description>'
            '</interface></interfaces></configuration>')
        self.candidate = deepcopy(self.running)
        self.commit_types = []
        self.edits = 0
        self.discarded = False
        self.locked = False
        self.pending = False
        self.companion_edit = False
        self.serial = TARGET["serial"]

    def ok(self):
        return SimpleNamespace(ok=True)

    def lock(self,target):
        assert target=="candidate" and not self.locked
        self.locked=True
        return self.ok()

    def unlock(self,target):
        assert self.locked
        self.locked=False
        return self.ok()

    def get_config(self,source):
        data = E.Element("{"+model.NC+"}data")
        cfg = deepcopy(getattr(self,source))
        cfg.set(ROOTMETA+("changed-seconds" if source=="candidate" else "commit-seconds"),"1")
        data.append(cfg)
        return SimpleNamespace(ok=True,data_ele=data)

    def dispatch(self,request):
        h = junos.host_leaf(self.running).text
        answers = {
          "get-software-information":f"<software-information><product-model>{junos.HW}</product-model><host-name>{h}</host-name><junos-version>{junos.RELEASE}</junos-version></software-information>",
          "get-chassis-inventory":f"<chassis-inventory><chassis><serial-number>{self.serial}</serial-number></chassis></chassis-inventory>",
          "get-interface-information":"<interface-information><physical-interface><name>et-0/0/0</name><admin-status>up</admin-status><oper-status>down</oper-status><logical-interface><address-family><interface-address><ifa-local>192.0.2.8/24</ifa-local></interface-address></address-family></logical-interface></physical-interface></interface-information>",
          "get-commit-revision-information":"<commit-revision-information><revision>r1</revision>"+("<comment>commit confirmed, rollback in 3mins</comment>" if self.pending else "")+"</commit-revision-information>",
        }
        return SimpleNamespace(ok=True,xml="<rpc-reply>"+answers[request.tag]+"</rpc-reply>")

    def edit_config(self,target,config):
        assert self.locked and target=="candidate"
        self.edits+=1
        junos.host_leaf(self.candidate).text = config.find("configuration/system/host-name").text
        if self.companion_edit:
            E.SubElement(self.candidate, "{"+junos.XNM+"}routing-options")
        return self.ok()

    def validate(self,source):
        assert source=="candidate" and self.locked
        return self.ok()

    def commit(self,**params):
        assert self.locked
        self.commit_types.append("provisorio" if params.get("confirmed") else "confirmacao")
        self.running=deepcopy(self.candidate)
        return self.ok()

    def discard_changes(self):
        self.candidate=deepcopy(self.running)
        self.discarded=True
        return self.ok()


class JunosTest(unittest.TestCase):
    def setUp(self):
        self.dev=JunosFixture()

    def plan(self):
        return junos.preview(self.dev,CAPS,TARGET,OP)

    def apply(self,plan):
        return junos.apply(self.dev,CAPS,TARGET,OP,plan["revision"])

    def test_estado_sanitizado_ip_e_descricao_sem_mode_l2_inventado(self):
        snap=junos.snapshot(self.dev,[],CAPS,TARGET)
        port=snap["state"]["interfaces"]["et-0/0/0"]
        self.assertEqual((port["addresses"],port["description"]),(["192.0.2.8/24"],"Teste"))
        self.assertNotIn("mode",snap["config"]["interfaces"]["et-0/0/0"])
        self.assertNotIn("hostkey",snap)
        self.assertNotIn("services",str(snap))
        self.assertEqual(snap["allowed_operations"],["hostname"])

    def test_commit_confirmado_e_segunda_execucao_sem_commit(self):
        res=self.apply(self.plan())
        self.assertTrue(all(c["ok"] for c in res["checks"]))
        self.assertEqual(self.dev.commit_types,["provisorio","confirmacao"])
        self.assertEqual(self.apply(self.plan())["delta"],[])
        self.assertEqual(self.dev.edits,1)
        self.assertFalse(self.dev.locked)

    def test_candidate_alheia_detectada_fora_do_hostname(self):
        plan=self.plan()
        self.dev.candidate.append(E.Comment("mudança do operador"))
        with self.assertRaises(model.ProtocolError) as e:
            self.apply(plan)
        self.assertEqual(e.exception.status,"candidate_ocupada")
        self.assertFalse(self.dev.discarded)
        self.assertEqual(self.dev.edits,0)

    def test_descarte_apos_diff_alem_do_hostname_enviado(self):
        self.dev.companion_edit=True
        with self.assertRaises(model.ProtocolError) as e:
            self.apply(self.plan())
        self.assertEqual(e.exception.status,"divergencia")
        self.assertTrue(self.dev.discarded)
        self.assertFalse(self.dev.commit_types)
        self.assertEqual(junos.host_leaf(self.dev.running).text,"PTX-BASE")

    def test_protege_commit_confirmed_existente(self):
        self.dev.pending=True
        with self.assertRaises(model.ProtocolError) as e:
            self.apply(self.plan())
        self.assertEqual(e.exception.status,"commit_pendente")
        self.assertEqual(self.dev.edits,0)
        self.assertFalse(self.dev.discarded)

    def test_serial_incorreto_e_operacao_de_vlan(self):
        with self.assertRaisesRegex(model.ProtocolError,"somente o hostname"):
            junos.preview(self.dev,CAPS,TARGET,dict(kind="vlan",id=10,name="VLAN_DADOS"))
        self.dev.serial="OUTRA-VM"
        self.assertFalse(junos.snapshot(self.dev,[],CAPS,TARGET)["state"]["identity_match"])
        with self.assertRaisesRegex(model.ProtocolError,"serial"):
            self.plan()
