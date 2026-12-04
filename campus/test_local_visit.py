"""Visita direta ao desenho público em TCP local, sem acesso à matrícula da banca."""
import os
from pathlib import Path
import secrets
import tempfile
import threading
import unittest
from unittest.mock import patch

from werkzeug.security import generate_password_hash
from werkzeug.serving import make_server

from campus import settings
from campus.app import create_app
from campus.bench_session import BenchSessions, write_new
from campus.test_local_session import Browser, Quiet


class LocalVisitTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CAMPUS_", "NOC_"))}
        self.enterContext(patch.dict(os.environ, {**env, "CAMPUS_STATE_DIR": str(root)}, clear=True))
        self.manager = BenchSessions()
        app = create_app(integrated=True, bench_sessions=self.manager, local_visit=True)
        server = self.enterContext(make_server("127.0.0.1", 0, app, threaded=True, request_handler=Quiet))
        self.enterContext(self.manager.running(server.socket))
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .02})
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.browser = Browser(server.server_port)
        self.root = root

    def test_guest_projection_and_no_private_access(self):
        b = self.browser
        with b.http.open(b.url) as page:
            self.assertEqual(page.status, 200)
            self.assertIn('data-access="visitante"', page.read().decode())
        with b.http.open(b.url + "/entrar") as page:
            self.assertIn('data-access="visitante"', page.read().decode())
        with patch("campus.app.catalog.load") as listing, patch("campus.app.settings.ios_registration") as registration:
            status, design = b.fetch("/api/scenario")
            self.assertEqual(status, 200)
            self.assertEqual(design["mode"], "visita")
            self.assertEqual({n["id"] for n in design["nodes"]}, {"core-01","access-01","access-02","r1"})
            self.assertEqual(len(design["links"]), 3)
            for node in design["nodes"]:
                self.assertEqual(set(node), {"id","name","role","platform","ip","site","profile"})
            self.assertEqual(set(design["sites"][0]), {"id","name"})
            self.assertEqual(set(design["links"][0]), {"a","b","a_port","b_port"})
            self.assertNotIn("catalog", design)
            listing.assert_not_called()
            registration.assert_not_called()
        private = "/api/nodes/core-01"
        for path in (private, private+"/backups"):
            self.assertEqual(b.fetch(path)[0], 403)
        for path in ["/read","/running","/console","/preview","/validate","/apply","/backups","/interface-detail",
                     "/backups/invalid/download"]:
            self.assertEqual(b.fetch(private+path, {})[0], 403)
        self.assertEqual(b.fetch("/api/scenario", Origin="https://externo.invalid")[0], 403)
        self.assertEqual(b.fetch("/api/scenario", **{"X-Forwarded-For":"127.0.0.1"})[0], 403)
        self.assertFalse(b.fetch("/api/session")[1]["authorized"])

    def test_deliberate_operator_login_and_explicit_profile(self):
        b = self.browser
        password = secrets.token_urlsafe(24)
        write_new(self.root / ".banca-senha", generate_password_hash(password))
        with b.http.open(b.url + "/banca/operador") as page:
            self.assertIn('type="password"',page.read().decode())
        self.assertFalse(b.fetch("/api/session")[1]["authorized"])
        self.assertEqual(b.fetch("/api/banca/entrar", {"senha":password})[0], 200)
        self.assertTrue(b.fetch("/api/session")[1]["authorized"])
        with b.http.open(b.url) as page:
            self.assertIn('data-access="operador"',page.read().decode())
        self.assertEqual(b.fetch("/api/scenario")[1]["mode"],"integrado")
        for kwargs in ({}, {"fixture": True, "bench_sessions": self.manager}, {"integrated": True}):
            with self.assertRaises(settings.SetupError):
                create_app(local_visit=True, **kwargs)
