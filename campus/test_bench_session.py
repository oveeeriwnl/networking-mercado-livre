"""Sessão da banca em TCP real; o transporte sintético permite detectar chamadas indevidas."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request

from werkzeug.security import generate_password_hash
from werkzeug.serving import make_server

from campus import demo, ios, settings
from campus.app import create_app
from campus.bench_session import BenchSessions, HANDOFF_LIFE, TICKET_LIFE, issue_launcher, write_new
from campus.test_local_session import Browser, Quiet


class BenchSessionTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, CAMPUS_FIXTURE_DIR=str(root / "fixture")))
        self.enterContext(patch.object(ios, "_connect"))
        demo.initialize()
        self.runtime = ExitStack()
        self.addCleanup(self.runtime.close)
        self.boot(0)

    def boot(self, port):
        self.manager = BenchSessions()
        self.app = create_app(fixture=True, bench_sessions=self.manager)
        self.server = self.runtime.enter_context(make_server("127.0.0.1", port, self.app, threaded=True, request_handler=Quiet))
        self.runtime.enter_context(self.manager.running(self.server.socket))
        runner = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .02})
        runner.start()
        self.runtime.callback(runner.join)
        self.runtime.callback(self.server.shutdown)
        self.port = self.server.server_port
        self.browser = Browser(self.port)

    def create_entry(self):
        path = issue_launcher(self.port)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
        data = path.read_text()
        invitation = re.search('name="convite" value="([a-f0-9]{64})"', data)[1]
        self.assertNotIn(invitation, path.name)
        return invitation, path

    def stage(self, invitation, **overrides):
        headers = {"Origin": "null", "Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate",
                   "Content-Type": "application/x-www-form-urlencoded"}
        headers.update(overrides)
        request = Request(self.browser.url + "/banca/receber", data=urlencode({"convite": invitation}).encode(), headers=headers)
        try:
            response = self.browser.http.open(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            content = response.read()
            if response.status == 200:
                self.browser.nonce = re.search(rb'name="noc-token" content="([^"]+)"',content)[1].decode()
                self.assertIn("HttpOnly",response.headers["Set-Cookie"])
                self.assertIn("SameSite=Strict",response.headers["Set-Cookie"])
            return response.status

    def sign_in(self):
        token, path = self.create_entry()
        self.assertEqual(self.stage(token), 200)
        self.assertFalse(path.exists())
        self.assertFalse(self.browser.fetch("/api/session")[1]["authorized"])
        self.assertEqual(self.browser.fetch("/api/banca/entrar", {})[0], 200)
        with self.browser.http.open(self.browser.url) as page:
            self.browser.nonce = re.search(rb'name="noc-token" content="([^"]+)"', page.read())[1].decode()
        return token

    def test_first_backup_without_terminal_cookie_restart_and_same_receipt(self):
        self.assertEqual(self.browser.fetch("/api/nodes/access-01/backups", {"source":"running"})[0], 403)
        invite = self.sign_in()
        self.assertEqual(self.stage(invite), 403)
        self.assertEqual(self.browser.fetch("/api/banca/entrar", {})[0], 403)
        code, reply = self.browser.fetch("/api/nodes/access-01/backups", {"source":"running"})
        self.assertEqual(code, 201)
        old = self.browser
        port = self.port
        unspent, _ = self.create_entry()
        self.runtime.close()
        self.boot(port)
        self.assertFalse(old.fetch("/api/session")[1]["authorized"])
        self.assertEqual(self.stage(unspent), 403)
        self.sign_in()
        status, listing = self.browser.fetch("/api/nodes/access-01/backups")
        self.assertEqual(status, 200)
        self.assertEqual(listing["backups"][0]["id"], reply["backup"]["id"])
        self.assertEqual(listing["backups"][0]["sha256"], reply["backup"]["sha256"])

    def test_other_origin_proxy_wrong_host_csrf_and_external_peer_rejected_without_io(self):
        with patch.object(ios, "read") as transport:
            invite, _ = self.create_entry()
            for header in ({"Origin":"https://externo.invalid"}, {"Sec-Fetch-Dest":"iframe"},
                           {"X-Forwarded-For":"127.0.0.1"}, {"Host":f"localhost:{self.port}"}):
                self.assertEqual(self.stage(invite, **header), 403)
            self.assertEqual(self.stage(invite), 200)
            for header in ({"Origin":"null"}, {"Origin":"https://externo.invalid"}, {"X-NOC-Token":"errado"},
                           {"Sec-Fetch-Site":"cross-site"}, {"Host":f"localhost:{self.port+1}"}):
                self.assertEqual(self.browser.fetch("/api/banca/entrar", {}, **header)[0], 403)
            self.assertEqual(self.browser.fetch("/api/banca/entrar", {})[0], 200)
            # A origem e o peer são revalidados após o login.
            for header in ({"Origin":"https://externo.invalid"}, {"Forwarded":"for=localhost"}):
                self.assertEqual(self.browser.fetch("/api/nodes/access-01/read", {}, **header)[0], 403)
            with self.app.test_client() as client:
                for peer in ("198.51.100.9", "127.0.0.1"):
                    self.assertEqual(client.post("/api/nodes/access-01/read", base_url=self.browser.url, json={},
                        environ_overrides={"REMOTE_ADDR":peer}).status_code, 403)
            with socket.socket() as broad:
                broad.bind(("0.0.0.0",0))
                with self.assertRaises(settings.SetupError):
                    BenchSessions().bind(broad)
            transport.assert_not_called()

    def test_expiry_of_ticket_handshake_and_session(self):
        invite, _ = self.create_entry()
        with patch("campus.bench_session.time.monotonic",return_value=time.monotonic()+TICKET_LIFE+1):
            self.assertEqual(self.stage(invite), 403)
        invite, _ = self.create_entry()
        self.assertEqual(self.stage(invite), 200)
        with patch("campus.bench_session.time.monotonic",return_value=time.monotonic()+HANDOFF_LIFE+1):
            self.assertEqual(self.browser.fetch("/api/banca/entrar", {})[0], 403)
        self.sign_in()
        with patch("campus.bench_session.time.time",return_value=time.time()+9*3600):
            self.assertFalse(self.browser.fetch("/api/session")[1]["authorized"])

    def test_direct_visit_guides_to_shortcut_without_logging_in(self):
        with self.browser.http.open(self.browser.url) as page:
            self.assertTrue(page.url.endswith("/entrar"))
            body = page.read().decode()
            self.assertIn("Abrir Atlas Banca", body)
            self.assertNotIn('type="password"', body)
            self.assertIn('data-entry="login"', body)
        self.assertEqual(self.browser.fetch("/api/banca/entrar", {})[0], 403)
        self.assertFalse(self.browser.fetch("/api/session")[1]["authorized"])
        self.sign_in()
        with self.browser.http.open(self.browser.url + "/entrar") as page:
            self.assertEqual(page.url, self.browser.url + "/")

    def test_optional_application_login_and_no_operator_code(self):
        self.assertEqual(self.browser.fetch("/api/unlock", {"code":"invalido"})[0],403)
        self.assertEqual(self.browser.fetch("/api/session/pair", {})[0],403)
        secret = os.urandom(24).hex()
        self.assertEqual(self.browser.fetch("/api/banca/entrar", {"senha":secret})[0],403)
        write_new(settings.state_dir() / ".banca-senha",generate_password_hash(secret))
        with self.browser.http.open(self.browser.url + "/entrar") as page:
            body = page.read().decode()
            self.assertIn('<details><summary>Entrar com a senha', body)
            self.assertIn('type="password"', body)
        self.assertEqual(self.browser.fetch("/api/banca/entrar", {"senha":secret})[0],200)
        self.assertTrue(self.browser.fetch("/api/session")[1]["authorized"])
