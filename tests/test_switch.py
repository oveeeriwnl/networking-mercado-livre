"""Fixtures determinísticas de CLI. Não representam uma sessão em NOS Cisco."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import switch_ops as sw


WANTED = {10: "VLAN_DADOS", 20: "VLAN_VOZ", 50: "VLAN_SEGURANÇA"}
HOST = "SWITCH-AUTOMATIZADO"


class IOSFixture:
    def __init__(self):
        self.hostname = "IOS-BASE"
        self.vlans = {1: "default", 20: "OLD", 99: "GERENCIA", 101: "FORA_DO_PEDIDO"}
        self.vlan_in_config = True
        self.saved = self.config()
        self.commands = []
        self.saves = 0
        self.config_mode_active = False
        self.context = None
        self.reject = None
        self.transliterate = False
        self.fail_save = False
        self.prompt_updates = []
        self.vtp = "Transparent"

    def config(self):
        items = ["Building configuration...", "version 15.2", "hostname " + self.hostname]
        if self.vlan_in_config:
            for vid, name in self.vlans.items():
                if vid != 1:
                    items.extend([f"vlan {vid}", " name " + name, "!"])
        return "\n".join([*items, "interface Vlan99", " ip address 192.0.2.5 255.255.255.0", "!", "end"])

    def enable(self):
        pass

    def config_mode(self):
        self.config_mode_active = True

    def check_config_mode(self):
        return self.config_mode_active

    def set_base_prompt(self):
        self.prompt_updates.append(self.hostname)

    def disconnect(self):
        pass

    def save_config(self, cmd):
        assert cmd == "write memory"
        self.saves += 1
        if self.fail_save:
            return "% Error writing nvram"
        self.saved = self.config()
        return "Building configuration...\n[OK]"

    def send_command(self, cmd, **kwargs):
        if cmd == "show running-config":
            return self.config()
        if cmd == "show startup-config":
            return self.saved
        if cmd == "show version":
            return "Cisco IOS Software, Linux Software (Fixture), Version 15.2"
        if cmd == "show vtp status":
            return "VTP Operating Mode : " + self.vtp
        if cmd == "show vlan brief":
            lines = ["VLAN Name                             Status    Ports",
                     "---- -------------------------------- --------- -----------------"]
            for vid, name in self.vlans.items():
                lines.append(f"{vid:<4} {name:<32} active    Et0/2")
            return "\n".join(lines)
        if cmd == "dir flash:/vlan.dat":
            return "Directory of flash:/vlan.dat\n10 -rw-  1024 Nov 20 2025 vlan.dat"
        if not self.config_mode_active:
            raise AssertionError(cmd)
        self.commands.append(cmd)
        if cmd == self.reject:
            return "% Invalid input detected at '^' marker."
        if cmd == "end":
            self.config_mode_active = False
            return self.hostname + "#"
        if cmd.startswith("vlan "):
            self.context = int(cmd.split()[1])
            self.vlans.setdefault(self.context, f"VLAN{self.context:04d}")
        elif cmd.startswith("name "):
            name = cmd[5:].replace("Ç", "C") if self.transliterate else cmd[5:]
            if any(i != self.context and n.casefold() == name.casefold() for i, n in self.vlans.items()):
                return "% Duplicate name"
            self.vlans[self.context] = name
        elif cmd == "exit":
            self.context = None
        elif cmd.startswith("hostname "):
            self.hostname = cmd.split()[1]
        else:
            raise AssertionError(cmd)
        return self.hostname[:16] + "(config)#"


class TestFluxo(unittest.TestCase):
    def setUp(self):
        self.ios = IOSFixture()
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.backups = Path(temp.name)
        self.enterContext(patch.object(sw, "private_directory", return_value=self.backups))
        self.enterContext(patch.object(sw, "settings", return_value=(99, {})))
        self.connector = self.enterContext(patch.object(sw, "connect", return_value=self.ios))

    def run_lab(self, vlans=None, apply=True, host=HOST):
        return sw.run(host, WANTED if vlans is None else vlans, apply)

    def test_aplica_rele_persiste_backup_e_segunda_execucao(self):
        self.ios.vlans[10] = "VLAN_DADOS"
        report = self.run_lab()
        self.assertEqual(report["status"], "ok", report)
        self.assertEqual(self.ios.prompt_updates[-1], HOST)
        self.assertEqual(self.ios.commands, ["vlan 20", "name VLAN_VOZ", "exit", "vlan 50",
                         "name VLAN_SEGURANÇA", "exit", "hostname " + HOST, "end"])
        self.assertEqual(report["rows"][2], dict(item="VLAN 20", expected="VLAN_VOZ",
                         before="OLD", observed="VLAN_VOZ", ok=True))
        self.assertEqual(self.ios.vlans[101], "FORA_DO_PEDIDO")
        before, = self.backups.glob("IOS-BASE_*_antes.json")
        after, = self.backups.glob(HOST + "_*_validado.json")
        self.assertEqual(json.loads(before.read_bytes())["vlans"]["20"], "OLD")
        payload = json.loads(after.read_bytes())
        self.assertIn("hostname " + HOST, payload["running_config"])
        self.assertEqual(payload["vlans"]["50"], "VLAN_SEGURANÇA")
        self.assertEqual(payload["vlans"]["101"], "FORA_DO_PEDIDO")
        self.ios.commands.clear()
        report = self.run_lab()
        self.assertEqual(report["status"], "ok")
        self.assertEqual(self.ios.commands, [])
        self.assertEqual(self.ios.saves, 1)

    def test_somente_validar_alerta_e_reversao(self):
        self.assertEqual(self.run_lab()["status"], "ok")
        self.ios.commands.clear()
        files = sorted(self.backups.iterdir())
        report = self.run_lab(WANTED | {20: "ESPERADO-DIFERENTE"}, False)
        self.assertEqual(report["status"], "divergencia")
        self.assertEqual(report["rows"][2]["observed"], "VLAN_VOZ")
        self.assertFalse(report["rows"][2]["ok"])
        self.assertEqual(self.run_lab(apply=False)["status"], "ok")
        self.assertEqual(self.ios.commands, [])
        self.assertEqual(sorted(self.backups.iterdir()), files)
        self.assertEqual(self.ios.saves, 1)

    def test_sem_normalizacao_de_cedilha(self):
        self.ios.transliterate = True
        report = self.run_lab()
        self.assertEqual(report["status"], "divergencia")
        self.assertEqual(report["rows"][-1]["observed"], "VLAN_SEGURANCA")
        self.assertEqual(self.ios.saves, 0)

    def test_recusa_parcial_com_releitura(self):
        self.ios.reject = "name VLAN_SEGURANÇA"
        report = self.run_lab()
        self.assertEqual(report["status"], "parcial")
        self.assertEqual(report["rows"][2]["observed"], "VLAN_VOZ")
        self.assertEqual(report["rows"][3]["observed"], "VLAN0050")
        self.assertEqual(self.ios.saves, 0)
        self.assertEqual(len(list(self.backups.glob("*_antes.json"))), 1)

    def test_falha_save_e_retomada_sem_delta(self):
        self.ios.fail_save = True
        self.assertEqual(self.run_lab()["status"], "save")
        self.assertFalse(list(self.backups.glob("*_validado.json")))
        self.ios.fail_save = False
        self.ios.commands.clear()
        self.assertEqual(self.run_lab()["status"], "ok")
        self.assertEqual(self.ios.saves, 2)
        self.assertFalse(self.ios.commands)

    def test_backup_indisponivel_antes_e_depois_da_mudanca(self):
        with patch.object(sw, "backup", side_effect=OSError()):
            self.assertEqual(self.run_lab()["status"], "backup")
            self.assertFalse(self.ios.commands)
        with patch.object(sw, "backup", side_effect=["antes.json", OSError()]):
            self.assertEqual(self.run_lab()["status"], "backup")
            self.assertEqual(self.ios.saves, 1)
        self.ios.commands.clear()
        self.assertEqual(self.run_lab()["status"], "ok")
        self.assertFalse(self.ios.commands)
        self.assertEqual(self.ios.saves, 1)

    def test_limite_base_vlan(self):
        self.ios.vlan_in_config = False
        report = self.run_lab()
        self.assertEqual(report["status"], "persistencia_limitada")
        self.assertTrue(any("tamanho positivo" in s for s in report["details"]))
        self.assertEqual(self.ios.saves, 1)
        self.assertTrue(list(self.backups.glob("*_validado.json")))

    def test_protege_gerencia_svi_e_nome_ja_usado(self):
        for vid, name in [(99, "X"), (10, "FORA_DO_PEDIDO")]:
            with self.subTest(vid=vid):
                self.assertEqual(self.run_lab({vid: name})["status"], "entrada")
        with patch.object(sw, "settings", return_value=(1, {})):
            self.assertEqual(self.run_lab({99: "GERENCIA-NOVA"})["status"], "entrada")
        self.assertEqual(self.ios.commands, [])

    def test_erros_de_entrada_antes_do_ssh(self):
        for host, vlans in [("a\nend", WANTED), ("-novo", WANTED), (HOST, {10: "A", 50: "a"}),
                            (HOST, {20: "a\nshutdown"}), (HOST, {1002: "X"}),
                            (HOST, {10: "Ç" * 17}), (HOST, {1: "X"}), (HOST, {})]:
            with self.subTest(host=host, vlans=vlans):
                self.assertEqual(self.run_lab(vlans, host=host)["status"], "entrada")
        self.connector.assert_not_called()

    def test_falha_de_conexao_sanitizada(self):
        self.connector.side_effect = OSError("segredo que não pode aparecer")
        report = self.run_lab()
        self.assertEqual(report["status"], "conexao")
        self.assertNotIn("segredo", str(report))

    def test_vtp_server_impede_propagacao(self):
        self.ios.vtp = "Server"
        self.assertEqual(self.run_lab()["status"], "comando")
        self.assertFalse(self.ios.commands)

    def test_troca_ciclica_de_nomes(self):
        self.ios.vlans[10] = "INICIAL"
        self.assertEqual(self.run_lab({10: "OLD", 20: "INICIAL"})["status"], "ok")
        self.assertEqual(len([c for c in self.ios.commands if c.startswith("name ")]), 3)

    def test_nome_ausente_literal_nao_gera_falso_positivo(self):
        report = self.run_lab({81: "Ausente"}, apply=False)
        self.assertFalse(report["rows"][-1]["ok"])

    def test_prompt_mudou_mas_sessao_perdida(self):
        original = self.ios.send_command

        def interrompe(cmd, **kwargs):
            if cmd == "end":
                raise EOFError
            return original(cmd, **kwargs)

        self.ios.send_command = interrompe
        report = self.run_lab()
        self.assertEqual(report["status"], "parcial")
        self.assertIsNone(report["rows"][0]["observed"])
        self.assertEqual(self.ios.saves, 0)


class TestDriverIOS(unittest.TestCase):
    def test_driver_real_sobre_canal_em_memoria(self):
        from collections import deque
        from netmiko import ConnectHandler
        from netmiko.channel import SSHChannel

        ios = IOSFixture()
        received = deque()
        wire = Mock()
        wire.recv_ready.side_effect = lambda: bool(received)
        wire.recv.side_effect = lambda size: received.popleft()

        def reply(data):
            command = data.decode("utf-8").strip()
            body = ""
            if command == "configure terminal":
                ios.config_mode()
            elif command == "write memory":
                body = ios.save_config(command)
            elif command.startswith("show "):
                body = ios.send_command(command)
            elif command:
                ios.send_command(command)
            prompt = ios.hostname + "#"
            if ios.config_mode_active:
                mode = "config-vlan" if ios.context is not None else "config"
                prompt = f"{ios.hostname[:16]}({mode})#"
            pieces = [command, body.replace("\n", "\r\n"), prompt]
            received.append("\r\n".join(v for v in pieces if v).encode("utf-8"))

        wire.sendall.side_effect = reply
        driver = ConnectHandler(device_type="cisco_ios", host="192.0.2.1", auto_connect=False,
                                encoding="utf-8", global_delay_factor=0.01)
        driver.channel = sw.Utf8Channel(SSHChannel(wire, "utf-8"))
        driver.base_prompt = ios.hostname
        before = sw.capture(driver)
        sw.apply_delta(driver, sw.plan(before, HOST, WANTED))
        after = sw.capture(driver)
        self.assertEqual(after.hostname, HOST)
        self.assertEqual(driver.base_prompt, HOST[:16])
        self.assertEqual(after.vlans[50], WANTED[50])
        wire.sendall.assert_any_call(driver.normalize_cmd("name " + WANTED[50]).encode("utf-8"))
        self.assertTrue(sw.persist(driver, after, WANTED, True, []))
        self.assertEqual(ios.saves, 1)


class TestParse(unittest.TestCase):
    def test_recebe_utf8_repartido_e_exibe_octeto_invalido(self):
        ssh = Mock()
        ssh.remote_conn.recv_ready.side_effect = [True, False, True, False, True, False]
        ssh.remote_conn.recv.side_effect = [b"SEGURAN\xc3", b"\x87A", b"\xff"]
        channel = sw.Utf8Channel(ssh)
        self.assertEqual(channel.read_channel() + channel.read_channel(), "SEGURANÇA")
        self.assertEqual(sw.visible(channel.read_channel()), "<0xFF>")

    def test_tabela_incompleta_falha_fechado(self):
        for text in ["", "VLAN Name Status Ports\n1 default ???"]:
            with self.assertRaises(sw.Problem):
                sw.vlan_table(text)

    def test_tabela_preserva_nome_completo_e_ignora_ports_em_continuacao(self):
        out = ("VLAN Name                             Status    Ports\n"
               "1    default                          active    Et0/0\n"
               "20   VLAN COM ESPACO                  active    Et0/1\n"
               "                                                Et0/2\n"
               "1004 fddinet-default                  act/unsup")
        self.assertEqual(sw.vlan_table(out)[20], "VLAN COM ESPACO")

    def test_status_dentro_do_nome_da_vlan(self):
        output = ("VLAN Name                             Status    Ports\n"
                  "1    default                          active    Et0/0\n"
                  "20   VOZ active LAB                   suspend   Et0/1")
        self.assertEqual(sw.vlan_table(output)[20], "VOZ active LAB")

    def test_blocos_vlan_no_startup(self):
        config = "vlan 10,20-21\n!\nvlan 50\n name VLAN_SEGURANÇA\n!\ninterface Vlan70\nend"
        self.assertEqual(sw.vlan_config(config), {10: "VLAN0010", 20: "VLAN0020",
                         21: "VLAN0021", 50: "VLAN_SEGURANÇA"})




@unittest.skipUnless(__import__("os").name == "posix", "Requer filesystem Linux com modo POSIX")
class TestBackupPrivado(unittest.TestCase):
    def test_localizacao_modos_conteudo(self):
        import stat

        with TemporaryDirectory() as pasta, patch.object(Path, "home", return_value=Path(pasta)):
            device = IOSFixture()
            state = sw.capture(device)
            reported = sw.backup(state, "antes")
            arquivo = Path(pasta) / Path(reported).relative_to("~")
            self.assertEqual(stat.S_IMODE(arquivo.parent.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(arquivo.stat().st_mode), 0o600)
            self.assertEqual(json.loads(arquivo.read_bytes())["vlans"]["20"], "OLD")


if __name__ == "__main__":
    unittest.main()
