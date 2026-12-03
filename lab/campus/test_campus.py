"""Regressões offline do cenário. Executar na raiz com python -m unittest lab.campus.test_campus."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from lab.campus import campus


class CampusLab(unittest.TestCase):
    def test_template_has_only_four_cisco_nodes_and_six_data_endpoints(self):
        s = campus.read()
        topo = campus.topology(s,{"router":"${CAMPUS_IOL_L3}","switch":"${CAMPUS_IOL_L2}"})
        self.assertEqual(topo,json.loads((campus.HERE/"campus.clab.yml").read_text()))
        links = [end for l in topo["topology"]["links"] for end in l["endpoints"]]
        self.assertEqual(len(set(links)), 6)
        self.assertTrue(all(not e.endswith("Ethernet0/0") for e in links))
        self.assertEqual({n["kind"] for n in topo["topology"]["nodes"].values()}, {"cisco_iol"})

    def test_router_switch_boot_and_independent_routes(self):
        s = campus.read()
        for n in s["nodes"]:
            with self.subTest(node=n["id"]):
                cfg = campus.bootstrap(s,n["id"],"MARCADOR").splitlines()
                self.assertIn("hostname "+n["name"], cfg)
                self.assertIn(" ip access-group CAMPUS-MGMT4 in",cfg)
                self.assertIn(" ipv6 traffic-filter CAMPUS-MGMT6 out",cfg)
                self.assertIn(" vrf forwarding clab-mgmt", cfg)
                self.assertIn(f" ip address {n['ip']} 255.255.255.240",cfg)
                self.assertFalse({"vlan 10","vlan 20","vlan 50"}.intersection(cfg))
                if n["id"] == "r1":
                    self.assertIn("interface Loopback0", cfg)
                    self.assertIn(" encapsulation dot1Q 901", cfg)
                    self.assertFalse(any("switchport" in line for line in cfg))
                else:
                    self.assertIn("vlan 901", cfg)
                    self.assertIn(" no switchport", cfg)
                    self.assertIn("ip route 10.247.255.1 255.255.255.255 10.247.1.4",cfg)

    def test_config_follows_port_mapping_and_blocks_management_links(self):
        s = campus.read()
        s["links"][0]["b_port"] = "Ethernet1/0"
        self.assertIn("interface Ethernet1/0", campus.bootstrap(s,"access-01","X"))
        s["links"][0]["b_port"] = "Ethernet0/0"
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            (base/"scenario.json").write_text(json.dumps(s))
            with mock.patch.object(campus,"HERE",base), self.assertRaisesRegex(ValueError,"gerência"):
                campus.read()

    def test_gns3_render_profiles_offline(self):
        for profile, prefix in (("iou", "Ethernet"), ("iosv", "GigabitEthernet")):
            with self.subTest(profile=profile), mock.patch.dict(os.environ, {
                "CAMPUS_GNS3_PROFILE": profile, "CAMPUS_GNS3_MGMT": "192.168.245.16/28",
                "CAMPUS_GNS3_SWITCH_PORTS": ",".join(prefix + "1/" + str(i) for i in range(4)),
                "CAMPUS_GNS3_ROUTER_PORTS": prefix + "0/2," + prefix + "0/3",
                "CAMPUS_GNS3_TRUNK": "fixed",
            }):
                cfg = campus.read()
                self.assertEqual(cfg["mgmt"]["app_ip"], "192.168.245.17")
                for i, n in enumerate(cfg["nodes"], 18):
                    self.assertEqual(n["ip"], "192.168.245." + str(i))
                    lines = campus.bootstrap(cfg, n["id"], "EXEMPLO").splitlines()
                    self.assertIn(" ip vrf forwarding CAMPUS-MGMT", lines)
                    self.assertIn(" ip address " + n["ip"] + " 255.255.255.240", lines)
                    self.assertEqual(lines.count(" access-class CAMPUS-VTY in vrf-also"), 2)
                    self.assertFalse(set(lines) & {"vlan 10", "vlan 20", "vlan 50", " switchport trunk encapsulation dot1q"})
                    if n["role"] == "router":
                        self.assertIn("interface " + prefix + "0/3.901", lines)
                        self.assertIn("interface Loopback0", lines)
                        self.assertNotIn("interface Vlan99", lines)
                    else:
                        self.assertIn("interface " + prefix + "1/0", lines)
                        self.assertIn("interface Vlan99", lines)
                    if n["role"] == "core":
                        self.assertIn("interface " + prefix + "1/3", lines)
                self.assertNotEqual(campus.read(gns3_enabled=False)["nodes"][0]["ip"], cfg["nodes"][0]["ip"])

    def test_gns3_input_errors_and_single_switch(self):
        with mock.patch.dict(os.environ, {"CAMPUS_GNS3_PROFILE": "iou"}):
            for bad in ("203.0.113.0/28", "224.0.0.0/28", "127.0.0.0/28", "10.247.1.0/29", "10.8.0.0/30"):
                with self.subTest(bad=bad), mock.patch.dict(os.environ, CAMPUS_GNS3_MGMT=bad), self.assertRaises(ValueError):
                    campus.read()
            with mock.patch.dict(os.environ, CAMPUS_GNS3_ROUTER_PORTS="Ethernet0/0,Ethernet0/0"), self.assertRaises(ValueError):
                campus.read()
        command = [sys.executable, "-B", str(campus.HERE/"gns3.py")]
        for profile, port in (("iou", "Ethernet1/1"), ("iosv", "GigabitEthernet2/1")):
            ret = subprocess.run([*command, "--profile", profile, "--interface", port,
                                  "--mgmt", "10.82.90.65/27"], capture_output=True, check=True, text=True)
            self.assertIn("interface " + port + "\n", ret.stdout)
            self.assertIn(" ip address 10.82.90.65 255.255.255.224", ret.stdout)
            self.assertNotIn("@@", ret.stdout)
            self.assertNotIn("vlan 20\n", ret.stdout)
        invalid = subprocess.run([*command, "--profile", "iosv", "--interface", "GigabitEthernet0/0\nend",
                                  "--mgmt", "10.82.90.65/27"], capture_output=True)
        self.assertNotEqual(invalid.returncode, 0)
        self.assertEqual(invalid.stdout, b"")

    @unittest.skipUnless(sys.platform.startswith("linux"), "requer OpenSSL e utilitários Linux")
    def test_private_console_inputs_per_node_and_two_pins(self):
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)/"campus"
            env={**os.environ, "CAMPUS_STATE_DIR":str(state)}
            cmd=[sys.executable,"-B",str(campus.HERE/"campus.py")]
            subprocess.run([*cmd,"console-inputs"],env=env,capture_output=True,check=True)
            private_files=list((state/"console").glob("*.password"))
            self.assertEqual(len({p.read_bytes() for p in private_files}),4)
            self.assertTrue(all(p.stat().st_mode & 0o777 == 0o600 for p in private_files))
            def sample_key_data():
                key=subprocess.run(["openssl","genpkey","-algorithm","RSA","-pkeyopt","rsa_keygen_bits:2048"],capture_output=True,check=True).stdout
                return subprocess.run(["openssl","pkey","-pubout","-outform","DER"],input=key,capture_output=True,check=True).stdout.hex()
            first,second=sample_key_data(),sample_key_data()
            def register(node,serial,der):
                return subprocess.run([*cmd,"enroll",node,"--console"],input=serial+"\n"+der+"\n",text=True,env=env,capture_output=True)
            self.assertEqual(register("core-01","SYN-001",first).returncode,0)
            self.assertEqual(register("r1","SYN-004",second).returncode,0)
            manifest=state/"targets.json"
            before=manifest.read_bytes()
            self.assertNotEqual(register("core-01","SYN-001",second).returncode,0)
            self.assertEqual(before,manifest.read_bytes())
            self.assertEqual(manifest.stat().st_mode & 0o777,0o600)
            targets=json.loads(before)
            self.assertEqual(set(targets),{"core-01","r1"})
            self.assertTrue((state/"core-01.known_hosts").read_text().startswith("172.31.247.2 ssh-rsa "))
            self.assertEqual(targets["r1"]["expected_serial"],"SYN-004")


if __name__=="__main__":
    unittest.main()
