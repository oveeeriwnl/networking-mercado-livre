"""Save avulso em CLI sintética. Os testes não abrem sockets nem equipamentos."""
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from paramiko import ECDSAKey, HostKeys

from campus import demo_device, ios


class SaveRunningTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        target = json.loads(demo_device.SCENARIO.read_text(encoding="utf8"))["nodes"][1]
        known = root / "known_hosts"
        keys = HostKeys()
        key = ECDSAKey.generate()
        keys.add(target["ip"], key.get_name(), key)
        keys.save(str(known))
        known.chmod(0o600)
        self.target = dict(target, known_hosts=str(known), mgmt_vlan=1,
                           expected_serial="DEMO-" + target["id"].upper(), fixture=True)
        self.enterContext(patch.dict(os.environ, {"CAMPUS_DEMO_STATE": str(root / "data")}))
        self.enterContext(patch.object(ios, "_connect", side_effect=demo_device.connect))
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError("Conexão em teste de fixture")))

    def test_grava_revisao_identificada_confere_startup_e_restringe_a_resposta(self):
        target = self.target
        desired = {"hostname": "TESTE-SAVE", "vlans": [{"id": 20, "name": "VOZ_TESTE"}]}
        ios.apply(target, desired, ios.prepare(target, desired)["revision"])
        self.assertNotEqual(ios.read_source(target, "startup")["hostname"], "TESTE-SAVE")
        revision = ios.read(target)["revision"]
        original = demo_device.Device.save_config
        with patch.object(demo_device.Device, "save_config", autospec=True, side_effect=original) as write:
            result = ios.save_running(target, revision)
        self.assertEqual(write.call_count, 1)
        self.assertEqual(write.call_args.kwargs, {"cmd": "write memory"})
        self.assertEqual((result["status"], result["evidence_type"]), ("ok", "fixture"))
        self.assertTrue(result["acknowledged"] and result["saved"])
        self.assertEqual(result["verification"]["startup_hostname"], "TESTE-SAVE")
        self.assertIn(20, result["verification"]["startup_vlan_ids"])
        self.assertIn(1, result["verification"]["factory_vlan_ids"])
        self.assertEqual(ios.read_source(target, "startup")["vlans"]["20"], "VOZ_TESTE")
        for internal in ("running", "content", "known_hosts", "password", "hostkey_sha256"):
            self.assertNotIn(internal, result)
        self.assertNotIn("interface Ethernet", json.dumps(result))

    def test_revisao_obsoleta_identidade_divergente_e_revisao_invalida_nao_gravam(self):
        target = self.target
        revision = ios.read(target)["revision"]
        desired = {"hostname": "OUTRO-NOME"}
        ios.apply(target, desired, ios.prepare(target, desired)["revision"])
        with patch.object(demo_device.Device, "save_config", side_effect=AssertionError("Gravação inesperada")):
            for dev, rev, status in [(target, revision, "obsoleto"), (target, None, "entrada"),
                                     (dict(target, expected_serial="OUTRA-CAIXA"), revision, "identidade")]:
                with self.subTest(status=status), self.assertRaises(ios.IOSFault) as err:
                    ios.save_running(dev, rev)
                self.assertEqual(err.exception.status, status)

    def test_ack_inconclusivo_ou_startup_divergente(self):
        desired = {"hostname": "ALT-NAO-SALVA"}
        ios.apply(self.target, desired, ios.prepare(self.target, desired)["revision"])
        revision = ios.read(self.target)["revision"]
        for reply, acknowledged in (("not copied", False), ("[OK]", True)):
            with self.subTest(reply=reply), patch.object(demo_device.Device, "save_config", return_value=reply):
                with self.assertRaises(ios.IOSFault) as err:
                    ios.save_running(self.target, revision)
                self.assertEqual(err.exception.status, "save")
                self.assertEqual(bool(err.exception.details), acknowledged)

    def test_vlan_externa_arquivo_nao_comprova_conteudo(self):
        original_config = demo_device.Device.configuration
        original_reply = demo_device.Device.reply

        def separate_db(device, source):
            return re.sub(r"(?m)^vlan 20\n name [^\n]+\n!\n", "", original_config(device, source))

        def db_file(device, command):
            if command == "dir flash:/vlan.dat":
                return "  45  -rw-  736  Dec 4 2026 00:00:00  vlan.dat"
            return original_reply(device, command)

        with patch.object(demo_device.Device, "configuration", separate_db), patch.object(demo_device.Device, "reply", db_file):
            result = ios.save_running(self.target, ios.read(self.target)["revision"])
        self.assertTrue(result["acknowledged"])
        self.assertFalse(result["saved"])
        self.assertEqual(result["status"], "persistencia_limitada")
        self.assertEqual(result["verification"]["external_vlan_ids"], [20])
        self.assertEqual(result["verification"]["vlan_db_file"], "flash:/vlan.dat")


    def test_ack_separado_das_falhas_de_releitura_e_de_nome_vlan(self):
        original = demo_device.Device.reply
        revision = ios.read(self.target)["revision"]
        for failure in ("truncado", "vlan_divergente"):
            def inconsistent(device, command):
                reply = original(device, command)
                if command != "show startup-config":
                    return reply
                if failure == "truncado":
                    return reply.removesuffix("end")
                return reply.replace("name VOZ_ANTIGA", "name NOME_DIVERGENTE")

            with self.subTest(failure=failure), patch.object(demo_device.Device, "reply", inconsistent):
                with self.assertRaises(ios.IOSFault) as err:
                    ios.save_running(self.target, revision)
                self.assertEqual(err.exception.status, "save")
                self.assertTrue(err.exception.details)
                self.assertNotIn("interface Ethernet", str(err.exception))
