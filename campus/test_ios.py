"""Regressões do driver e sua CLI sintética. Nenhum socket ou equipamento é utilizado."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from paramiko import ECDSAKey, HostKeys

from campus import demo_device, ios, settings


REAL_CONNECT = ios._connect


REQUEST = {"hostname":"SWITCH-AUTOMATIZADO",
           "vlans":[{"id":10,"name":"VLAN_DADOS"}, {"id":20,"name":"VLAN_VOZ"},
                    {"id":50,"name":"VLAN_SEGURANÇA"}]}


class IOSDriverTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        known = self.folder/"known_hosts"
        keys = HostKeys()
        self.targets = {}
        for node in json.loads(demo_device.SCENARIO.read_text(encoding="utf-8"))["nodes"]:
            key = ECDSAKey.generate()
            keys.add(node["ip"],key.get_name(),key)
            self.targets[node["id"]] = dict(node,username="operator",password="somente-fixture",
                known_hosts=str(known),mgmt_vlan=1,expected_serial="DEMO-"+node["id"].upper())
        keys.save(str(known))
        known.chmod(0o600)
        self.t = self.targets["access-01"]
        env = patch.dict(os.environ,{"CAMPUS_DEMO_STATE":str(self.folder/"data")})
        env.start()
        self.addCleanup(env.stop)
        fake = patch.object(ios,"_connect",side_effect=demo_device.connect)
        self.open = fake.start()
        self.addCleanup(fake.stop)
        socket = patch("socket.socket.connect",side_effect=AssertionError("Tentativa de usar rede em teste de fixture"))
        socket.start()
        self.addCleanup(socket.stop)

    def test_read_four_nodes_switchports_and_provenance(self):
        core = ios.read(self.targets["core-01"])
        self.assertEqual(core["evidence_type"],"fixture")
        self.assertTrue(core["identity"]["serial_match"])
        self.assertRegex(core["hostkey_sha256"],r"^SHA256:[A-Za-z0-9+/]{43}$")
        self.assertEqual(core["switchport_discovery"],"observado")
        self.assertEqual(core["interfaces"]["Ethernet0/0"]["mode"],"routed")
        trunk=core["interfaces"]["Ethernet0/2"]
        self.assertEqual((trunk["admin"],trunk["oper"],trunk["mode"],trunk["allowed_vlans"]),("up","up","trunk","10,20,50,901"))
        self.assertEqual(trunk["access_vlan"],1)
        self.assertEqual({n["remote_name"] for n in core["neighbors"]},{"R1","ACCESS-01","ACCESS-02"})
        self.assertTrue(all(n["source"]=="cdp" for n in core["neighbors"]))
        self.assertEqual(core["discovery"]["lldp"],"indisponivel")
        self.assertIn("vrf forwarding clab-mgmt",core["running"])
        router=ios.read(self.targets["r1"])
        self.assertIn("Loopback0",router["interfaces"])
        self.assertIsNone(router["vlans"])
        self.assertEqual(router["switchport_discovery"],"nao_aplicavel")
        self.assertEqual(ios.read(self.t)["serial"],"DEMO-ACCESS-01")
        self.assertEqual(ios.read(self.targets["access-02"])["serial"],"DEMO-ACCESS-02")

    def test_observed_chassis_model(self):
        cases = [
            ("Model Number : TEST-24P/K9", "TEST-24P/K9"),
            ("Model name: Cisco IOL L2", "Cisco IOL L2"),
            ("cisco IOSv (revision 1.0) with 400K/64K bytes of memory.", "IOSv"),
            ("cisco TEST-24P (X86) processor (revision A0) with 8192K bytes of memory.\n"
             "Model number : TEST-24P-A", "TEST-24P-A"),
            ("Model number: TEST-24P\nModel number: TEST-48P", None),
            ("Model number: N/A", None),
            ("Cisco IOS Software, Campus Fixture Software, Version SIMULADA\n"
             "System image file is flash:TEST-IMAGE.bin\nProcessor board ID DEMO-R1", None),
        ]
        for output, expected in cases:
            with self.subTest(output=output):
                self.assertEqual(ios.observed_model(output), expected)

    def test_preview_apply_save_and_retry(self):
        preview = ios.prepare(self.t,REQUEST)
        byitem = {r["item"]:r["status"] for r in preview["rows"]}
        self.assertEqual([byitem[f"VLAN {i}"] for i in (10,20,50,901)],["existente","alterado","faltando","extra"])
        self.assertEqual(preview["patch"],["vlan 20","name VLAN_VOZ","exit","vlan 50","name VLAN_SEGURANÇA","exit",
                                          "hostname SWITCH-AUTOMATIZADO"])
        self.assertNotIn("running",preview)
        result = ios.apply(self.t,REQUEST,preview["revision"])
        self.assertEqual(result["status"],"ok")
        self.assertFalse(result["saved"])
        self.assertNotIn("running",result)
        offered = ios.read_source(self.t,"startup")
        self.assertEqual(offered["hostname"],"ACCESS-01")
        self.assertEqual(offered["vlans"]["20"],"VOZ_ANTIGA")
        self.assertEqual(offered["operational_vlans"]["50"],"VLAN_SEGURANÇA")
        self.assertIn("hostname ACCESS-01",offered["content"])
        preview = ios.prepare(self.t,REQUEST)
        self.assertEqual(preview["patch"],[])
        self.assertTrue(ios.apply(self.t,REQUEST,preview["revision"],True)["saved"])
        saved = ios.read_source(self.t,"startup")
        self.assertEqual(saved["hostname"],REQUEST["hostname"])
        self.assertEqual(saved["vlans"]["50"],"VLAN_SEGURANÇA")
        with patch.object(demo_device.Device,"save_config",side_effect=AssertionError("Gravação redundante")):
            self.assertTrue(ios.apply(self.t,REQUEST,preview["revision"],True)["saved"])
        self.assertEqual(ios.read_source(self.t,"running")["serial"],saved["serial"])
        self.assertEqual((self.folder/"data"/"access-01.json").stat().st_mode & 0o777,0o600)

    def test_stale_bound_to_operand_deadline_and_running(self):
        request={"hostname":"EDGE-CAMPUS"}
        preview=ios.prepare(self.t,request)
        attempts=[(self.t,{"hostname":"OUTRO"}),(self.targets["core-01"],request)]
        for target,desired in attempts:
            with self.assertRaises(ios.IOSFault) as caught:
                ios.apply(target,desired,preview["revision"])
            self.assertEqual(caught.exception.status,"obsoleto")
        with patch.object(ios.time,"time",return_value=preview["expires_at"]+1):
            with self.assertRaises(ios.IOSFault) as caught:
                ios.apply(self.t,request,preview["revision"])
            self.assertEqual(caught.exception.status,"obsoleto")
        other={"hostname":"EDICAO-PARALELA"}
        ios.apply(self.t,other,ios.prepare(self.t,other)["revision"])
        with self.assertRaises(ios.IOSFault) as caught:
            ios.apply(self.t,request,preview["revision"])
        self.assertEqual(caught.exception.status,"obsoleto")

    def test_untrusted_requests_blocked_before_connect(self):
        rejected=[{"vlans":[{"id":True,"name":"X"}]},{"vlans":[{"id":1,"name":"X"}]},
                  {"vlans":[{"id":901,"name":"X"}]},{"vlans":[{"id":1002,"name":"X"}]},
                  {"vlans":[{"id":20,"name":"X\nexit"}]},
                  {"vlans":[{"id":20,"name":"X"},{"id":20,"name":"Y"}]},
                  {"vlans":[{"id":20,"name":"X"},{"id":50,"name":"x"}]},
                  {"hostname":"A\nend"},{"hostname":"A","host":"172.31.247.6"}]
        for desired in rejected:
            with self.subTest(desired=desired),self.assertRaises(ios.IOSFault):
                ios.prepare(self.t,desired)
        with self.assertRaises(ios.IOSFault):
            ios.prepare(dict(self.t,mgmt_vlan=777),{"vlans":[{"id":777,"name":"X"}]})
        with self.assertRaises(ios.IOSFault):
            ios.prepare(self.targets["r1"],REQUEST)
        for t in [dict(self.t,ip="192.0.2.8"),dict(self.t,role="core"),dict(self.t,port=830),dict(self.t,id=[])]:
            with self.assertRaises(ios.IOSFault):
                ios.read(t)
        self.open.assert_not_called()

    def test_mismatched_identity_readable_but_blocks_writes_and_archive(self):
        other=dict(self.t,expected_serial="OUTRA-CAIXA")
        self.assertFalse(ios.read(other)["identity"]["serial_match"])
        for fn,args in [(ios.prepare,(other,REQUEST)),(ios.read_source,(other,"running"))]:
            with self.assertRaises(ios.IOSFault) as caught:
                fn(*args)
            self.assertEqual(caught.exception.status,"identidade")

    def test_failed_cli_exposes_only_partial_observation_and_no_save(self):
        preview=ios.prepare(self.t,REQUEST)
        original=demo_device.Device.send_command
        def fail(device,cmd,**kw):
            if cmd=="name VLAN_SEGURANÇA":
                return "% Invalid input: corpo-privado"
            return original(device,cmd,**kw)
        with patch.object(demo_device.Device,"send_command",fail), self.assertRaises(ios.IOSFault) as caught:
            ios.apply(self.t,REQUEST,preview["revision"],True)
        error=caught.exception
        self.assertEqual(error.status,"parcial")
        self.assertNotIn("corpo-privado",str(error))
        rows={r["item"]:r["observed"] for r in error.rows}
        self.assertEqual(rows["VLAN 20"],"VLAN_VOZ")
        self.assertEqual(rows["VLAN 50"],"VLAN0050")
        self.assertEqual(ios.read_source(self.t,"startup")["vlans"]["20"],"VOZ_ANTIGA")

    def test_cli_transliteration_is_explicit_divergence(self):
        preview=ios.prepare(self.t,REQUEST)
        original=demo_device.Device.send_command
        def ascii_device(device,cmd,**kw):
            return original(device,cmd.replace("Ç","C"),**kw)
        with patch.object(demo_device.Device,"send_command",ascii_device), self.assertRaises(ios.IOSFault) as caught:
            ios.apply(self.t,REQUEST,preview["revision"],True)
        self.assertEqual(caught.exception.status,"divergencia")
        row=next(r for r in caught.exception.rows if r["item"]=="VLAN 50")
        self.assertEqual((row["expected"],row["observed"]),("VLAN_SEGURANÇA","VLAN_SEGURANCA"))

    def test_protect_svi_and_vtp(self):
        original=demo_device.Device.send_command
        def custom(device,cmd,**kw):
            value=original(device,cmd,**kw)
            if cmd=="show running-config":
                return value.replace("\nend","\ninterface Vlan555\n shutdown\nend")
            return "VTP Operating Mode : Server" if cmd=="show vtp status" else value
        with patch.object(demo_device.Device,"send_command",custom):
            for desired,status in [({"vlans":[{"id":555,"name":"X"}]},"entrada"),(REQUEST,"comando")]:
                with self.assertRaises(ios.IOSFault) as caught:
                    ios.prepare(self.t,desired)
                self.assertEqual(caught.exception.status,status)

    def test_pure_read_content_and_unavailable_table(self):
        original=demo_device.Device.send_command
        trace=[]
        def readonly(device,cmd,**kw):
            trace.append(cmd)
            if cmd=="show vlan brief":
                return "% Invalid input"
            return original(device,cmd,**kw)
        with patch.object(demo_device.Device,"send_command",readonly):
            data=ios.read_source(self.t,"startup")
        self.assertEqual(trace,["show version","show startup-config","show vlan brief"])
        self.assertIsNone(data["operational_vlans"])
        self.assertEqual(data["vlans"]["20"],"VOZ_ANTIGA")
        self.assertTrue(data["content"].endswith("\nend"))

    def test_lldp_interface_fields_and_mode(self):
        records=ios.neighbors("Local Intf: Gi0/1\nPort id: Gi0/7\nSystem Name: WEST\n","lldp")
        self.assertEqual(records,[dict(local_port="Gi0/1",remote_name="WEST",remote_port="Gi0/7",source="lldp")])
        ports={"GigabitEthernet0/1":{},"GigabitEthernet0/2":{}}
        ios.attach_switchports(ports,"Name: Gi0/1\nSwitchport: Enabled\nOperational Mode: static access\nAccess Mode VLAN: 20 (VOZ)\n"
                              "Name: Gi0/2\nSwitchport: Enabled\nOperational Mode: down\nAccess Mode VLAN: unassigned\n")
        self.assertEqual(ports["GigabitEthernet0/1"],{"mode":"access","access_vlan":20})
        self.assertNotIn("mode",ports["GigabitEthernet0/2"])
        down=ios.interfaces("GigabitEthernet0/1 is down, line protocol is down\n  Description: teste\n")
        self.assertIsNone(down["GigabitEthernet0/1"]["admin"])
        self.assertEqual(down["GigabitEthernet0/1"]["oper"],"down")

    def test_gns3_endpoint_and_management_vlan_are_operator_selected(self):
        with patch.dict(os.environ, CAMPUS_GNS3_PROFILE="iosv", CAMPUS_GNS3_MGMT="192.168.245.16/28"):
            node = next(n for n in settings.scenario()["nodes"] if n["id"] == "access-01")
            self.assertEqual((node["ip"], node["mgmt_interface"]), ("192.168.245.19", "GigabitEthernet0/0"))
            address = {**self.t, **node}
            ios.validate_target(address)
            for changes in ({"ip": self.t["ip"]}, {"ip": "192.168.245.18"}, {"role": "core"},
                            {"port": 2222}, {"mgmt_vlan": 1}):
                with self.subTest(changes=changes), self.assertRaises(ios.IOSFault):
                    ios.validate_target({**address, **changes})
            with self.assertRaisesRegex(ios.IOSFault, "protegida"):
                ios.request({"vlans": [{"id": 99, "name": "NAO-ALTERAR"}]}, address)
            self.open.assert_not_called()

    def test_connection_uses_only_pinned_server_hostkey_file(self):
        with patch.object(ios.sw,"connect") as ctor:
            REAL_CONNECT(self.t)
        options=ctor.call_args.args[0]
        self.assertEqual((options["host"],options["port"],options["alt_key_file"]),
                         (self.t["ip"],22,self.t["known_hosts"]))
        self.assertTrue(options["ssh_strict"] and options["alt_host_keys"])
        self.assertFalse(options["system_host_keys"] or options["allow_agent"] or options["use_keys"])
        self.assertIsNone(options["session_log"])
        self.assertEqual(options["encoding"],"utf-8")
        self.open.side_effect=RuntimeError("credencial-na-excecao-do-transporte")
        with self.assertRaises(ios.IOSFault) as caught:
            ios.read(self.t)
        self.assertEqual(caught.exception.status,"conexao")
        self.assertNotIn("credencial",str(caught.exception)+repr(caught.exception.details))

    def test_parallel_out_of_scope_change_prevents_save(self):
        preview=ios.prepare(self.t,REQUEST)
        original=demo_device.Device.send_command
        def parallel_change(device,cmd,**kwargs):
            raw=original(device,cmd,**kwargs)
            if cmd=="show running-config" and device.state["running"]["hostname"]==REQUEST["hostname"]:
                return raw.replace("description GERENCIA","description EDITADO-EM-PARALELO")
            return raw
        with patch.object(demo_device.Device,"send_command",parallel_change), self.assertRaises(ios.IOSFault) as caught:
            ios.apply(self.t,REQUEST,preview["revision"],True)
        self.assertEqual(caught.exception.status,"parcial")
        self.assertEqual(ios.read_source(self.t,"startup")["hostname"],"ACCESS-01")

    def test_vlandat_limit_and_save_failure(self):
        original=demo_device.Device.configuration
        def vlandat(device,source):
            import re
            return re.sub(r"(?m)^vlan \d+\n name [^\n]+\n!\n","",original(device,source))
        with patch.object(demo_device.Device,"configuration",vlandat):
            preview=ios.prepare(self.t,REQUEST)
            result=ios.apply(self.t,REQUEST,preview["revision"],True)
            self.assertEqual(result["persistence"],"parcial")
            self.assertFalse(result["saved"])
            self.assertIsNone(ios.read_source(self.t,"startup")["vlans"])
        request={"hostname":"HOST-RETRY"}
        preview=ios.prepare(self.t,request)
        with patch.object(demo_device.Device,"save_config",return_value="% Error"),self.assertRaises(ios.IOSFault) as caught:
            ios.apply(self.t,request,preview["revision"],True)
        self.assertEqual(caught.exception.status,"save")
        self.assertEqual(ios.read_source(self.t,"running")["hostname"],"HOST-RETRY")
        self.assertNotEqual(ios.read_source(self.t,"startup")["hostname"],"HOST-RETRY")
        preview=ios.prepare(self.t,request)
        self.assertEqual(preview["patch"],[])
        self.assertTrue(ios.apply(self.t,request,preview["revision"],True)["saved"])
