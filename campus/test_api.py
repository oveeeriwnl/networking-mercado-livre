"""Limites HTTP e ciclo do rascunho. A fixture substitui apenas o transporte."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from campus import demo, demo_device, ios, settings
from campus.app import create_app


class PortalTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, CAMPUS_FIXTURE_DIR=str(root / "isolado")))
        self.enterContext(patch.object(ios, "_connect"))
        demo.initialize()
        self.app = create_app(fixture=True)
        self.a = self.app.test_client()
        self.core = "/api/nodes/core-01"
        self.access = "/api/nodes/access-01"
        self.op = {"vlans": [{"id": 10, "name": "VLAN_DADOS"}, {"id": 20, "name": "VLAN_VOZ"},
                             {"id": 50, "name": "VLAN_SEGURANÇA"}]}
        self.a.get("/")
        with self.a.session_transaction() as sess:
            self.headers = {"X-NOC-Token": sess["nonce"]}

    def post(self, path, body):
        return self.a.post(path, json=body, headers=self.headers)

    def unlock(self):
        self.assertEqual(200, self.post("/api/unlock", {"code": settings.operator_code()}).status_code)

    def test_scope(self):
        scenario = self.a.get("/api/scenario").json
        self.assertEqual(scenario["mode"], "fixture")
        self.assertEqual({n["id"] for n in scenario["nodes"]}, set(settings.ROLES))
        self.assertTrue(all(n["serial_declared"] == "DEMO-"+n["name"] and n["serial"] is None for n in scenario["nodes"]))
        self.assertTrue(all(n["status"] == "declarado" for n in scenario["nodes"]))
        self.assertEqual(403,self.a.get("/", environ_overrides={"REMOTE_ADDR":"10.0.0.1"}).status_code)
        self.assertEqual(400,self.a.get("/",headers={"Host":"example.invalid"}).status_code)
        self.assertEqual(400,self.a.get("/api/scenario?ip=10.0.0.1").status_code)
        self.assertEqual(404,self.post("/api/nodes/outro/read",{}).status_code)
        self.assertEqual(403,self.a.post(self.core+"/read", json={}).status_code)
        self.assertEqual(400,self.post(self.core+"/read", {"ip":"127.0.0.1"}).status_code)
        self.assertEqual(400,self.post(self.core+"/preview", {"xml":"x"}).status_code)
        self.assertEqual(403,self.a.post(self.core+"/read",json={},headers={**self.headers,"Sec-Fetch-Site":"cross-site"}).status_code)

    def test_gns3_http_uses_only_operator_endpoints(self):
        with patch.dict(os.environ, CAMPUS_GNS3_PROFILE="iosv", CAMPUS_GNS3_MGMT="192.168.245.16/28"):
            portal = create_app().test_client()
            self.assertEqual(portal.get("/").status_code, 200)
            spec = portal.get("/api/scenario").get_json()
            self.assertEqual(spec["mode"], "lab")
            self.assertEqual([n["ip"] for n in spec["nodes"]], [f"192.168.245.{i}" for i in range(18, 22)])
            with portal.session_transaction() as session:
                headers = {"X-NOC-Token": session["nonce"]}
            with patch.object(ios, "_connect") as connect:
                for body in ({"ip": "192.168.245.25"}, {"port": 2222}, {"expected_serial": "FABRICADO"},
                             {"known_hosts": "/tmp/externo"}):
                    with self.subTest(field=list(body)[0]):
                        self.assertEqual(portal.post(self.core + "/read", json=body, headers=headers).status_code, 400)
                connect.assert_not_called()
            self.assertEqual(self.a.get("/api/scenario").json["nodes"][0]["ip"], "172.31.247.2")

    def test_chassis_model_uses_the_existing_version_read(self):
        original = demo_device.Device.send_command
        commands = []

        def reply(device, cmd, **kwargs):
            commands.append(cmd)
            output = original(device, cmd, **kwargs)
            if cmd == "show version":
                return output + "\nModel number : LAB-24T"
            return output

        with patch.object(demo_device.Device, "send_command", reply):
            snap = self.post(self.core + "/read", {}).json["snapshot"]
        self.assertEqual("LAB-24T", snap["model_observed"])
        self.assertEqual(1, commands.count("show version"))
        self.assertEqual("LAB-24T", self.a.get(self.core).json["snapshot"]["model_observed"])


    def test_catalog_entries_persist_outside_the_automation_scope(self):
        import json
        entries = [{"id": f"test-{i}", "name": f"Catálogo de teste {i}", "ip": f"192.0.2.{i}",
                    "role": "access", "platform": "Teste", "serial_declared": f"TESTE-{i:03}"}
                   for i in range(1, 57)]
        path = settings.state_dir() / "catalog.json"
        path.write_text(json.dumps(entries), encoding="utf-8")
        path.chmod(0o600)
        self.assertEqual(56, len(self.a.get("/api/scenario").json["catalog"]))
        # A leitura independente recupera os dados do diretório privado.
        from campus import catalog
        reloaded, error = catalog.load(settings.scenario(fixture=True)["nodes"])
        self.assertIsNone(error)
        scenario = self.a.get("/api/scenario").json
        self.assertEqual(scenario["catalog"], reloaded)
        self.assertEqual(set(settings.ROLES), {n["id"] for n in scenario["nodes"]})
        key = reloaded[-1]["id"]
        with patch.object(settings, "target") as resolve:
            self.assertEqual(404, self.a.get(f"/api/nodes/{key}").status_code)
            self.assertEqual(404, self.post(f"/api/nodes/{key}/read", {}).status_code)
            self.assertEqual(404, self.post(f"/api/nodes/{key}/preview", self.op).status_code)
            self.assertEqual(404, self.a.get(f"/api/nodes/{key}/backups").status_code)
            resolve.assert_not_called()
        path.write_text(json.dumps([dict(entries[0], port=2222)]), encoding="utf-8")
        catalog_only = self.a.get("/api/scenario").json["catalog"][0]
        self.assertEqual(2222, catalog_only["port"])
        self.assertEqual(404, self.post(f"/api/nodes/{catalog_only['id']}/read", {}).status_code)
        path.write_text(json.dumps([dict(entries[0], known_hosts="/tmp/invalid")]), encoding="utf-8")
        broken = self.a.get("/api/scenario").json
        self.assertFalse(broken["catalog"])
        self.assertTrue(broken["catalog_error"])
        self.assertEqual(set(settings.ROLES), {n["id"] for n in broken["nodes"]})

    def test_sensitive_read(self):
        for value in ("código errado", False):
            self.assertEqual(403,self.post("/api/unlock",{"code":value}).status_code)
        self.assertEqual(403,self.post(self.core+"/running",{}).status_code)
        snap=self.post(self.core+"/read",{}).json["snapshot"]
        self.assertNotIn("running",snap)
        self.assertEqual("DEMO-CORE-01",snap["serial"])
        self.assertIsNone(snap["model_observed"])
        self.assertEqual("fixture",snap["evidence_type"])
        self.unlock()
        response=self.post(self.core+"/running",{})
        self.assertEqual(200,response.status_code)
        self.assertEqual("no-store",response.headers["Cache-Control"])
        expected=ios.read(settings.target(settings.scenario()["nodes"][0],fixture=True))
        self.assertEqual(expected["running"],response.json["content"])
        self.assertEqual((response.json["source"], response.json["prompt"], response.json["simulated"]),
                         ("show running-config", "CORE-01#", True))
        self.assertTrue(response.json["observed_at"].endswith("+00:00"))
        configuration = demo_device.Device.configuration

        def with_invalid_byte(device, source):
            text = configuration(device, source)
            return text.replace("version 17.12", "version 17.12\n! byte de teste " + chr(0xdcff))

        with patch.object(demo_device.Device, "configuration", with_invalid_byte):
            result = self.post(self.core + "/running", {})
        self.assertEqual(200, result.status_code)
        self.assertIn("byte de teste <0xFF>", result.json["content"])

    def test_one_time_and_scoped_plan(self):
        draft=self.post(self.access+"/preview",self.op)
        self.assertEqual(200,draft.status_code)
        states={r["item"]:r["status"] for r in draft.json["rows"]}
        self.assertEqual(["existente","alterado","faltando"],[states["VLAN "+str(n)] for n in (10,20,50)])
        op={"token":draft.json["token"], "save":False}
        self.assertEqual(403,self.post(self.access+"/apply",op).status_code)
        self.unlock()
        self.assertEqual(409,self.post(self.core+"/apply",op).status_code)
        other=self.app.test_client()
        other.get("/")
        with other.session_transaction() as sess:
            headers={"X-NOC-Token":sess["nonce"]}
        other.post("/api/unlock",json={"code":settings.operator_code()},headers=headers)
        self.assertEqual(409,other.post(self.access+"/apply",json=op,headers=headers).status_code)
        self.assertEqual("ok",self.post(self.access+"/apply",op).json["status"])
        self.assertEqual(409,self.post(self.access+"/apply",op).status_code)
        check=self.post(self.access+"/validate",self.op).json
        self.assertEqual([],check["patch"])
        self.assertNotIn("token",check)
        self.assertEqual("VLAN_SEGURANÇA",next(r["observed"] for r in check["rows"] if r["item"]=="VLAN 50"))

    def test_superseded_and_outdated(self):
        self.unlock()
        first=self.post(self.core+"/preview",self.op).json["token"]
        second=self.post(self.core+"/preview",self.op).json["token"]
        self.assertEqual(409,self.post(self.core+"/apply",{"token":first,"save":False}).status_code)
        target=settings.target(settings.scenario()["nodes"][0],fixture=True)
        desired={"hostname":"CORE-CHANGED"}
        ios.apply(target,desired,ios.prepare(target,desired)["revision"],save=False)
        stale=self.post(self.core+"/apply",{"token":second,"save":False})
        self.assertEqual(409,stale.status_code)
        self.assertEqual("obsoleto",stale.json["category"])
        self.assertEqual(409,self.post(self.core+"/apply",{"token":second,"save":False}).status_code)
