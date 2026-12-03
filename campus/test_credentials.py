"""Cadastro de autenticação em um diretório de teste, sem sockets."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from campus import demo, ios, settings


class CredentialProfiles(unittest.TestCase):
    def setUp(self):
        self.scratch = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.scratch / "estado"
        self.enterContext(patch.dict(os.environ, CAMPUS_FIXTURE_DIR=str(self.root)))
        self.enterContext(patch.object(ios, "_connect"))
        demo.initialize()
        self.node = settings.scenario(fixture=True)["nodes"][1]
        self.path = self.root / "targets.json"
        self.entries = json.loads(self.path.read_text())
        self.entry = self.entries[self.node["id"]]

    def target(self):
        self.path.write_text(json.dumps(self.entries))
        return settings.target(self.node, fixture=True)

    def test_new_fixture_has_distinct_profiles_and_keeps_old_references(self):
        paths = [Path(item["password_file"]) for item in self.entries.values()]
        self.assertEqual(len(set(paths)), 4)
        self.assertEqual(len({p.read_bytes() for p in paths}), 4)
        self.assertTrue(all(p.stat().st_mode & 0o777 == 0o600 for p in paths))
        original = self.target()
        old = self.root / "fixture-password"
        paths[1].rename(old)
        self.entry["password_file"] = str(old)
        self.target()
        previous = self.path.read_bytes()
        demo.initialize()
        self.assertEqual(self.path.read_bytes(), previous)
        restored = self.target()
        self.assertTrue(restored["password"] == original["password"])
        self.assertEqual(restored["known_hosts"], original["known_hosts"])

    def test_refuses_substitution_of_target_or_transport(self):
        for changes in ({"id": "fora"}, {"ip": "127.0.0.1"}, {"role": "router"}, {"port": 2222}):
            with self.subTest(field=list(changes)[0]), self.assertRaises(settings.SetupError):
                settings.target({**self.node, **changes}, fixture=True)
        self.entry["host"] = self.node["ip"]
        with self.assertRaises(settings.SetupError):
            self.target()

    def test_reference_stays_under_private_state_and_on_regular_single_link_files(self):
        file = Path(self.entry["password_file"])
        folder = self.root/"inseguro"
        folder.mkdir(mode=0o700)
        local = folder/"senha"
        local.touch(mode=0o600)
        local.write_text("valor-de-teste")
        folder.chmod(0o755)
        peer = self.root/"copia-vinculada"
        os.link(local, peer)
        aliased = self.root/"atalho-diretorio"
        aliased.symlink_to(folder, target_is_directory=True)
        alias = self.root/"atalho-arquivo"
        alias.symlink_to(file)
        outside = self.scratch/"fora"
        outside.touch(mode=0o600)
        for path in (outside, alias, aliased/"senha", local, peer, self.path, self.root/"operator-code"):
            with self.subTest(kind=path.name), self.assertRaises(settings.SetupError):
                self.entry["password_file"] = str(path)
                self.target()
        self.entry["password_file"] = str(file)
        file.chmod(0o640)
        with self.assertRaises(settings.SetupError):
            self.target()
        file.chmod(0o600)
        self.root.chmod(0o750)
        with self.assertRaises(settings.SetupError):
            self.target()

    def test_refuses_wrong_file_owner(self):
        file = Path(self.entry["password_file"])
        fstat = os.fstat
        def foreign(fd):
            info = fstat(fd)
            if info.st_ino != file.stat().st_ino:
                return info
            fields = list(info)
            fields[4] = info.st_uid + 1
            return os.stat_result(fields)
        with patch.object(os, "fstat", side_effect=foreign), self.assertRaises(settings.SetupError):
            self.target()

    def test_pin_for_wrong_ip_blocks_secret_lookup(self):
        pin = self.root / "soto-outro-endereco"
        line = Path(self.entry["known_hosts"]).read_text().splitlines()[0]
        pin.touch(mode=0o600)
        pin.write_text("127.0.0.9 " + line.split(" ",1)[1] + "\n")
        self.entry["known_hosts"] = str(pin)
        with patch.object(settings, "private_text", wraps=settings.private_text) as read:
            with self.assertRaisesRegex(settings.SetupError, "endpoint"):
                self.target()
        self.assertFalse(any(str(item.args[0]) == self.entry["password_file"] for item in read.call_args_list))

    def test_enable_secret_is_optional_and_confined(self):
        with_file = self.root / "enable"
        with_file.touch(mode=0o600)
        with_file.write_text("apenas-local\n")
        self.entry["secret_file"] = str(with_file)
        self.assertTrue(bool(self.target()["secret"]))
        with_file.chmod(0o644)
        with self.assertRaises(settings.SetupError):
            self.target()


if __name__ == "__main__":
    unittest.main()
