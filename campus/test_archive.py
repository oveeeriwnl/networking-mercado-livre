"""Exercita o armazenamento no Linux com observações sintéticas, sem sessão IOS."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from paramiko import ECDSAKey, HostKeys
from campus import archive


def target_for(directory):
    return {"id":"sw1", "ip":"198.18.100.11", "port":22, "known_hosts":str(directory/"known_hosts"),
            "expected_serial":"TEST-SW1", "name":"Cadastro inicial", "platform":"cisco_ios",
            "evidence_type":"fixture", "fixture":True}


def observation(target, source, *, hostname="SW-FIXTURE", vlans=None, active=None):
    key = next(iter(HostKeys(target["known_hosts"]).lookup(target["ip"]).values()))
    blocks = {"20":"VOZ"} if vlans is None else vlans
    lines = [f"hostname {hostname}"]
    for vid, name in blocks.items():
        lines.extend([f"vlan {vid}",f" name {name}","!"])
    lines.extend(["interface Ethernet0/1"," switchport mode access"," switchport access vlan 20","end"])
    return dict(hostname=hostname, source=source, content="\n".join(lines)+"\n",
                vlans=blocks, operational_vlans=active, evidence_type="fixture",
                serial="TEST-SW1", hostkey_sha256=key.fingerprint)


def launch_probe(directory, step):
    """Dois processos independentes usam a mesma pasta e o mesmo pin sintético."""
    target = target_for(directory)
    host = "SW-ANTERIOR" if step == "capturar" else "SW-ATUAL"
    target["name"] = host
    def read(target, source):
        return observation(target,source,hostname=host,active={"20":"VOZ"})
    with patch.object(archive.ios,"read_source",side_effect=read):
        if step == "capturar":
            return {"pid":os.getpid(),"backup":archive.capture(target,"running")}
        backups = archive.list_backups(target)
        assert len(backups) == 1
        diff = archive.compare_backup(target,backups[0]["id"])
        return {"pid":os.getpid(),"backup":backups[0],"rows":diff["rows"],"counts":diff["counts"]}


def portal_probe(step):
    """Executa uma etapa no processo atual, retornando só metadados da fixture."""
    from campus import demo_device, settings
    from campus.app import create_app

    prefix = "/api/nodes/access-01/"
    with patch.object(archive.ios,"_connect",side_effect=demo_device.connect):
        app = create_app(fixture=True)
        client = app.test_client()
        with client.session_transaction() as session:
            session["nonce"] = "testar-rotas-no-processo-local"
        def post(endpoint,body,expected=200):
            res = client.post(endpoint, json=body, headers={"X-NOC-Token":"testar-rotas-no-processo-local"})
            if res.status_code != expected:
                raise AssertionError((endpoint,res.status_code,res.json.get("category")))
            return res.json

        post("/api/unlock",{"code":settings.operator_code()})
        scene = client.get("/api/scenario").json
        assert scene["mode"] == "fixture" and len(scene["nodes"]) == 4

        def change(host):
            plan = post(prefix+"preview",{"hostname":host})
            return post(prefix+"apply",{"token":plan["token"],"save":False})

        if step == "capturar":
            backups = [post(prefix+"backups",{"source":source},201)["backup"] for source in ("running","startup")]
            change("ACCESS-PROVA")
            return dict(pid=os.getpid(), backups=backups, nodes=len(scene["nodes"]))

        log = []
        original = demo_device.Device.send_command
        def observe_show(device,command,**kwargs):
            if command not in {"terminal length 0","show version","show running-config","show startup-config","show vlan brief"}:
                raise AssertionError("Comando fora do ensaio de leitura.")
            log.append(command)
            return original(device,command,**kwargs)
        with patch.object(demo_device.Device,"send_command",observe_show):
            listing = client.get(prefix+"backups")
            assert listing.status_code == 200
            records = {b["source"]:b for b in listing.json["backups"]}
            reports = {s:post(prefix+"compare",{"backup_id":b["id"]}) for s,b in records.items()}
            cross = post("/api/nodes/access-02/compare",{"backup_id":records["running"]["id"]},404)
            verified = {}
            for source,meta in records.items():
                location = Path(os.environ["CAMPUS_STATE_DIR"])
                (folder,) = location.glob("backups/fixture/*/"+meta["id"])
                (file,) = folder.glob("*.cfg")
                assert file.stat().st_size == meta["bytes"] and sha256(file.read_bytes()).hexdigest() == meta["sha256"]
                assert stat.S_IMODE(folder.stat().st_mode) == 0o700 and stat.S_IMODE(file.stat().st_mode) == 0o600
                verified[source] = {"file_mode":"0600","directory_mode":"0700","sha256":meta["sha256"],"bytes":meta["bytes"]}
        drift = next(r for r in reports["running"]["rows"] if r["path"] == "/config/hostname")
        assert drift["expected"] == "ACCESS-01" and drift["observed"] == "ACCESS-PROVA"
        assert reports["running"]["counts"]["divergente"] == 1 and reports["startup"]["counts"]["divergente"] == 0
        change("ACCESS-01")
        restored = post(prefix+"compare",{"backup_id":records["running"]["id"]})
        assert restored["counts"]["divergente"] == 0
        return dict(pid=os.getpid(), backups=list(records.values()), verified=verified,
                    running=reports["running"]["counts"], startup=reports["startup"]["counts"], restored=restored["counts"],
                    drift=drift, other_target=cross["category"], queries=sorted(set(log)))


def restart_flask_fixture(directory):
    """Cria um cenário sintético privado e abre as rotas em dois processos Flask."""
    from campus.settings import scenario

    key = ECDSAKey.generate()
    pins = HostKeys()
    manifest = {}
    password = directory/"senha-de-teste"
    password.touch(mode=0o600)
    password.write_text(os.urandom(16).hex())
    for node in scenario()["nodes"]:
        pins.add(node["ip"],key.get_name(),key)
        manifest[node["id"]] = {"username":"fixture","known_hosts":str(directory/"known_hosts"),
                                "password_file":str(password),"expected_serial":"DEMO-"+node["id"].upper()}
    pin = directory/"known_hosts"
    pin.touch(mode=0o600)
    pins.save(str(pin))
    targets = directory/"targets.json"
    targets.touch(mode=0o600)
    targets.write_text(json.dumps(manifest))
    results = []
    program = ("import sys,json; from campus.test_archive import portal_probe; "
               "print(json.dumps(portal_probe(sys.argv[1])))")
    env = dict(os.environ,CAMPUS_STATE_DIR=str(directory),CAMPUS_DEMO_STATE=str(directory/"cli"))
    for step in ("capturar","consultar"):
        raw = subprocess.check_output([sys.executable,"-B","-c",program,step],env=env)
        results.append(json.loads(raw))
    return results


class PrivateArchive(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.target = target_for(self.root)
        self.key = ECDSAKey.generate()
        pins = HostKeys()
        for ip in (self.target["ip"],"198.18.100.12"):
            pins.add(ip,self.key.get_name(),self.key)
        pins.save(self.target["known_hosts"])
        Path(self.target["known_hosts"]).chmod(0o600)
        state = patch.dict(os.environ,{"CAMPUS_STATE_DIR":str(self.root/"state")})
        state.start()
        self.addCleanup(state.stop)

    def test_restart_two_flask_processes_with_console_fixture(self):
        folder = self.root/"cenário"
        folder.mkdir(mode=0o700)
        first, second = restart_flask_fixture(folder)
        self.assertNotEqual(first["pid"],second["pid"])
        self.assertEqual({b["id"]:b for b in first["backups"]},{b["id"]:b for b in second["backups"]})
        self.assertEqual(second["other_target"],"identidade")

    def test_restart_preserves_snapshot_when_names_change(self):
        outputs = []
        for step in ("capturar","reconsultar"):
            program = ("import json,sys; from pathlib import Path; from campus.test_archive import launch_probe; "
                       "print(json.dumps(launch_probe(Path(sys.argv[1]),sys.argv[2])))")
            outputs.append(json.loads(subprocess.check_output([sys.executable,"-B","-c",program,str(self.root),step])))
        first, second = outputs
        self.assertNotEqual(first["pid"],second["pid"])
        self.assertEqual(first["backup"],second["backup"])
        self.assertEqual(second["counts"]["divergente"],1)
        host = next(r for r in second["rows"] if r["path"] == "/config/hostname")
        self.assertEqual((host["expected"],host["observed"]),("SW-ANTERIOR","SW-ATUAL"))

    def test_raw_and_active_table_are_separate_verified_private_files(self):
        record = observation(self.target,"startup",vlans={},active={"20":"VLAN_VOZ","50":"VLAN_SEGURANÇA"})
        with patch.object(archive.ios,"read_source",return_value=record):
            meta = archive.capture(self.target,"startup")
        (snapshot,) = self.root.glob("state/backups/fixture/*/"+meta["id"])
        (config,) = snapshot.glob("*.cfg")
        self.assertIn("SW-FIXTURE_",config.name)
        self.assertTrue(config.name.endswith("_startup.cfg"))
        self.assertEqual(config.read_bytes(),record["content"].encode())
        self.assertEqual(sha256(config.read_bytes()).hexdigest(),meta["sha256"])
        self.assertEqual(config.stat().st_size,meta["bytes"])
        self.assertEqual(json.loads((snapshot/"vlans-ativas.json").read_bytes()),record["operational_vlans"])
        self.assertEqual(stat.S_IMODE(snapshot.stat().st_mode),0o700)
        self.assertTrue(all(stat.S_IMODE(p.stat().st_mode)==0o600 for p in snapshot.iterdir()))
        self.assertTrue({"content","known_hosts","password","path","vlans"}.isdisjoint(meta))
        self.assertEqual(meta["evidence_type"],"fixture")

    def test_compare_same_datastore_and_active_state_separately(self):
        first = observation(self.target,"startup",vlans={"30":"A"},active={"20":"VOZ","50":"SEG"})
        with patch.object(archive.ios,"read_source",return_value=first):
            saved = archive.capture(self.target,"startup")
        current = observation(self.target,"startup",vlans={"30":"A"},active={"20":"NOVA","90":"LAB"})
        with patch.object(archive.ios,"read_source",side_effect=[observation(self.target,"running",vlans={"60":"RUN"}),current]) as read:
            result = archive.compare_backup(self.target,saved["id"])
        self.assertEqual([call.args[1] for call in read.call_args_list],["running","startup"])
        status = {r["path"]:r["status"] for r in result["rows"]}
        self.assertEqual(status["/active/vlans/20/name"],"divergente")
        self.assertEqual(status["/active/vlans/50/name"],"faltando")
        self.assertEqual(status["/active/vlans/90/name"],"extra")
        self.assertEqual(status["/config/vlans/30/name"],"conforme")
        self.assertNotIn("/config/vlans/60/name",status)
        self.assertNotIn("/config/vlans/20/name",status)

    def test_unobserved_table_is_unknown_and_pin_only_identity_is_labelled(self):
        target = dict(self.target,expected_serial="")
        observation_without_serial = dict(observation(target,"running"),serial=None)
        with patch.object(archive.ios,"read_source",return_value=observation_without_serial):
            meta = archive.capture(target,"running")
            result = archive.compare_backup(target,meta["id"])
        self.assertEqual(meta["identity_scope"],"endpoint_ssh")
        self.assertIsNone(meta["vlan_source"])
        self.assertEqual(result["counts"]["nao_suportado"],1)

    def test_foreign_target_pin_serial_and_fixture_boundaries(self):
        record = observation(self.target,"running")
        with patch.object(archive.ios,"read_source",return_value=record):
            saved = archive.capture(self.target,"running")
            for changed in (dict(self.target,ip="198.18.100.12"),dict(self.target,expected_serial="OUTRA"),
                            dict(self.target,fixture=False,evidence_type="lab")):
                with self.subTest(changed=changed["ip"]),self.assertRaises(archive.ArchiveError):
                    archive.compare_backup(changed,saved["id"])
            with self.assertRaises(archive.ArchiveError):
                archive.compare_backup(self.target,"../../outro")
        with patch.object(archive.ios,"read_source",return_value=dict(record,hostkey_sha256="SHA256:ABC")):
            with self.assertRaises(archive.ArchiveError):
                archive.capture(self.target,"running")

    def test_damaged_config_and_active_table_are_detected(self):
        record = observation(self.target,"running",active={"1":"default"})
        with patch.object(archive.ios,"read_source",return_value=record):
            snap = archive.capture(self.target,"running")
            (folder,) = self.root.glob("state/backups/fixture/*/"+snap["id"])
            for path in [*folder.glob("*.cfg"),folder/"vlans-ativas.json",folder/"metadata.json"]:
                original = path.read_bytes()
                with self.subTest(filename=path.name):
                    path.write_bytes(original+b" ")
                    with self.assertRaises(archive.ArchiveError):
                        archive.list_backups(self.target)
                    path.write_bytes(original)
            self.assertEqual(archive.list_backups(self.target),[snap])

    def test_bad_destination_and_file_permissions_fail_closed(self):
        for unsafe in ("../backups",str(Path.cwd()/"indevido"),"/mnt/c/bloqueado"):
            with self.subTest(location=unsafe),patch.dict(os.environ,{"CAMPUS_STATE_DIR":unsafe}):
                with self.assertRaises(archive.ArchiveError):
                    archive.state_directory()
        record = observation(self.target,"running")
        with patch.object(archive.ios,"read_source",return_value=record):
            meta = archive.capture(self.target)
            (p,) = self.root.glob("state/backups/fixture/*/"+meta["id"]+"/*.cfg")
            p.chmod(0o644)
            with self.assertRaises(archive.ArchiveError):
                archive.list_backups(self.target)

    def test_concurrent_snapshots_and_partial_write(self):
        record = observation(self.target,"running",active={"20":"VLAN_VOZ"})
        with patch.object(archive.ios,"read_source",return_value=record):
            with ThreadPoolExecutor(max_workers=3) as executor:
                ids = {r["id"] for r in executor.map(lambda _: archive.capture(self.target), range(5))}
            self.assertEqual(len(ids),5)
            with patch.object(archive,"write_private",side_effect=OSError("falha controlada")):
                with self.assertRaises(archive.ArchiveError):
                    archive.capture(self.target)
            self.assertEqual({b["id"] for b in archive.list_backups(self.target)},ids)
            self.assertFalse(list(self.root.rglob(".gravando-*")))
