"""Ensaios de regressão. O teste de rollback do kernel exige unshare --net --uts."""
import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import dataplane
import lab
import server


class Safety(unittest.TestCase):
    def test_audit_includes_only_rpc_metadata(self):
        device = mock.Mock(serial="ML-LNX-001")
        op = server.ET.Element(server.N("edit-config"), {"private": "omit-this-attribute"})
        server.ET.SubElement(server.ET.SubElement(op, server.N("target")), server.N("running"))
        server.ET.SubElement(op, server.N("config")).text = "omit-this-content"
        unknown = server.ET.Element("{urn:arbitrary}omit-this-name")
        with self.assertLogs(server.AUDIT, level="INFO") as logs:
            server.audit_rpc(device, 12, op, "ok")
            server.audit_rpc(device, 12, unknown, "operation-not-supported")
        first, second = [json.loads(record.getMessage()) for record in logs.records]
        self.assertEqual(first["target"], "running")
        self.assertEqual(first["rpc"], "edit-config")
        self.assertEqual(first["session_id"], 12)
        self.assertEqual(first["serial"], device.serial)
        self.assertEqual(second["rpc"], "unknown")
        self.assertNotIn("omit-this", str(logs.output))

    def test_netconf_user_is_key_bound(self):
        key = object()
        policy = server.TransportPolicy(key, "lab-test")
        self.assertEqual(policy.get_allowed_auths("lab-test"), "publickey")
        self.assertEqual(policy.check_auth_publickey("lab-test", key), server.paramiko.AUTH_SUCCESSFUL)
        self.assertEqual(policy.check_auth_publickey("other", key), server.paramiko.AUTH_FAILED)
        self.assertEqual(policy.check_auth_publickey("lab-test", object()), server.paramiko.AUTH_FAILED)
        self.assertFalse(policy.check_channel_subsystem_request(None, "shell"))

    def test_state_unknown_dormant_down(self):
        for kernel, expected in (("UP","up"), ("DOWN","down"), ("LOWERLAYERDOWN","down"),
                                 ("UNKNOWN","unknown"), ("DORMANT","dormant"), ("TESTING","unknown")):
            row = {"ifindex": 2, "operstate": kernel, "stats64": {"tx":{"packets":1},"rx":{"packets":2}}}
            with self.subTest(kernel=kernel), mock.patch.object(dataplane, "links", return_value={p:row for p in dataplane.PORTS}), mock.patch.object(dataplane, "run", side_effect=["mlnc-s1", "[]"]):
                self.assertEqual(dataplane.observed_state()["swp1"]["oper-status"], expected)

    def test_old_boot_only_archives_private_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            owner = path / "resources.json"
            owner.write_text(json.dumps({"boot_id":"old-boot","pids":{},"namespaces":{}}))
            with mock.patch.object(lab, "ROOT", path), mock.patch.object(lab, "OWNER", owner), mock.patch.object(lab, "command") as cmd:
                self.assertTrue(lab.stale_record())
                lab.retire_record()
                cmd.assert_not_called()
            self.assertFalse(owner.exists())
            self.assertEqual(len(list(path.glob("resources.stale.*"))), 1)

    def test_refuse_teardown_with_reused_namespace(self):
        own = {"pids":{},"namespaces":{"mlnc-s1":1234}}
        with mock.patch.object(lab, "current_netns_inode", return_value=5678), mock.patch.object(lab, "command") as cmd:
            with self.assertRaises(ValueError):
                lab.down(own)
            cmd.assert_not_called()

    def test_kernel_rollback_after_timeout(self):
        if any(os.stat(f"/proc/self/ns/{n}").st_ino == os.stat(f"/proc/1/ns/{n}").st_ino for n in ("net","uts")):
            self.skipTest("rode em novos namespaces de rede e UTS")
        if set(dataplane.links()) - {"lo", "ip_vti0"}:
            self.skipTest("namespace de teste deve conter apenas interfaces automáticas do kernel")
        run = dataplane.run
        run("ip","link","add","br0","type","bridge","vlan_filtering","1","vlan_default_pvid","0")
        for p in dataplane.PORTS:
            run("ip","link","add",p,"type","dummy")
            run("ip","link","set",p,"master","br0")
        with tempfile.TemporaryDirectory() as tmp:
            device = server.Device("s1", Path(tmp))
            original = dataplane.read_config()
            target = copy.deepcopy(original)
            target["vlans"]["20"] = "VLAN_VOZ"
            actual = subprocess.run
            def timeout(args, **kwargs):
                if args == ("ip","link","set","dev","mlv20","alias","VLAN_VOZ"):
                    raise subprocess.TimeoutExpired("ip",8)
                return actual(args, **kwargs)
            with mock.patch.object(dataplane.subprocess, "run", side_effect=timeout):
                with self.assertRaises(server.RpcError) as failure:
                    device.change(original, target)
            self.assertEqual(failure.exception.tag,"operation-failed")
            self.assertEqual(dataplane.read_config(), original)
            self.assertEqual(device.saved(), original)
            self.assertNotIn("mlv20", dataplane.links())
            self.assertNotIn(20, dataplane.memberships().get("br0", {}))


if __name__ == "__main__":
    unittest.main()
