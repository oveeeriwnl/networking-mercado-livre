"""Validação do arquivo privado e do contrato de leitura sem sockets."""
from copy import deepcopy
import hashlib
import json
import logging
import os
from pathlib import Path
import stat
import tempfile
from unittest import TestCase, skipUnless
from unittest.mock import patch
from lxml import etree as E

from noc import backups, junos, model, protocol
from noc.test_protocol import Device, T
from noc.test_junos import JunosFixture, TARGET as PTX, CAPS as PTX_CAPS

TARGET = T | {"hostkey":"ssh-ed25519 cGlubmVkLWtleS0x"}
PTXT = PTX | {"hostkey":"ssh-ed25519 cGlubmVkLWtleS0y"}


@skipUnless(os.name=="posix","O cofre privado usa permissões de filesystem POSIX.")
class BackupTest(TestCase):
    def setUp(self):
        temp=self.enterContext(tempfile.TemporaryDirectory())
        self.state=Path(temp)/"privado"
        self.enterContext(patch.dict(os.environ,NOC_STATE_DIR=str(self.state)))
        self.dev=Device()
        self.cli=self.enterContext(patch.object(protocol,"connect",return_value=self.dev))

    def files(self,sid):
        archive,=list(self.state.glob("backups/*/"+sid))
        return archive,next(archive.glob("*.xml")),archive/"metadata.json"

    def assertCode(self, status, method, *args):
        with self.assertRaises(model.ProtocolError) as exc:
            method(*args)
        self.assertEqual(exc.exception.status,status)

    def test_arquivo_integral_privado_e_projecao_da_mesma_resposta(self):
        cfg=self.dev.stores["running"]
        private=E.SubElement(cfg,"{urn:example:privado}segredo-do-aparelho")
        private.text="valor-ficticio-exclusivo-do-xml"
        original=self.dev.get_config

        def one_read(source):
            reply=original(source)
            self.dev.stores["running"].find(".//"+model.N+"hostname").text="HOST-QUE-MUDOU"
            return reply

        self.dev.get_config=one_read
        report=backups.capture(TARGET)
        self.assertEqual(report["hostname"],"SW-BASE")
        self.assertEqual(report["rpc"],["get: ok","get-config running: ok"])
        self.assertEqual(sum(op=="get-config" for op,_ in self.dev.trace),1)
        self.assertEqual({op for op,_ in self.dev.trace},{"get","get-config","close"})
        folder,raw,meta=self.files(report["id"])
        self.assertTrue(raw.name.startswith("SW-BASE_"))
        self.assertTrue(raw.name.endswith("_running.xml"))
        for path, mode in [(self.state,0o700),(folder.parent.parent,0o700),(folder.parent,0o700),
                          (folder,0o700),(meta,0o600),(raw,0o600)]:
            self.assertEqual(stat.S_IMODE(path.stat().st_mode),mode)
        content=raw.read_bytes()
        self.assertIn(private.text.encode(),content)
        self.assertEqual(report["sha256"],hashlib.sha256(content).hexdigest())
        self.assertEqual(report["bytes"],len(content))
        loaded=backups.load_baseline(TARGET,report["id"])
        self.assertEqual(loaded["config"]["hostname"],"SW-BASE")
        self.assertNotIn(private.text,str([report,loaded,backups.list_backups(TARGET)]))
        self.assertNotIn(private.text,meta.read_text())

    def test_fontes_suportadas_e_origem_do_startup(self):
        self.dev.stores["startup"].find(".//"+model.N+"hostname").text="SW-NVRAM"
        self.assertEqual(backups.capture(TARGET,"startup")["hostname"],"SW-NVRAM")
        self.assertEqual(backups.read_live(TARGET)["hostname"],"SW-BASE")
        self.dev.server_capabilities=[model.NS]
        self.assertCode("capacidade",backups.capture,TARGET,"startup")
        self.assertCode("entrada",backups.capture,TARGET,"../running")
        self.assertFalse(self.dev.edits or self.dev.copies)

    def test_ids_isolados_por_endereco_porta_pin_e_serial(self):
        report=backups.capture(TARGET)
        sid=report["id"]
        for changes in [dict(ip="198.18.68.3"),dict(port=1830),
                        dict(hostkey="ssh-ed25519 b3V0cmEtY2hhdmU=")]:
            with self.subTest(changes=changes):
                other=TARGET|changes
                self.assertEqual(backups.list_backups(other),[])
                self.assertCode("backup",backups.load_baseline,other,sid)
        self.dev.serial="OUTRO-SERIAL"
        self.assertCode("identidade",backups.capture,TARGET)
        self.assertEqual(backups.list_backups(TARGET|{"serial":"OUTRO-SERIAL"}),[])
        for sid in ["../config", "a"*64, "0"*32+"/x"]:
            self.assertCode("entrada",backups.load_baseline,TARGET,sid)

    def test_sem_serial_com_scope_distinto_e_serial_ambiguo_rejeitado(self):
        full=backups.capture(TARGET)
        self.dev.serial=None
        limited=backups.capture(TARGET)
        self.assertIsNone(limited["serial"])
        self.assertEqual(limited["identity_scope"],"endpoint_ssh")
        self.assertEqual([r["id"] for r in backups.list_backups(TARGET)],[limited["id"]])
        self.assertCode("backup",backups.load_baseline,TARGET,full["id"])
        self.dev.serial=T["serial"]
        self.assertEqual([r["id"] for r in backups.list_backups(TARGET)],[full["id"]])
        get=self.dev.get
        def duplicate():
            result=get()
            E.SubElement(model.root(result.data_ele,"state"),model.N+"serial").text="OUTRO"
            return result
        self.dev.get=duplicate
        with self.assertRaises(model.ProtocolError):
            backups.capture(TARGET)

    def test_integridade_de_xml_metadado_e_symlink(self):
        first=backups.capture(TARGET)
        folder,raw,meta=self.files(first["id"])
        good=raw.read_bytes()
        raw.write_bytes(good.replace(b"SW-BASE",b"SW-FORA"))
        self.assertCode("backup",backups.load_baseline,TARGET,first["id"])
        raw.write_bytes(good)
        old_meta=meta.read_bytes()
        changed=json.loads(old_meta)
        changed["hostname"]="../externo"
        meta.write_text(json.dumps(changed))
        self.assertCode("backup",backups.load_baseline,TARGET,first["id"])
        meta.write_bytes(old_meta)
        alternate=folder.parent/"externo"
        raw.rename(alternate)
        raw.symlink_to(alternate)
        self.assertCode("backup",backups.load_baseline,TARGET,first["id"])

    def test_escrita_parcial_fica_invisivel_e_reexecucao_funciona(self):
        write=backups.write_file
        def partial(path,content):
            if path.name=="metadata.json":
                raise OSError("simulação de disco cheio")
            write(path,content)
        with patch.object(backups,"write_file",side_effect=partial):
            self.assertCode("backup",backups.capture,TARGET)
        self.assertEqual(backups.list_backups(TARGET),[])
        self.assertFalse(list(self.state.rglob("*.xml")))
        report=backups.capture(TARGET)
        self.assertEqual(backups.list_backups(TARGET)[0]["id"],report["id"])

    def test_pasta_insegura_ou_dentro_de_git_rejeitada(self):
        self.state.mkdir(mode=0o755)
        self.state.chmod(0o755)
        self.assertCode("backup",backups.capture,TARGET)
        self.state.chmod(0o700)
        (self.state.parent/".git").mkdir()
        self.assertCode("backup",backups.capture,TARGET)
        self.assertFalse(list(self.state.rglob("*.xml")))

    def test_xml_de_modelo_errado_e_resposta_vazia_rejeitados(self):
        for xml in ("<data/>",'<data xmlns="'+model.NC+'"/>',
                    '<data xmlns="'+model.NC+'"><switch xmlns="'+model.NS+'"><hostname/></switch></data>'):
            with self.assertRaises(model.ProtocolError):
                backups.projection(E.fromstring(xml),"ml-linux-switch")

    def test_leitura_preserva_ausencia_de_porta_e_de_descricao(self):
        cfg=self.dev.stores["running"]
        ports=cfg.findall(".//"+model.N+"interface")
        ports[1].getparent().remove(ports[1])
        ports[0].remove(ports[0].find(model.N+"description"))
        snapshot=backups.capture(TARGET)
        semantic=backups.load_baseline(TARGET,snapshot["id"])["config"]["interfaces"]
        self.assertNotIn("swp2",semantic)
        self.assertNotIn("description",semantic["swp1"])
        self.assertTrue(semantic["swp1"]["enabled"])

    def test_leitura_do_ptx_emite_apenas_consultas_e_folhas_explicitas(self):
        native=JunosFixture()
        native.server_capabilities=PTX_CAPS
        native.close_session=lambda:None
        self.cli.return_value=native
        secret=E.SubElement(native.running,"{"+junos.XNM+"}opaque")
        secret.text="credencial-de-fixture"
        report=backups.capture(PTXT)
        self.assertEqual(report["rpc"],["get-software-information: ok","get-chassis-inventory: ok","get-config running: ok"])
        projected=backups.load_baseline(PTXT,report["id"])
        self.assertEqual(projected["config"]["interfaces"],{"et-0/0/0":{"description":"Teste"}})
        self.assertNotIn(secret.text,str(projected))
        self.assertCode("capacidade",backups.capture,PTXT,"startup")
        self.assertEqual((native.edits,native.commit_types,native.locked),(0,[],False))

    def test_log_do_ncclient_suprimido_apenas_na_coleta(self):
        logger=logging.getLogger("ncclient.transport.parser")
        get_config=self.dev.get_config
        def noisy(source):
            logger.warning("mensagem bruta de teste")
            return get_config(source)
        self.dev.get_config=noisy
        with self.assertNoLogs(logger,level="DEBUG"):
            backups.capture(TARGET)
        with self.assertLogs(logger,level="WARNING"):
            logger.warning("operação independente")
