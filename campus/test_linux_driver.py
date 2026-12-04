"""Contratos do Atlas com respostas de RPC injetadas. Nenhum socket ou NOS neste teste."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from paramiko import ECDSAKey

from campus import linux_driver, settings
from campus.app import create_app
from noc import model, protocol
from noc.test_protocol import Device


class Switch(Device):
    """Aplica as folhas do patch na árvore da fixture e contabiliza RPCs enviadas."""
    session_id = "37"

    def edit_config(self, target, config, **options):
        assert target in self.locks
        self.edits += 1
        source = self.stores[target].find(model.N + "switch")
        change = config.find(model.N + "switch")
        if change.find(model.N + "hostname") is not None:
            source.find(model.N + "hostname").text = change.findtext(model.N + "hostname")
        for data in change.findall(model.N + "vlans/" + model.N + "vlan"):
            vlans = source.find(model.N + "vlans")
            existing = [e for e in vlans if e.findtext(model.N + "id") == data.findtext(model.N + "id")]
            for node in existing:
                vlans.remove(node)
            vlans.append(deepcopy(data))
        return self.invoke("edit-config", target)


class AtlasLinuxTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.manifest = self.root / "devices.json"
        key = self.root / "automation.key"
        key.write_text("Este arquivo de teste nunca atende SSH.", encoding="utf8")
        key.chmod(0o600)
        self.entries = []
        for index in (1, 2):
            public = ECDSAKey.generate()
            self.entries.append(dict(name=f"S{index}", ip=f"198.18.68.{index+1}", port=830, username="mlops",
                key_path=str(key), profile="ml-linux-switch", hostkey=public.get_name() + " " + public.get_base64(),
                serial=f"ML-LNX-{index:03}"))
        self.write_manifest()
        self.enterContext(patch.dict(os.environ, CAMPUS_LINUX_MANIFEST=str(self.manifest),
                              NOC_MGMT_CIDR="198.18.68.0/29", CAMPUS_STATE_DIR=str(self.root / "estado")))
        self.device = Switch()
        self.enterContext(patch.object(protocol, "connect", return_value=self.device))
        self.fresh_client()
        self.form = {"hostname": "SW-BASE", "vlans": [
            {"id": 10, "name": "VLAN_DADOS"}, {"id": 20, "name": "VLAN_VOZ"},
            {"id": 50, "name": "VLAN_SEGURANÇA"}]}

    def test_download_original_datastores_and_device_scope(self):
        import hashlib
        self.unlock()
        for source in ("running", "startup"):
            receipt = self.post("backups", {"source": source}).json["backup"]
            route = "backups/" + receipt["id"] + "/download"
            response = self.post(route, {})
            self.assertEqual(response.status_code, 200)
            self.assertEqual((len(response.data), hashlib.sha256(response.data).hexdigest()),
                             (receipt["bytes"], receipt["sha256"]))
            self.assertIn(receipt["hostname"] + "_", response.headers["Content-Disposition"])
            self.assertIn("_" + source + ".xml", response.headers["Content-Disposition"])
            self.assertNotEqual(self.post(route, {}, node="s2").status_code, 200)
        self.fresh_client()
        self.assertEqual(self.post(route, {}).status_code, 403)

    def write_manifest(self):
        self.manifest.write_text(json.dumps(self.entries), encoding="utf8")
        self.manifest.chmod(0o600)

    def fresh_client(self):
        self.web = create_app(linux=True).test_client()
        self.web.get("/")
        with self.web.session_transaction() as sess:
            self.headers = {"X-NOC-Token": sess["nonce"]}

    def post(self, action, data, *, node="s1"):
        return self.web.post(f"/api/nodes/{node}/{action}", json=data, headers=self.headers)

    def unlock(self):
        result = self.web.post("/api/unlock", json={"code":settings.operator_code()}, headers=self.headers)
        self.assertEqual(result.status_code, 200)

    def test_site_demo_isolado_preserva_ids_linux_e_backups_anteriores(self):
        # A sessão inicial representa o portal Linux anterior à inclusão do Site Demo.
        self.unlock()
        previous = self.post("backups", {"source":"running"}).json["backup"]
        with patch.dict(os.environ, CAMPUS_IOS_STATE_DIR=""):
            self.web = create_app(integrated=True).test_client()
            self.web.get("/")
            with self.web.session_transaction() as sess:
                self.headers = {"X-NOC-Token": sess["nonce"]}
            spec = self.web.get("/api/scenario").json
            self.assertEqual((spec["mode"], spec["default_site"]), ("integrado", "site-demo"))
            cisco = [n for n in spec["nodes"] if n["site"] == "site-demo"]
            self.assertEqual([n["id"] for n in cisco], ["core-01","access-01","access-02","r1"])
            self.assertTrue(all(n["profile"] == "cisco-ios" and n["enrollment"] == "unavailable"
                                and n["status"] == "declarado" and n["serial"] is None for n in cisco))
            self.assertEqual([n["id"] for n in spec["nodes"] if n["site"] == "galpao-lab"], ["s1","s2"])
            self.assertEqual([(l["a"],l["b"]) for l in spec["links"] if l["site"] == "site-demo"],
                             [("core-01","access-01"),("core-01","access-02"),("core-01","r1")])
            self.assertEqual(403, self.web.get("/api/nodes/core-01").status_code)
            self.unlock()
            with patch("campus.ios._connect") as ssh:
                missing = self.post("read", {}, node="core-01")
                self.assertEqual(missing.status_code, 503, missing.json)
                self.assertEqual(missing.json["category"], "preparo")
                self.assertEqual(503, self.post("backups", {"source":"running"}, node="access-02").status_code)
                self.assertEqual(503, self.post("console", {"command":"version"}, node="r1").status_code)
                self.assertEqual(400, self.post("read", {"ip":"192.0.2.1"}, node="s1").status_code)
                plan = self.post("preview", self.form).json
                denied = self.post("apply", {"token":plan["token"], "save":False}, node="core-01")
                self.assertEqual(409, denied.status_code)
                self.assertEqual(0, self.device.edits)
                ssh.assert_not_called()
            self.assertEqual("ML-LNX-001", self.post("read", {}).json["snapshot"]["serial"])
            history = self.web.get("/api/nodes/s1/backups").json["backups"]
            self.assertEqual([(b["id"], b["sha256"]) for b in history], [(previous["id"], previous["sha256"])])
            self.device.serial = self.entries[1]["serial"]
            self.assertEqual(self.web.get("/api/nodes/s2/backups").json["backups"], [])

    def test_registration_privada_despacha_para_ios_sem_sobrescrever_galpao(self):
        # Arquivos e driver de teste: verifica a escolha de transporte, sem abrir SSH.
        root = self.root / "cadastro-ios"
        root.mkdir(mode=0o700)
        node = settings.scenario()["nodes"][0]
        pin = root / "pins"
        pin.touch(mode=0o600)
        hostkey = ECDSAKey.generate()
        pin.write_text(f"{node['ip']} {hostkey.get_name()} {hostkey.get_base64()}\n")
        password = root / "password-test"
        password.touch(mode=0o600)
        password.write_text("descartavel-para-teste")
        manifest = root / "targets.json"
        manifest.touch(mode=0o600)
        manifest.write_text(json.dumps({node["id"]: dict(username="conta-de-teste",
            known_hosts=str(pin), password_file=str(password), expected_serial="TEST-SWITCH")}))
        with patch.dict(os.environ, CAMPUS_IOS_STATE_DIR=str(root)):
            self.web = create_app(integrated=True).test_client()
            self.web.get("/")
            with self.web.session_transaction() as sess:
                self.headers = {"X-NOC-Token": sess["nonce"]}
            response = self.web.get("/api/scenario")
            core = next(n for n in response.json["nodes"] if n["id"] == node["id"])
            self.assertEqual((core["enrollment"], core["status"], core["serial_declared"], core["serial"]),
                             ("enrolled", "declarado", "TEST-SWITCH", None))
            self.assertNotIn("password", response.get_data(as_text=True))
            self.unlock()
            with patch("campus.ios.read", return_value={"hostname":"TEST-SWITCH","vlans":{},
                       "identity":{"scope":"serial_observado"}, "evidence_type":"unit_test"}) as read:
                result = self.post("read", {}, node=node["id"])
                self.assertEqual(result.status_code, 200, result.json)
                self.assertEqual(result.json["snapshot"]["evidence_type"], "unit_test")
                t = read.call_args.args[0]
                self.assertEqual((t["id"],t["site"],t["port"],t["ip"], t["archive_root"]),
                                 (node["id"],"site-demo",22,node["ip"],str(root)))
                self.assertFalse(t["fixture"])
                self.assertEqual(self.post("read", {}).json["snapshot"]["serial"], "ML-LNX-001")
                read.assert_called_once()
            # Ao retirar o cadastro, uma leitura nova precisa invalidar o resultado anterior.
            (root / ".campus-fixture").touch()
            self.assertEqual(503, self.post("read", {}, node=node["id"]).status_code)
            detail = self.web.get("/api/nodes/" + node["id"]).json
            self.assertEqual((detail["snapshot"], detail["node"]["enrollment"]), (None, "unavailable"))

    def test_integrated_sem_manifesto_linux_e_sem_fixture(self):
        from campus import demo_device, ios
        with patch.dict(os.environ, CAMPUS_LINUX_MANIFEST="", NOC_MANIFEST=""):
            spec = create_app(integrated=True).test_client().get("/api/scenario").json
            self.assertEqual(len(spec["nodes"]), 4)
            self.assertEqual(len(spec["links"]), 3)
        with patch.object(ios, "_connect", demo_device.connect), self.assertRaises(settings.SetupError):
            create_app(integrated=True)

    def test_preserva_localidades_privadas_e_nao_regrava_sites(self):
        root = settings.state_dir()
        path = root / "sites.json"
        config = {"sites":[{"id":"galpao-lab","name":"Galpão do ensaio"},{"id":"sul","name":"Galpão Sul"}],
                  "default_site":"sul","assignments":{"s2":"sul"}}
        path.write_text(json.dumps(config)); path.chmod(0o600)
        portal = create_app(integrated=True).test_client()
        scenario = portal.get("/api/scenario").json
        self.assertEqual([s["id"] for s in scenario["sites"]], ["site-demo","galpao-lab","sul"])
        self.assertEqual(next(n["site"] for n in scenario["nodes"] if n["id"] == "s2"), "sul")
        self.assertEqual(json.loads(path.read_text()), config)

    def test_lote_sem_save_e_depois_com_save_e_idempotencia(self):
        spec = self.web.get("/api/scenario").json
        self.assertEqual([n["id"] for n in spec["nodes"]], ["s1", "s2"])
        self.assertNotIn("hostkey", json.dumps(spec))
        self.assertNotIn("key_path", json.dumps(spec))
        self.assertEqual(self.post("read", {}).status_code, 403)
        self.assertEqual(self.web.get("/api/nodes/s1/backups").status_code, 403)
        self.unlock()
        actual = self.post("read", {}).json["snapshot"]
        self.assertEqual(actual["interfaces"]["swp1"]["access_vlan"], 1)
        self.assertEqual(actual["interfaces"]["swp2"]["oper"], "up")
        self.assertEqual(actual["netconf_session_id"], 37)
        self.assertEqual(actual["identity_scope"], "serial_virtual_observado")
        plan = self.post("preview", self.form).json
        self.assertEqual(len(plan["patch"]), 2)
        result = self.post("apply", {"token":plan["token"], "save":False})
        self.assertEqual(result.status_code, 200, result.json)
        self.assertEqual((self.device.edits, self.device.copies), (1,0))
        self.assertNotIn(("get-config", "startup"), self.device.trace)
        self.assertIn("get-config running: ok", result.json["rpc"])
        self.assertEqual(self.post("read", {}).json["snapshot"]["vlans"]["50"], "VLAN_SEGURANÇA")
        for expected_copies in (1,1):
            plan = self.post("preview", self.form).json
            self.assertEqual(plan["patch"], [])
            result = self.post("apply", {"token":plan["token"], "save":True})
            self.assertEqual(result.status_code, 200, result.json)
            self.assertEqual(result.json["persistence"], "startup_conferido")
            self.assertEqual((self.device.edits,self.device.copies), (1,expected_copies))

    def test_pedido_malformado_e_revisao_obsoleta_sem_escrita(self):
        self.unlock()
        for form in [{"xml": "<config/>"}, {"ip": "192.0.2.1"}, {"vlans": [{"id":1,"name":"MGMT"}]},
                     {"vlans":[{"id":20,"name":"A"},{"id":20,"name":"B"}]},
                     {"vlans":[{"id":10,"name":"VLAN_VOZ"}]}]:
            self.assertEqual(self.post("preview",form).status_code,400)
        plan = self.post("preview",self.form).json
        self.device.stores["running"].find(".//"+model.N+"hostname").text = "OUTRO"
        denied = self.post("apply",{"token":plan["token"],"save":True})
        self.assertEqual(denied.json["category"], "obsoleto")
        self.assertEqual(self.device.edits,0)
        self.assertEqual(self.post("read",{}).json["snapshot"]["hostname"], "OUTRO")

    def test_backup_privado_com_reinicio_sem_editar_o_alvo(self):
        self.unlock()
        backup = self.post("backups", {"source":"running"})
        self.assertEqual(backup.status_code,201,backup.json)
        meta = backup.json["backup"]
        self.assertEqual(meta["netconf_session_id"],37)
        self.assertNotIn("content",meta)
        files = list((self.root / "estado" / "backups").rglob("*.xml"))
        self.assertEqual(len(files),1)
        self.assertEqual(files[0].stat().st_mode & 0o777,0o600)
        import hashlib
        self.assertEqual(hashlib.sha256(files[0].read_bytes()).hexdigest(), meta["sha256"])
        self.fresh_client()
        self.unlock()
        history = self.web.get("/api/nodes/s1/backups").json["backups"]
        self.assertEqual([(x["id"], x["sha256"]) for x in history], [(meta["id"], meta["sha256"])])
        self.device.stores["running"].find(".//"+model.N+"hostname").text = "DESVIO"
        diff = self.post("compare",{"backup_id":meta["id"]}).json
        self.assertEqual(diff["counts"]["divergente"],1)
        self.assertEqual((self.device.edits,self.device.copies), (0,0))
        self.device.serial = self.entries[1]["serial"]
        self.assertEqual(self.web.get("/api/nodes/s2/backups").json["backups"], [])
        self.assertNotEqual(self.post("compare",{"backup_id":meta["id"]}, node="s2").status_code,200)

    def test_serie_divergente_ou_ausente_bloqueia_lote_e_backup(self):
        self.unlock()
        for serial in ("OUTRA",None):
            self.device.serial = serial
            self.assertEqual(self.post("preview", self.form).json["category"], "identidade")
            self.assertEqual(self.post("backups", {"source":"running"}).json["category"], "identidade")
        self.assertEqual((self.device.edits,self.device.copies), (0,0))

    def test_conta_segue_o_formato_que_o_agente_aceita(self):
        for invalid in ("_conta", "a"*32, "root", "admin"):
            self.entries[0]["username"] = invalid
            self.write_manifest()
            with self.subTest(invalid=invalid), self.assertRaises(settings.SetupError):
                linux_driver.profiles()
        for accepted in ("a", "a"*31):
            self.entries[0]["username"] = accepted
            self.write_manifest()
            self.assertEqual(linux_driver.profiles()["s1"]["username"], accepted)

    def test_manifesto_rejeita_rede_externa_e_chave_reutilizada(self):
        self.entries[0]["ip"] = "203.0.113.1"
        self.write_manifest()
        with self.assertRaises(settings.SetupError):
            linux_driver.profiles()
        self.entries[0]["ip"] = "198.18.68.2"
        self.entries[0]["hostkey"] = self.entries[1]["hostkey"]
        self.write_manifest()
        with self.assertRaises(settings.SetupError):
            linux_driver.profiles()
