"""Sessão direta do mediador validada no socket TCP do próprio servidor."""
from contextlib import ExitStack
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import unittest
from unittest.mock import patch

from werkzeug.serving import make_server

from campus import demo, ios
from campus.app import create_app
from campus.bench_session import WindowsBenchSessions
from campus.test_local_session import Quiet


class WindowsBenchTests(unittest.TestCase):
    def test_first_get_and_write_require_broker_origin_and_csrf(self):
        with ExitStack() as runtime:
            folder = Path(runtime.enter_context(tempfile.TemporaryDirectory())) / "windows-fixture"
            runtime.enter_context(patch.dict(os.environ, CAMPUS_FIXTURE_DIR=str(folder)))
            runtime.enter_context(patch.object(ios, "_connect"))
            demo.initialize()
            manager = WindowsBenchSessions(5241)
            app = create_app(fixture=True, bench_sessions=manager)
            server = runtime.enter_context(make_server("127.0.0.1", 0, app, threaded=True, request_handler=Quiet))
            runtime.enter_context(manager.running(server.socket))
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .02})
            thread.start()
            runtime.callback(thread.join)
            runtime.callback(server.shutdown)
            self.assertEqual((folder / ".broker-local-key").stat().st_mode & 0o777, 0o600)

            def call(path, headers, method="GET"):
                conn = HTTPConnection("127.0.0.1", server.server_port, timeout=2)
                try:
                    conn.request(method, path, b'{"source":"running"}' if method == "POST" else None, headers)
                    reply = conn.getresponse()
                    return reply.status, dict(reply.getheaders()), reply.read()
                finally:
                    conn.close()

            origin = "http://127.0.0.1:5241"
            public = {"Host": "127.0.0.1:5241", "X-Atlas-Local-Broker": manager.key}
            for invalid in ({"X-Atlas-Local-Broker": "0" * 64}, {"Host": "127.0.0.1:5240"},
                            {"Origin": "http://127.0.0.1:5240"}, {"Sec-Fetch-Site": "same-site"},
                            {"X-Forwarded-For": "127.0.0.1"}):
                self.assertEqual(call("/api/session", public | invalid)[0], 403)
            self.assertEqual(call("/", {"Host": public["Host"]})[0], 403)
            status, headers, page = call("/", public)
            self.assertEqual(status, 200)
            self.assertNotIn(manager.key.encode(), page)
            self.assertIn("HttpOnly", headers["Set-Cookie"])
            self.assertIn("SameSite=Strict", headers["Set-Cookie"])
            cookie = {"Cookie": headers["Set-Cookie"].split(";", 1)[0]}
            self.assertTrue(json.loads(call("/api/session", public | cookie)[2])["authorized"])
            self.assertEqual(call("/entrar", public)[1]["Location"], "/")

            url = "/api/nodes/access-01/backups"
            form = public | cookie | {"Content-Type": "application/json"}
            token = re.search(rb'name="noc-token" content="([^"]+)"', page)[1].decode()
            guarded = form | {"Origin": origin, "X-NOC-Token": token}
            self.assertEqual(call(url, form | {"Origin": origin}, "POST")[0], 403)
            self.assertEqual(call(url, form | {"X-NOC-Token": token}, "POST")[0], 403)
            self.assertEqual(call(url, guarded, "POST")[0], 201)


if __name__ == "__main__":
    unittest.main()
