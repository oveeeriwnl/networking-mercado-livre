"""Fronteira do pareamento da demonstração em TCP real e filesystem privado."""
from http.cookiejar import CookieJar
import json
import os
from pathlib import Path
import re
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPCookieProcessor, ProxyHandler, Request

from flask import request
from werkzeug.serving import make_server, WSGIRequestHandler
from campus import demo, ios, settings
from campus.app import create_app
from campus.local_session import approve, LocalSessions, PENDING_SECONDS, SESSION_SECONDS


class Quiet(WSGIRequestHandler):
    def log_request(self, *args):
        pass


class Browser:
    def __init__(self, port):
        self.url = f"http://127.0.0.1:{port}"
        self.http = build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))
        with self.http.open(self.url, timeout=5) as page:
            self.nonce = re.search(rb'name="noc-token" content="([^"]+)"', page.read())[1].decode()

    def fetch(self, path, body=None, **overrides):
        headers = {"X-NOC-Token": self.nonce, "Origin": self.url,
                   "Content-Type": "application/json", "Sec-Fetch-Site": "same-origin"}
        headers.update(overrides)
        req = Request(self.url + path, headers=headers, data=None if body is None else json.dumps(body).encode())
        try:
            result = self.http.open(req, timeout=8)
        except HTTPError as error:
            result = error
        with result:
            return result.status, json.load(result)


class LocalSessionTests(unittest.TestCase):
    def setUp(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, CAMPUS_FIXTURE_DIR=str(temp / "fixture")))
        self.enterContext(patch.object(ios, "_connect"))
        demo.initialize()
        self.local = LocalSessions()
        self.app = create_app(fixture=True, local_sessions=self.local)
        self.server = make_server("127.0.0.1", 0, self.app, threaded=True, request_handler=Quiet)
        self.local.bind(self.server.socket)
        self.server.timeout = .1
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval":.02})
        self.thread.start()
        self.addCleanup(self.stop)
        self.a = Browser(self.server.server_port)
        self.b = Browser(self.server.server_port)

    def stop(self):
        self.server.shutdown()
        self.thread.join(5)
        self.server.server_close()

    def begin(self, browser):
        status, payload = browser.fetch("/api/session/pair", {})
        self.assertEqual(status, 200)
        self.assertRegex(payload["reference"], r"^[0-9A-F]{4}-[0-9A-F]{6}$")
        return payload["reference"]

    def test_approval_is_local_single_session_no_public_confirmation_endpoint(self):
        self.assertEqual(self.a.fetch("/api/session")[1]["mode"], "local")
        ref = self.begin(self.a)
        self.assertEqual(ref, self.begin(self.a))
        self.assertEqual((self.local.directory / (ref + ".pedido")).stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.local.directory.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.b.fetch("/api/session/pair", {"reference": ref})[0], 400)
        self.assertEqual(self.a.fetch("/api/unlock", {"code":ref})[0], 403)
        self.assertEqual(self.a.fetch("/api/nodes/access-01/backups", {"source":"running"})[0], 403)
        self.assertTrue(approve(ref))
        self.assertFalse(self.b.fetch("/api/session")[1]["authorized"])
        self.assertTrue(self.a.fetch("/api/session")[1]["authorized"])
        self.assertEqual(self.a.fetch("/api/nodes/access-01/backups", {"source":"running"})[0], 201)
        with self.assertRaises(settings.SetupError):
            approve(ref)
        with patch("campus.local_session.time.monotonic", return_value=10**12 + SESSION_SECONDS):
            self.assertFalse(self.a.fetch("/api/session")[1]["authorized"])

    def test_stale_request_and_interactive_default_cancel(self):
        first = self.begin(self.a)
        self.begin(self.b)
        with patch("os.isatty", return_value=True), patch("builtins.input") as prompt:
            with self.assertRaises(settings.SetupError):
                approve()
            prompt.assert_not_called()
        self.assertTrue(approve(first))
        self.a.fetch("/api/session")
        with patch("os.isatty", return_value=True), patch("builtins.input", return_value=""):
            self.assertFalse(approve())
        with patch("os.isatty", return_value=True), patch("builtins.input", return_value="s"):
            self.assertTrue(approve())
        self.assertTrue(self.b.fetch("/api/session")[1]["authorized"])
        fresh = Browser(self.server.server_port)
        self.begin(fresh)
        with patch("campus.local_session.time.monotonic", return_value=10**12 + PENDING_SECONDS):
            self.assertFalse(fresh.fetch("/api/session")[1]["authorized"])
        self.assertFalse(list(self.local.directory.glob("*.pedido")))

    def test_no_local_grant_with_forwarded_origin_or_transport_mismatch(self):
        for headers in [{"Via":"relay"}, {"Forwarded":"for=127.0.0.1"}, {"X-Real-IP":"127.0.0.1"},
                        {"X-Forwarded-For":"127.0.0.1"}, {"Origin":"https://example.invalid"},
                        {"Origin":"null"}, {"Origin":""}, {"Sec-Fetch-Site":"cross-site"},
                        {"X-NOC-Token":"incorreto"}]:
            with self.subTest(headers=tuple(headers)):
                self.assertEqual(self.a.fetch("/api/session/pair", {}, **headers)[0], 403)
        self.assertTrue(approve(self.begin(self.a)))
        for headers in [{"Via":"proxy"}, {"Origin":"https://example.invalid"}, {"Origin":""}]:
            self.assertEqual(self.a.fetch("/api/nodes/access-01/running", {}, **headers)[0], 403)
        with patch.object(ios, "_connect") as transport:
            self.assertEqual(self.a.fetch("/api/session")[1]["mode"], "code")
            self.assertEqual(self.a.fetch("/api/nodes/access-01/running", {})[0], 403)
            with self.assertRaises(settings.SetupError):
                create_app(fixture=True, local_sessions=self.local)
            transport.assert_not_called()
        with self.assertRaises(settings.SetupError):
            create_app(local_sessions=self.local)

    def test_wsgi_headers_and_forged_address_cannot_assert_socket(self):
        with self.app.test_request_context("/", base_url=self.a.url,
                environ_overrides={"REMOTE_ADDR":"127.0.0.1","werkzeug.socket":"127.0.0.1"}):
            self.assertFalse(self.local.direct(request))
        with socket.socket() as other:
            other.bind(("127.0.0.1",0))
            other.listen(1)
            with self.app.test_request_context("/", base_url=self.a.url,
                    environ_overrides={"REMOTE_ADDR":"127.0.0.1","werkzeug.socket":other}):
                self.assertFalse(self.local.direct(request))
        with socket.socket() as broad:
            broad.bind(("0.0.0.0",0))
            # Bind sem listen não recebe tráfego. A configuração ampla já é recusada.
            with self.assertRaises(settings.SetupError):
                LocalSessions().bind(broad)
