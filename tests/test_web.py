"""Testes do formulário com backend injetado. Não abrem sessões SSH."""

import http.cookiejar
from pathlib import Path
import tempfile
import threading
import urllib.parse
import urllib.request
from wsgiref.simple_server import make_server
import re
import unittest
from html.parser import HTMLParser
from unittest.mock import Mock, patch

from werkzeug.datastructures import MultiDict

from app import DEFAULT_HOSTNAME, DEFAULT_ROWS, create_app


class ComparisonTable(HTMLParser):
    """Lê texto das células para conferir a posição de cada valor apresentado."""

    def __init__(self, html):
        super().__init__()
        self.rows = []
        self.cell = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        if tag in ("th", "td"):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.rows[-1].append("".join(self.cell))
            self.cell = None


class WebTest(unittest.TestCase):
    def setUp(self):
        self.runner = Mock(return_value={
            "status": "ok", "message": "Leitura concluída.", "rows": [], "details": [],
        })
        self.app = create_app(self.runner)
        self.client = self.app.test_client()
        self.first = self.client.get("/")
        match = re.search(r'name="csrf_token" value="([^"]+)"', self.first.get_data(as_text=True))
        self.form = MultiDict([("csrf_token", match[1]), ("hostname", DEFAULT_HOSTNAME), ("action", "validar")])
        self.form.setlist("vlan_id", [row[0] for row in DEFAULT_ROWS])
        self.form.setlist("vlan_name", [row[1] for row in DEFAULT_ROWS])

    def test_defaults_and_browser_protections(self):
        page = self.first.get_data(as_text=True)
        self.assertEqual(self.first.status_code, 200)
        for value in [DEFAULT_HOSTNAME, "VLAN_DADOS", "VLAN_VOZ", "VLAN_SEGURANÇA", "Somente validar", "Aplicar e validar"]:
            self.assertIn(value, page)
        self.assertIn("frame-ancestors 'none'", self.first.headers["Content-Security-Policy"])
        self.assertIn("HttpOnly", self.first.headers["Set-Cookie"])
        self.assertIn("SameSite=Strict", self.first.headers["Set-Cookie"])
        self.assertIn("no-store", self.first.headers["Cache-Control"])
        self.runner.assert_not_called()

    def test_accepts_explicit_apply_and_selected_vlan(self):
        self.form["action"] = "aplicar"
        self.form["hostname"] = "SW-2"
        self.form.setlist("vlan_id", ["10", "30", "50"])
        response = self.client.post("/", data=self.form)
        self.assertEqual(response.status_code, 200)
        self.runner.assert_called_once_with(
            "SW-2", {10: "VLAN_DADOS", 30: "VLAN_VOZ", 50: "VLAN_SEGURANÇA"}, apply=True,
        )

    def test_read_only_alert_then_form_restored(self):
        def observed(hostname, vlans, apply):
            self.assertFalse(apply)
            rows = []
            for raw_id, original in DEFAULT_ROWS:
                expected = vlans[int(raw_id)]
                rows.append({
                    "item": f"VLAN {raw_id}", "before": original, "expected": expected,
                    "observed": original, "ok": expected == original,
                })
            status = "ok" if all(row["ok"] for row in rows) else "divergencia"
            return {"status": status, "message": "Leitura do teste.", "rows": rows, "details": []}

        self.runner.side_effect = observed
        self.form.setlist("vlan_name", ["VLAN_DADOS", "VLAN_VOZ_TESTE", "VLAN_SEGURANÇA"])
        page = self.client.post("/", data=self.form).get_data(as_text=True)
        self.assertIn("Divergência encontrada", page)
        self.assertIn(["VLAN 20", "VLAN_VOZ", "VLAN_VOZ_TESTE", "VLAN_VOZ", "Divergente"], ComparisonTable(page).rows)
        self.assertIn(["VLAN 50", "VLAN_SEGURANÇA", "VLAN_SEGURANÇA", "VLAN_SEGURANÇA", "Conforme"], ComparisonTable(page).rows)
        self.form.setlist("vlan_name", [row[1] for row in DEFAULT_ROWS])
        page = self.client.post("/", data=self.form).get_data(as_text=True)
        self.assertIn("Validação positiva", page)
        self.assertIn(["VLAN 20", "VLAN_VOZ", "VLAN_VOZ", "VLAN_VOZ", "Conforme"], ComparisonTable(page).rows)

    def test_duplicate_or_unsafe_input_does_not_reach_runner(self):
        cases = [
            ("vlan_id", ["10", "010", "50"]), ("vlan_id", ["1", "20", "50"]),
            ("vlan_id", ["10", "1002", "50"]), ("vlan_id", ["10", "２０", "50"]),
            ("vlan_name", ["Dados", "dados", "Voz"]), ("vlan_name", ["A", "Ç" * 17, "C"]),
            ("vlan_name", ["A", "VLAN\nB", "C"]), ("vlan_name", ["A", "A;B", "C"]),
            ("vlan_name", ["A", "A B", "C"]), ("hostname", ["SW-"]), ("hostname", ["SW\nNAME"]),
        ]
        for key, values in cases:
            with self.subTest(key=key, values=values):
                data = self.form.copy()
                data.setlist(key, values)
                self.assertEqual(self.client.post("/", data=data).status_code, 422)
        self.runner.assert_not_called()

    def test_rejects_unexpected_fields_cardinality_and_action(self):
        for key, values in [
            ("host", ["192.0.2.100"]), ("action", ["aplicar", "validar"]),
            ("action", ["outra"]), ("vlan_id", ["10", "20"]), ("vlan_name", ["A", "B", "C", "D"]),
        ]:
            with self.subTest(key=key):
                data = self.form.copy()
                data.setlist(key, values)
                self.assertEqual(self.client.post("/", data=data).status_code, 400)
        self.assertEqual(self.client.post("/?host=teste", data=self.form).status_code, 400)
        self.runner.assert_not_called()

    def test_rejects_invalid_csrf_foreign_session_host_and_media_type(self):
        self.assertEqual(self.app.test_client().post("/", data=self.form).status_code, 403)
        self.assertEqual(self.client.post("/", data=self.form, headers={"Host": "desconhecido.invalid"}).status_code, 400)
        self.assertEqual(self.client.post("/", json={"action": "aplicar"}).status_code, 415)
        self.form["csrf_token"] = "ç" * 43
        self.assertEqual(self.client.post("/", data=self.form).status_code, 403)
        self.runner.assert_not_called()

    def test_length_limit(self):
        self.form["hostname"] = "A" * 8193
        self.assertEqual(self.client.post("/", data=self.form).status_code, 413)
        self.runner.assert_not_called()

    def test_preserves_missing_unread_and_html_safety(self):
        self.runner.return_value = {
            "status": "parcial", "message": "Confira a leitura da CLI.",
            "rows": [
                {"item": "VLAN 10", "before": "Ausente", "expected": "X", "observed": None, "ok": False},
                {"item": "VLAN 20", "before": "Y", "expected": "Y", "observed": "Ausente", "ok": False},
            ],
            "details": ["<script>exemplo</script>"],
        }
        page = self.client.post("/", data=self.form).get_data(as_text=True)
        table = ComparisonTable(page).rows
        self.assertIn(["VLAN 10", "Ausente", "X", "Sem leitura", "Sem leitura"], table)
        self.assertIn(["VLAN 20", "Y", "Y", "Ausente", "Divergente"], table)
        self.assertIn("Possível aplicação parcial", page)
        self.assertNotIn("<script>", page)
        self.assertIn("&lt;script&gt;", page)

    def test_unexpected_exception_omits_driver_payload(self):
        self.runner.side_effect = RuntimeError("detalhe privado de teste")
        response = self.client.post("/", data=self.form)
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("detalhe privado", response.get_data(as_text=True))


class FormOverHTTP(unittest.TestCase):
    """TCP e HTML reais em loopback. A conexão com o switch é uma fixture de CLI."""

    def test_aceitacao_http_com_cli_simulada(self):
        if __package__:
            from .test_switch import IOSFixture
        else:
            from test_switch import IOSFixture

        import switch_ops

        ios = IOSFixture()
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(switch_ops, "private_directory", return_value=Path(temp)))
        self.enterContext(patch.object(switch_ops, "settings", return_value=(99, {})))
        self.enterContext(patch.object(switch_ops, "connect", return_value=ios))

        server = make_server("127.0.0.1", 0, create_app())
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        address = f"http://127.0.0.1:{server.server_port}/"
        client = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        )

        def submit(previous, action, vlan20=None):
            parser = FormInputs()
            parser.feed(previous)
            payload = parser.fields
            if vlan20 is not None:
                name_fields = [i for i, (key, _) in enumerate(payload) if key == "vlan_name"]
                payload[name_fields[1]] = ("vlan_name", vlan20)
            payload.append(("action", action))
            with client.open(address, data=urllib.parse.urlencode(payload).encode("ascii"), timeout=10) as response:
                return response.read().decode("utf-8")

        with client.open(address, timeout=10) as response:
            form = response.read().decode("utf-8")
        before_cli = ios.send_command("show vlan brief")
        self.assertIn("OLD", before_cli)
        positive = submit(form, "aplicar")
        self.assertIn(["VLAN 20", "OLD", "VLAN_VOZ", "VLAN_VOZ", "Conforme"], ComparisonTable(positive).rows)
        self.assertIn("Validação positiva", positive)
        after_cli = ios.send_command("show vlan brief")
        self.assertIn("VLAN_SEGURANÇA", after_cli)
        self.assertEqual(ios.saves, 1)

        ios.commands.clear()
        second = submit(positive, "aplicar")
        self.assertIn("Delta vazio", second)
        self.assertEqual(ios.commands, [])
        backups = sorted(Path(temp).iterdir())
        mismatch = submit(second, "validar", "VLAN_VOZ_TESTE")
        self.assertIn("Divergência encontrada", mismatch)
        self.assertIn(["VLAN 20", "VLAN_VOZ", "VLAN_VOZ_TESTE", "VLAN_VOZ", "Divergente"], ComparisonTable(mismatch).rows)
        restored = submit(mismatch, "validar", "VLAN_VOZ")
        self.assertIn("Validação positiva", restored)
        self.assertEqual(ios.send_command("show vlan brief"), after_cli)
        self.assertEqual(ios.commands, [])
        self.assertEqual(ios.saves, 1)
        self.assertEqual(sorted(Path(temp).iterdir()), backups)


class FormInputs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fields = []

    def handle_starttag(self, tag, attrs):
        if tag == "input":
            field = dict(attrs)
            self.fields.append((field["name"], field["value"]))


if __name__ == "__main__":
    unittest.main()
