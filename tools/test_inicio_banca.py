"""Teste do preparo e do início opcional. O teste systemd real usa somente porta/estado temporários."""
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools.inicio_banca import LaunchError, active_env, execute, listeners, runtime_env, unit_info


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class StartupTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())) / "privado"
        self.root = root
        self.enterContext(patch.dict(os.environ, CAMPUS_STATE_DIR=str(root)))
        self.port = free_port()
        self.unit = f"atlas-galpao-banca-{self.port}.service"

    def test_only_references_and_expected_settings_are_persisted(self):
        with patch("tools.inicio_banca.unit_info", return_value={"LoadState":"not-found"}), patch.dict(os.environ, TEST_SECRET="nao-persistir"):
            execute("preparar", self.port)
            execute("conferir", self.port)
            path = self.root / f".banca-inicio-{self.port}.json"
            self.assertNotIn("nao-persistir", path.read_text())
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            original = path.read_text()
            with patch.dict(os.environ, CAMPUS_LINUX_RUNTIME="gns3"):
                with self.assertRaises(LaunchError):
                    execute("preparar", self.port)
            self.assertEqual(path.read_text(), original)

    def test_visitor_opt_in_is_explicit_and_persisted_in_prepared_profile(self):
        self.assertNotIn("CAMPUS_VISITA_LOCAL", runtime_env({}))
        self.assertEqual(runtime_env({"CAMPUS_VISITA_LOCAL": "0"})["CAMPUS_VISITA_LOCAL"], "0")
        with self.assertRaises(LaunchError):
            runtime_env({"CAMPUS_VISITA_LOCAL": "sim"})
        with patch("tools.inicio_banca.unit_info", return_value={"LoadState":"not-found"}):
            with patch.dict(os.environ, CAMPUS_VISITA_LOCAL="1"):
                execute("preparar", self.port)
            execute("conferir", self.port)
        saved = json.loads((self.root / f".banca-inicio-{self.port}.json").read_text())
        self.assertEqual(saved["env"]["CAMPUS_VISITA_LOCAL"], "1")

    def test_visit_start_reuses_registered_references_without_overwriting_them(self):
        opts = {"local_visit": True}
        with patch("tools.inicio_banca.unit_info", return_value={"LoadState":"not-found"}):
            with patch.dict(os.environ, CAMPUS_LINUX_RUNTIME="gns3"):
                execute("preparar", self.port, **opts)
            path = self.root / f".banca-inicio-{self.port}.json"
            original = path.read_bytes()
            execute("preparar", self.port, **opts)
            execute("conferir", self.port, **opts)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(json.loads(original)["env"]["CAMPUS_LINUX_RUNTIME"], "gns3")

    def test_operator_profile_and_foreign_port_are_preserved_by_visit_start(self):
        with patch("tools.inicio_banca.unit_info", return_value={"LoadState":"not-found"}):
            execute("preparar", self.port)
            path = self.root / f".banca-inicio-{self.port}.json"
            original = path.read_bytes()
            for action in ("preparar", "conferir", "garantir"):
                with self.assertRaises(LaunchError):
                    execute(action, self.port, local_visit=True)
            self.assertEqual(path.read_bytes(), original)
            with socket.socket() as other:
                other.bind(("127.0.0.1", 0))
                other.listen()
                foreign_port = other.getsockname()[1]
                with self.assertRaises(LaunchError):
                    execute("preparar", foreign_port, local_visit=True)
                self.assertFalse((self.root / f".banca-inicio-{foreign_port}.json").exists())
                self.assertTrue(listeners(foreign_port))

    def test_another_listener_keeps_its_port_and_unit_is_never_started(self):
        with patch("tools.inicio_banca.unit_info", return_value={"LoadState":"not-found"}):
            execute("preparar", self.port)
            with socket.socket() as sock, patch("tools.inicio_banca.subprocess.run") as runner:
                sock.bind(("127.0.0.1", self.port))
                sock.listen(1)
                with self.assertRaises(LaunchError):
                    execute("garantir", self.port)
                self.assertTrue(listeners(self.port))
                runner.assert_not_called()

    @unittest.skipUnless(os.getenv("ATLAS_TESTE_SYSTEMD") == "1", "requer systemd de usuário isolado no Linux")
    def test_cold_warm_restart_and_profile_mismatch(self):
        if unit_info(self.unit)["LoadState"] != "not-found" or listeners(self.port):
            self.skipTest("nome de unidade ou porta já em uso")
        execute("preparar", self.port)
        expected = runtime_env(os.environ)
        def stop_owned():
            info = unit_info(self.unit)
            if info["LoadState"] != "not-found":
                self.assertEqual(active_env(self.port, self.root, info, listeners(self.port)), expected)
                subprocess.run(["systemctl", "--user", "stop", self.unit], check=True, timeout=10)
        self.addCleanup(stop_owned)
        execute("garantir", self.port)
        pid = unit_info(self.unit)["MainPID"]
        execute("garantir", self.port)
        self.assertEqual(unit_info(self.unit)["MainPID"], pid)
        with patch.dict(os.environ, CAMPUS_LINUX_RUNTIME="diferente"):
            with self.assertRaises(LaunchError):
                execute("preparar", self.port)
        stop_owned()
        execute("garantir", self.port)
        self.assertNotEqual(unit_info(self.unit)["MainPID"], pid)
