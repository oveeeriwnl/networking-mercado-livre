"""Fronteiras do formulário e da confirmação. Testes isolados, sem SSH."""
from contextlib import closing
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from noc import inventory, links
from noc.app import create_app


class Panel(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.state = Path(temporary.name)
        key = self.state / "client"
        key.touch(mode=0o600)
        manifest = self.state / "targets.json"
        manifest.touch(mode=0o600)
        base = dict(port=830, username="mlops", key_path=str(key), hostkey="ssh-rsa TEST_ONLY", serial="")
        manifest.write_text(json.dumps([
            dict(base, name="A", ip="198.18.68.2"), dict(base, name="B", ip="198.18.68.3")
        ]))
        env = patch.dict(os.environ, {"NOC_STATE_DIR": str(self.state), "NOC_MANIFEST": str(manifest),
                                      "NOC_MGMT_CIDR": "198.18.68.0/29"})
        env.start()
        self.addCleanup(env.stop)
        self.client = create_app().test_client()
        with self.client.session_transaction() as session:
            session["nonce"] = "client-a"
        targets = self.client.get("/api/inventory").json["targets"]
        self.a, self.b = [item["id"] for item in targets]

    def post(self, url, value):
        return self.client.post(url, json=value, headers={"X-NOC-Token": "client-a"})

    def test_veth_requires_both_namespaces_and_indices(self):
        left = dict(netns="s1", ifindex=6, peer_netns="s2", peer_ifindex=6)
        right = dict(netns="s2", ifindex=6, peer_netns="s1", peer_ifindex=6)
        self.assertTrue(links.reciprocal(left, right))
        self.assertFalse(links.reciprocal(left, dict(right, peer_netns="s3")))
        self.assertFalse(links.reciprocal(left, dict(right, peer_ifindex=None)))
        self.assertFalse(links.reciprocal({}, {}))

    def test_inventory_is_private_and_persistent(self):
        payload = {"name":"A atualizado", "ip":"198.18.68.2", "serial":"NOVO"}
        self.assertEqual(self.post("/api/inventory", payload).status_code, 200)
        item = self.client.get("/api/inventory").json["targets"][0]
        self.assertEqual(item, dict(payload, id=self.a))
        with closing(inventory.connect()) as db:
            self.assertEqual(inventory.get_target(db, inventory.profiles(), self.a)["serial"], "NOVO")

    def test_forbidden_destinations(self):
        for addr in ("127.0.0.1", "198.18.68.4", "lab.example", "198.18.68.2:22"):
            with self.subTest(addr=addr):
                self.assertEqual(self.post("/api/inventory", dict(name="A", ip=addr, serial="")).status_code, 400)

    def test_browser_guards(self):
        self.assertEqual(self.client.get("/", headers={"Host":"outside.example"}).status_code, 400)
        self.assertEqual(self.client.post("/api/inventory",json={}).status_code, 403)
        self.assertEqual(self.client.post("/api/inventory", json={}, headers={
            "X-NOC-Token":"client-a", "Sec-Fetch-Site":"cross-site"
        }).status_code, 403)

    def preview(self):
        op = {"kind":"hostname", "hostname":"SW-A"}
        plan = dict(operation=op, revision="baseline", delta=[])
        with patch("noc.app.protocol.preview", return_value=plan):
            return self.post(f"/api/targets/{self.a}/preview", op).json["token"]

    def test_confirmation_is_one_time_and_per_target(self):
        token = self.preview()
        with patch("noc.app.protocol.apply", return_value=dict(status="ok")) as apply:
            self.assertEqual(self.post(f"/api/targets/{self.b}/apply", {"token":token}).status_code, 400)
            self.assertEqual(self.post(f"/api/targets/{self.a}/apply", {"token":token}).status_code, 200)
            self.assertEqual(self.post(f"/api/targets/{self.a}/apply", {"token":token}).status_code, 400)
            self.assertEqual(apply.call_count, 1)

    def test_editing_inventory_invalidates_preview(self):
        token = self.preview()
        self.post("/api/inventory", {"name":"Outro nome","ip":"198.18.68.2","serial":"ALTERADO"})
        with patch("noc.app.protocol.apply") as apply:
            self.assertEqual(self.post(f"/api/targets/{self.a}/apply", {"token":token}).status_code, 400)
            apply.assert_not_called()

    def test_copia_avulsa_exige_sessao_e_fonte_tipadas(self):
        url = f"/api/targets/{self.a}/backups"
        with patch("noc.app.backups.capture") as capture:
            self.assertEqual(self.client.post(url, json={}).status_code, 403)
            for body in ({"source": "candidate"}, {"source": []}, {"ip": "198.18.68.3"}):
                self.assertEqual(self.post(url, body).status_code, 400)
            capture.assert_not_called()
            capture.return_value = {"sha256": "b" * 64, "source": "running"}
            response = self.post(url, {})
            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.json, {"backup": capture.return_value})
            self.assertEqual(capture.call_args.args[0]["id"], self.a)
            self.assertEqual(capture.call_args.kwargs, {"source": "running"})

    def test_lista_de_copias_e_comparacao_respeitam_o_alvo(self):
        url = f"/api/targets/{self.b}"
        with patch("noc.app.backups.list_backups", return_value=[]) as saved:
            self.assertEqual(self.client.get(url + "/backups").json, {"backups": []})
            self.assertEqual(saved.call_args.args[0]["id"], self.b)
        with patch("noc.app.comparison.compare", return_value={"rows": []}) as compare:
            self.assertEqual(self.client.get(url + "/compare").status_code, 405)
            self.assertEqual(self.client.post(url + "/compare", json={}).status_code, 403)
            self.assertEqual(self.post("/api/targets/9999/compare", {"baseline": "pdf"}).status_code, 400)
            compare.assert_not_called()
            self.assertEqual(self.post(url + "/compare", {"baseline": "pdf"}).json, {"rows": []})
            target, data = compare.call_args.args
            self.assertEqual((target["id"], data), (self.b, {"baseline": "pdf"}))
