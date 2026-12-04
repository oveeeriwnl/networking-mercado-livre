"""Cadastro local, isolamento de destino e preservação do histórico."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from campus import demo, ios, settings
from campus.app import create_app


class InventoryTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, CAMPUS_FIXTURE_DIR=str(root / "fixture")))
        self.prior = self.enterContext(patch.object(ios, "_connect"))
        demo.initialize()
        self.root = settings.state_dir()
        sites = self.root / "sites.json"
        sites.write_text(json.dumps({
            "sites": [{"id": "teste", "name": "Site de teste"}], "default_site": "teste",
            "assignments": {name: "teste" for name in settings.ROLES}}))
        sites.chmod(0o600)
        self.client = self.new_client()
        self.body = {"site": "teste", "name": "Banco L2", "ip": "172.31.247.6", "port": 2222,
                     "role": "access", "platform": "IOL L2 declarado"}

    def new_client(self):
        client = create_app(fixture=True).test_client()
        self.assertEqual(client.get("/").status_code, 200)
        with client.session_transaction() as session:
            self.headers = {"X-NOC-Token": session["nonce"], "Origin": "http://localhost"}
        return client

    def login(self):
        self.assertEqual(self.client.post("/api/unlock", json={"code": settings.operator_code()},
                                          headers=self.headers).status_code, 200)

    def post(self, path, body, headers=None):
        return self.client.post(path, json=body, headers=self.headers if headers is None else headers)

    def test_register_edit_restart_and_reject_unapproved_input(self):
        url = "/api/inventory"
        self.assertEqual(self.post(url, self.body).status_code, 403)
        self.login()
        for invalid in [
            {"ip": "127.0.0.1"}, {"ip": "203.0.113.2"}, {"ip": "host.local"}, {"ip": "172.31.247.15"},
            {"ip": "172.31.247.2"}, {"port": True}, {"site": "naoexiste"}, {"serial": "forjado"},
            {"password": "placeholder"}, {"hostkey": "não aceito"},
        ]:
            with self.subTest(invalid=invalid):
                self.assertEqual(self.post(url, self.body | invalid).status_code, 400)
        self.assertEqual(self.post(url, self.body, headers={**self.headers, "Origin": "http://elsewhere"}).status_code, 403)
        response = self.post(url, self.body)
        self.assertEqual(response.status_code, 201)
        key = response.json["node"]["id"]
        self.assertTrue(key.startswith("catalog:"))
        edit = self.body | {"ip": "172.31.247.7", "port": 2200, "name": "Acesso editado"}
        self.assertEqual(self.post(f"{url}/{key}", edit).json["node"]["id"], key)
        self.assertEqual(self.post(f"/api/nodes/{key}/read", {}).status_code, 404)
        self.assertEqual(self.post(f"/api/nodes/{key}/preview", {"hostname": "OBS"}).status_code, 404)
        self.assertEqual(self.client.get(f"/api/nodes/{key}/backups").status_code, 404)
        scenario = self.new_client().get("/api/scenario").json
        item = scenario["catalog"][0]
        self.assertEqual((item["id"], item["site"], item["name"], item["ip"], item["port"]),
                         (key, edit["site"], edit["name"], edit["ip"], edit["port"]))
        self.assertIsNone(item["serial_declared"])
        self.assertEqual((self.root / "catalog.json").stat().st_mode & 0o777, 0o600)
        self.prior.assert_not_called()

    def test_create_site_reload_and_register_only_consultative(self):
        url = "/api/sites"
        original = self.client.get("/api/scenario").json
        configured = (self.root / "sites.json").read_bytes()
        self.assertEqual(self.post(url, {"name": "Novo Site"}).status_code, 403)
        self.login()
        self.assertEqual(self.post(url, {"name": "Novo Site"}, headers={}).status_code, 403)
        self.assertEqual(self.post(url, {"name": "Novo Site"}, headers={
            **self.headers, "Origin": "http://outra-origem"
        }).status_code, 403)
        for name in (None, True, "", "  ", "x" * 97, "Linha\nNova"):
            with self.subTest(name=name):
                self.assertEqual(self.post(url, {"name": name}).status_code, 400)
        self.assertEqual(self.post(url, {"name": "Novo Site", "default_site": True}).status_code, 400)
        self.assertEqual(self.post(url, {"name": " SITE  DE TESTE "}).status_code, 409)
        self.assertFalse((self.root / "site-registry.json").exists())

        result = self.post(url, {"name": "  Novo S\u00edtio  "})
        self.assertEqual(result.status_code, 201)
        site = result.json["site"]
        self.assertEqual(site["name"], "Novo S\u00edtio")
        self.assertEqual(self.post(url, {"name": "novo si\u0301tio"}).status_code, 409)
        current = self.client.get("/api/scenario").json
        self.assertEqual(current["sites"], original["sites"] + [site])
        for field in ("nodes", "default_site", "links"):
            self.assertEqual(current[field], original[field])
        self.assertEqual(current["catalog"], [])
        self.assertEqual((self.root / "sites.json").read_bytes(), configured)
        self.assertEqual((self.root / "site-registry.json").stat().st_mode & 0o777, 0o600)

        form = self.body | {"site": site["id"]}
        self.assertEqual(self.post("/api/inventory", form | {"ip":"203.0.113.2"}).status_code, 400)
        enrolled = form | {"ip":"172.31.247.2", "role":"core", "port":22}
        self.assertEqual(self.post("/api/inventory/core-01", enrolled).status_code, 400)
        record = self.post("/api/inventory", form)
        self.assertEqual(record.status_code, 201)
        self.assertEqual(self.post(f"/api/nodes/{record.json['node']['id']}/read", {}).status_code, 404)

        self.client = self.new_client()
        self.assertNotIn(site, self.client.get("/api/scenario").json["sites"])
        self.login()
        after_restart = self.client.get("/api/scenario").json
        self.assertEqual(after_restart["sites"], current["sites"])
        self.assertEqual(after_restart["catalog"], [record.json["node"]])
        self.prior.assert_not_called()

    def test_rename_preserves_transport_and_backups(self):
        self.login()
        url = "/api/nodes/core-01"
        backup = self.post(url + "/backups", {"source": "running"})
        self.assertEqual(backup.status_code, 201)
        receipt = backup.json["backup"]
        form = self.body | {"role": "core", "ip": "172.31.247.2", "port": 22, "name": "Core do Site"}
        for invalid in [{"ip": "172.31.247.8"}, {"port": 2222}, {"role": "router"}]:
            self.assertEqual(self.post("/api/inventory/core-01", form | invalid).status_code, 400)
        self.assertEqual(self.post("/api/inventory/core-01", form).json["node"]["name"], form["name"])
        self.client = self.new_client()
        self.login()
        scenario = self.client.get("/api/scenario").json
        self.assertTrue(any(link["a"] == "core-01" for link in scenario["links"]))
        item = next(n for n in scenario["nodes"] if n["id"] == "core-01")
        self.assertEqual((item["name"], item["platform"], item["ip"]), (form["name"], form["platform"], form["ip"]))
        reread = self.client.get(url + "/backups").json["backups"]
        self.assertTrue(any(entry["id"] == receipt["id"] and entry["sha256"] == receipt["sha256"] for entry in reread))


    def test_ssh_registration_and_rotation_pin_backend_only(self):
        from paramiko import RSAKey

        ios_root = self.root / "ios"
        ios_root.mkdir(mode=0o700)
        self.enterContext(patch.dict(os.environ, CAMPUS_IOS_STATE_DIR=str(ios_root)))
        guarded_connect = self.enterContext(patch.object(ios, "_connect"))
        (self.root / "sites.json").write_text('{"sites":[]}')
        client = create_app(integrated=True).test_client()
        self.assertEqual(client.get("/").status_code, 200)
        with client.session_transaction() as session:
            headers = {"X-NOC-Token": session["nonce"], "Origin": "http://localhost"}
        endpoint = "/api/inventory/core-01/ssh"
        initial = {"username": "lab-user", "password": "temporary-fixture-value"}
        self.assertEqual(client.post(endpoint, json=initial, headers=headers).status_code, 403)
        self.assertEqual(client.post("/api/unlock", json={"code": settings.operator_code()},
                                     headers=headers).status_code, 200)
        self.assertEqual(client.post(endpoint, json=initial, headers=headers).status_code, 400)
        self.assertFalse((ios_root / "targets.json").exists())
        key = RSAKey.generate(1024)
        pin = ios_root / "core-01.known_hosts"
        pin.write_text(f"172.31.247.2 {key.get_name()} {key.get_base64()}\n")
        pin.chmod(0o600)
        response = client.post(endpoint, json=initial, headers=headers)
        self.assertEqual(response.json, {"ok": True})
        original = json.loads((ios_root / "targets.json").read_text())["core-01"]
        secret = Path(original["password_file"])
        self.assertEqual(secret.stat().st_mode & 0o777, 0o600)
        self.assertEqual(secret.read_text().rstrip("\n"), initial["password"])
        self.assertNotIn(initial["password"], client.get("/api/scenario").get_data(as_text=True))
        response = client.post(endpoint, json={"username": "rotated-user", "password": ""}, headers=headers)
        self.assertEqual(response.json, {"ok": True})
        saved = json.loads((ios_root / "targets.json").read_text())["core-01"]
        self.assertEqual(saved["password_file"], str(secret))
        response = client.post(endpoint, json={"username": "", "password": "next-fixture-only"}, headers=headers)
        self.assertEqual(response.json, {"ok": True})
        saved = json.loads((ios_root / "targets.json").read_text())["core-01"]
        self.assertEqual(saved["username"], "rotated-user")
        self.assertNotEqual(saved["password_file"], str(secret))
        self.assertFalse(secret.exists())
        self.assertEqual(Path(saved["password_file"]).read_text().rstrip("\n"), "next-fixture-only")
        guarded_connect.assert_not_called()


    def test_standalone_save_requires_authorization_origin_and_fresh_read(self):
        url = "/api/nodes/core-01"
        untested = {"revision": "0" * 64}
        self.assertEqual(self.post(url + "/save", untested).status_code, 403)
        self.login()
        self.assertEqual(self.post(url + "/save", untested).status_code, 409)
        snapshot = self.post(url + "/read", {}).json["snapshot"]
        payload = {"revision": snapshot["revision"]}
        self.assertEqual(self.post(url + "/save", payload, headers={}).status_code, 403)
        self.assertEqual(self.post(url + "/save", payload | {"command": "show version"}).status_code, 400)
        saved = self.post(url + "/save", payload)
        self.assertEqual(saved.status_code, 200)
        self.assertTrue(saved.json["acknowledged"])
        self.assertEqual(saved.json["verification"]["startup_hostname"], "CORE-01")
        self.assertNotIn("running", saved.json)

    def test_interactive_terminal_has_no_route_without_local_ios_opt_in(self):
        endpoint = "/api/nodes/core-01/terminal"
        self.assertEqual(self.post(endpoint, {"action": "open"}).status_code, 403)
        self.login()
        self.assertEqual(self.post(endpoint, {"action": "open"}).status_code, 404)
        with patch.dict(os.environ, CAMPUS_TERMINAL_IOS_IDS="core-01"):
            with self.assertRaises(settings.SetupError):
                create_app(fixture=True)
