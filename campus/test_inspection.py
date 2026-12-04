"""Limites HTTP de leitura do console e da cópia privada com CLI sintética."""
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from campus import demo, demo_device, ios, settings
from campus.app import create_app


class InspectionTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, CAMPUS_FIXTURE_DIR=str(root / "fixture")))
        self.enterContext(patch.object(ios, "_connect", demo_device.connect))
        demo.initialize()
        self.client = create_app(fixture=True).test_client()
        self.client.get("/")
        with self.client.session_transaction() as session:
            self.headers = {"X-NOC-Token":session["nonce"]}
        self.base = "/api/nodes/access-01/"

    def post(self, path, body, **kwargs):
        return self.client.post(path, json=body, headers=self.headers, **kwargs)

    def unlock(self):
        self.assertEqual(self.post("/api/unlock", {"code":settings.operator_code()}).status_code, 200)

    def test_authentication_target_scope_and_origin(self):
        for leaf, body in [("console", {"command":"version"}),
                           ("interface-detail", {"interface":"Ethernet0/1"}),
                           ("backups/" + "a"*32 + "/download", {})]:
            self.assertEqual(self.post(self.base + leaf, body).status_code, 403)
        self.unlock()
        route = self.base + "console"
        self.assertEqual(self.post(route, {"command":"version", "ip":"127.0.0.1"}).status_code, 400)
        self.assertEqual(self.post(route, {"command":"something-else"}).status_code, 400)
        self.assertEqual(self.post("/api/nodes/unregistered/console", {"command":"version"}).status_code, 404)
        self.assertEqual(self.client.post(route, json={"command":"version"},
                         headers={**self.headers, "Origin":"https://example.invalid"}).status_code, 403)
        self.assertEqual(self.post(route, {"command":"version"},
                         environ_overrides={"REMOTE_ADDR":"192.0.2.4"}).status_code, 403)

    def test_fixture_console_and_interface_are_scoped_to_device(self):
        self.unlock()
        for key, hostname in [("core-01","CORE-01"),("access-01","ACCESS-01"),
                              ("access-02","ACCESS-02"),("r1","R1")]:
            response = self.post("/api/nodes/" + key + "/console", {"command":"version"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual((response.json["device_id"], response.json["hostname"]), (key, hostname))
            self.assertTrue(response.json["simulated"])
            self.assertIn("no-store", response.headers["Cache-Control"])
        for name in ("Ethernet0/0","Ethernet0/1"):
            response = self.post(self.base + "interface-detail", {"interface":name})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json["interface"],name)
            self.assertTrue(response.json["stanza"].startswith("interface " + name + "\n"))

    def test_download_startup_from_its_own_receipt(self):
        self.unlock()
        receipt = self.post(self.base + "backups", {"source":"startup"}).json["backup"]
        response = self.post(self.base + "backups/" + receipt["id"] + "/download", {})
        self.assertEqual(response.status_code, 200)
        self.assertIn("_startup.cfg", response.headers["Content-Disposition"])
        self.assertEqual(hashlib.sha256(response.data).hexdigest(), receipt["sha256"])

    def test_download_matches_independent_read_and_rejects_wrong_device(self):
        self.unlock()
        capture = self.post(self.base + "backups", {"source":"running"})
        self.assertEqual(capture.status_code, 201)
        meta = capture.json["backup"]
        url = "backups/" + meta["id"] + "/download"
        response = self.post(self.base + url, {})
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response.headers["Content-Disposition"])
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(response.headers["X-Backup-SHA256"], hashlib.sha256(response.data).hexdigest())
        self.assertEqual((meta["sha256"], meta["bytes"]), (response.headers["X-Backup-SHA256"], len(response.data)))
        independent = self.post(self.base + "console", {"command":"running"})
        self.assertEqual(independent.status_code, 200)
        self.assertEqual(response.data, independent.json["content"].encode("utf8"))
        self.assertTrue(meta["independently_verified"])
        self.assertEqual(self.post("/api/nodes/access-02/" + url, {}).status_code, 404)
        self.assertEqual(self.post(self.base + "backups/bad/download", {}).status_code, 400)
