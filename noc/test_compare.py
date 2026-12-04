"""Comparação de configurações extraídas de NETCONF, com fronteira de leitura explícita."""
import copy
import unittest
from unittest.mock import patch

from noc import compare, model


def linux():
    return {"hostname": "SWITCH-AUTOMATIZADO", "vlans": {"1":"DEFAULT", "10":"VLAN_DADOS",
                 "20":"VLAN_VOZ", "50":"VLAN_SEGURANÇA"},
            "interfaces": {"swp1": {"description":"host", "enabled":True, "mode":"access",
                                     "access_vlan":20, "trunk_vlans":[]},
                           "swp2": {"description":"trunk", "enabled":True, "mode":"trunk",
                                    "access_vlan":None, "trunk_vlans":[10,20,50]}}}


class Comparison(unittest.TestCase):
    def setUp(self):
        self.target = {"name":"s1", "profile":compare.LINUX, "serial":"LAB-001"}
        self.live = {"profile":compare.LINUX, "source":"running", "serial":"LAB-001",
                     "config":linux(), "rpc":["get-config running: ok"]}
        self.saved = {"id":"3"*32, "profile":compare.LINUX, "source":"running", "serial":"LAB-001",
                      "created_at":"2026-12-03T10:00:00Z", "config":linux(),
                      "rpc":["get: ok"]}
        self.reader = self.start_patch("read_live", self.live)
        self.loader = self.start_patch("load_baseline", self.saved)
        # Uma chamada acidental a um transporte alternativo tampouco pode ficar oculta nos testes.
        for path in ("noc.protocol.connect", "noc.protocol.preview", "noc.protocol.apply",
                     "noc.junos.apply", "noc.backups.capture"):
            guard = self.enterContext(patch(path, side_effect=AssertionError("efeito externo inesperado")))
            self.addCleanup(guard.assert_not_called)

    def start_patch(self, name, result):
        return self.enterContext(patch.object(compare.backups, name, return_value=result))

    def backup(self):
        return compare.compare(self.target, {"baseline":"backup", "backup_id":"3"*32})

    @staticmethod
    def indexed(result):
        return {r["item"]: r for r in result["rows"]}

    def test_pdf_uses_literal_cedilla_and_reports_extras(self):
        cfg = self.live["config"]
        cfg["vlans"].pop("10")
        cfg["vlans"]["50"] = "VLAN_SEGURANCA"
        r = compare.compare(self.target, {"baseline":"pdf"})
        rows = self.indexed(r)
        self.assertEqual(rows["/vlans/50/name"]["expected"], "VLAN_SEGURANÇA")
        self.assertEqual(rows["/vlans/50/name"]["status"], "divergente")
        self.assertEqual(rows["/vlans/10/name"]["status"], "faltando")
        self.assertEqual(rows["/vlans/1/name"]["status"], "extra")
        self.assertEqual(rows["/interfaces/swp2"]["status"], "extra")
        self.assertEqual(rows["/hostname"]["status"], "conforme")
        self.reader.assert_called_once_with(self.target, "running")
        self.loader.assert_not_called()

    def test_same_source_backup_set_order_and_disappearing_port(self):
        self.saved["source"] = self.live["source"] = "startup"
        self.live["rpc"] = ["get-config startup: ok"]
        self.live["config"]["interfaces"]["swp2"]["trunk_vlans"] = [50,20,10]
        self.live["config"]["interfaces"].pop("swp1")
        result = self.backup()
        rows = self.indexed(result)
        self.assertEqual(rows["/interfaces/swp2/trunk_vlans"]["status"], "conforme")
        self.assertEqual(rows["/interfaces/swp1"]["status"], "faltando")
        self.assertNotIn("/interfaces/swp1/description", rows)
        self.assertEqual(result["baseline"]["source"], "startup")
        self.assertEqual(result["rpc"], ["get: ok", "get-config startup: ok"])
        self.reader.assert_called_once_with(self.target, "startup")

    def test_proposal_is_projection_and_scoped(self):
        before = copy.deepcopy(self.live["config"])
        r = compare.compare(self.target, {"baseline":"proposal", "operation":{
            "kind":"description", "interface":"swp1", "description":"Alteração de teste"}})
        self.assertEqual(r["counts"]["divergente"], 1)
        self.assertEqual(len(r["rows"]), 1)
        self.assertEqual(r["rows"][0]["observed"], "host")
        self.assertEqual(self.live["config"], before)
        self.loader.assert_not_called()

    def test_access_to_trunk(self):
        r = compare.compare(self.target, {"baseline":"proposal", "operation":{
            "kind":"trunk","interface":"swp1","vlans":[50,10]}})
        rows = self.indexed(r)
        self.assertEqual(rows["/interfaces/swp1/mode"]["status"], "divergente")
        self.assertEqual(rows["/interfaces/swp1/access_vlan"]["status"], "extra")
        self.assertEqual(rows["/interfaces/swp1/trunk_vlans"]["status"], "faltando")
        self.assertEqual(rows["/interfaces/swp1/trunk_vlans"]["expected"], [10,50])

    def test_ptx_fields_must_be_explicit_and_extra_port_is_grouped(self):
        self.target["profile"] = self.live["profile"] = self.saved["profile"] = compare.PTX
        self.saved["config"] = {"hostname":"PTX", "vlans":{}, "interfaces":{
            "et-0/0/0":{"description":"prev", "enabled":False}, "lo0":{}}}
        self.live["config"] = {"hostname":"PTX", "vlans":{}, "interfaces":{
            "et-0/0/0":{}, "lo0":{}, "et-0/0/1":{"description":"nova"}}}
        self.live["state"] = {"interfaces":{"et-0/0/0":{"oper_status":"down","enabled":False}}}
        rows = self.indexed(self.backup())
        self.assertEqual(rows["/interfaces/et-0/0/0/enabled"]["status"], "faltando")
        self.assertEqual(rows["/interfaces/et-0/0/1"]["status"], "extra")
        self.assertNotIn("/interfaces/et-0/0/1/description", rows)
        self.assertEqual(rows["/vlans"]["status"], "nao_suportado")
        pdf = self.indexed(compare.compare(self.target, {"baseline":"pdf"}))
        self.assertEqual(pdf["/vlans/20/name"]["status"], "nao_suportado")

    def test_no_comparison_for_changed_identity_or_wrong_profile(self):
        self.live["serial"] = "OTHER"
        with self.assertRaises(model.ProtocolError):
            self.backup()
        self.saved["profile"] = compare.PTX
        self.reader.reset_mock()
        with self.assertRaises(model.ProtocolError):
            self.backup()
        self.reader.assert_not_called()

    def test_linux_explicit_leaf_projection_does_not_invent_description(self):
        from lxml import etree
        data = etree.fromstring(f"""<data xmlns="{model.NC}"><switch xmlns="{model.NS}">
        <hostname>SW</hostname><vlans/><interfaces><interface><name>swp2</name><mode>access</mode>
        <enabled>true</enabled><access-vlan>20</access-vlan></interface></interfaces></switch></data>""")
        self.live["config"] = compare.backups.projection(data, compare.LINUX)
        rows = self.indexed(self.backup())
        self.assertEqual(rows["/interfaces/swp2/description"]["status"], "faltando")
        self.assertEqual(rows["/interfaces/swp1"]["status"], "faltando")

    def test_unknown_serial_allows_pdf_and_proposal_only(self):
        self.live["serial"] = self.saved["serial"] = None
        for req in ({"baseline":"pdf"}, {"baseline":"proposal","operation":{"kind":"hostname","hostname":"VALIDO"}}):
            self.assertEqual(compare.compare(self.target, req)["coverage"]["identity_scope"], "endpoint_ssh")
        with self.assertRaisesRegex(model.ProtocolError, "serial observado"):
            self.backup()

    def test_invalid_proposal_rejected_before_any_rpc(self):
        for op in ({"kind":"hostname","hostname":";show run"},
                   {"kind":"trunk","interface":"swp1","vlans":[20,20]},
                   {"kind":"access","interface":"swp1","vlan":True},
                   {"kind":"admin","interface":"swp1","enabled":"true"},
                   {"kind":"description","interface":"outro","description":"ok"}):
            with self.subTest(op=op), self.assertRaises(model.ProtocolError):
                compare.compare(self.target, {"baseline":"proposal","operation":op})
        self.reader.assert_not_called()
        self.loader.assert_not_called()

    def test_invalid_payload_does_not_read(self):
        with self.assertRaises(model.ProtocolError):
            compare.compare(self.target, {"baseline":"pdf","target":"outro"})
        self.reader.assert_not_called()
        self.loader.assert_not_called()


if __name__ == "__main__":
    unittest.main()
