"""Contrato do terminal manual com um canal SSH simulado em memória, sem sockets."""
from collections import deque
from contextlib import contextmanager
from types import SimpleNamespace
import threading
import time
import unittest
from unittest.mock import patch

from campus import ios, terminal


def wait_until(predicate, timeout=2):
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= deadline:
            raise AssertionError("O canal simulado não atingiu o estado esperado.")
        time.sleep(0.005)


class FakeChannel:
    def __init__(self):
        self.incoming = deque()
        self.sent = bytearray()
        self.thread_ids = set()
        self.closed = False
        self.allow_send = True

    def send_ready(self):
        return self.allow_send

    def send(self, payload):
        self.thread_ids.add(threading.get_ident())
        # Escreve só parte do buffer, como uma janela SSH pequena.
        n = min(3, len(payload))
        self.sent.extend(payload[:n])
        return n

    def recv_ready(self):
        return bool(self.incoming)

    def recv(self, limit):
        self.thread_ids.add(threading.get_ident())
        return self.incoming.popleft()

    def settimeout(self, value):
        self.timeout = value

    def close(self):
        self.closed = True


class ManualTerminalTests(unittest.TestCase):
    def setUp(self):
        self.manager = terminal.TerminalManager()
        self.target = dict(id="core-01", fixture=False, evidence_type="lab",
                           password="senha-ensaio", secret="chave-ensaio")
        self.channels = {}
        self.lifecycle = []

        @contextmanager
        def session(target):
            chan = FakeChannel()
            self.channels[target["id"]] = chan
            self.lifecycle.append(("open", threading.get_ident(), target["id"]))
            try:
                yield SimpleNamespace(remote_conn=chan, evidence_type="cisco_ios")
            finally:
                self.lifecycle.append(("close", threading.get_ident(), target["id"]))

        self.session = self.enterContext(patch.object(ios, "session", side_effect=session))
        self.identity = self.enterContext(patch.object(ios, "identity", return_value={
            "hostkey_sha256": "SHA256:fake-pinned", "serial_declared": "LAB-01", "serial_match": True}))
        self.enterContext(patch.object(ios, "cli_prompt", return_value="CORE-01#"))
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError("Teste sem conexão de rede.")))
        self.addCleanup(self.manager.shutdown)

    def test_canal_no_thread_criador_teclas_e_unicode_sem_envio_automatico(self):
        result = self.manager.open("nonce-a", self.target)
        args = ("nonce-a", "core-01", result["terminal_id"])
        self.assertEqual(result["output"], "CORE-01#")
        self.assertEqual(self.manager.poll(*args)["output"], "")
        chan = self.channels["core-01"]
        self.assertFalse(chan.sent)
        text = "descrição Á\t?\x7f\b\r\x03"
        self.assertEqual(self.manager.send(*args, text)["accepted"], len(text.encode("utf8")))
        wait_until(lambda: bytes(chan.sent) == text.encode("utf8"))
        chan.incoming.extend([b"sa\xc3", b"\xadda"])
        received = []
        def poll():
            received.append(self.manager.poll(*args)["output"])
            return "".join(received) == "saída"
        wait_until(poll)
        self.manager.close(*args)
        wait_until(lambda: len(self.lifecycle) == 2)
        self.assertEqual(self.lifecycle[0][1], self.lifecycle[-1][1])
        self.assertEqual(chan.thread_ids, {self.lifecycle[0][1]})
        self.assertNotIn(threading.get_ident(), chan.thread_ids)

    def test_chaves_de_posse_limites_e_sem_vazamento_da_credencial(self):
        session = self.manager.open("a", self.target)["terminal_id"]
        args = ("a", "core-01", session)
        for m, params in [(self.manager.send, ("b", "core-01", session, "x")),
                          (self.manager.poll, ("a", "r1", session)), (self.manager.close, ("a","core-01","outro"))]:
            with self.subTest(method=m.__name__), self.assertRaises(terminal.TerminalError) as err:
                m(*params)
            self.assertEqual(err.exception.status_code, 404)
        with self.assertRaises(terminal.TerminalError) as err:
            self.manager.open("a", dict(self.target, id="r1"))
        self.assertEqual(err.exception.status_code, 409)
        for idx in range(3):
            self.manager.open("b" + str(idx), dict(self.target, id="outro-" + str(idx)))
        with self.assertRaises(terminal.TerminalError) as err:
            self.manager.open("quinto", self.target)
        self.assertEqual(err.exception.status_code, 429)
        chan = self.channels["core-01"]
        chan.incoming.extend([b"\nValue: sen", b"ha-ens", b"aio\nEnable: chave-en", b"saio\n",
                              b"ABC(config)#username u pri 15 sec", b"ret 9 OUTRO_SEGREDO",
                              b"\r\nCORE-01(config)#", b"ena", b"ble passw", b"ord 0 NAO-MOSTRAR\nFIM#"])
        pieces = []
        def until_prompt():
            pieces.append(self.manager.poll(*args)["output"])
            return "".join(pieces).endswith("FIM#")
        wait_until(until_prompt)
        output = "".join(pieces)
        for value in ("senha-ensaio", "chave-ensaio", "OUTRO_SEGREDO", "NAO-MOSTRAR"):
            self.assertNotIn(value, output)
        self.assertIn("CORE-01(config)#", output)

    def test_prazo_sem_interacao_limites_de_envio_e_sessao_invalida(self):
        self.manager.idle_seconds = 0.2
        session = self.manager.open("a", self.target)["terminal_id"]
        args = ("a", "core-01", session)
        self.channels["core-01"].allow_send = False
        for text in ("\0", "\x1b", "\n" * 4097, {}, ""):
            with self.subTest(text=type(text).__name__), self.assertRaises(terminal.TerminalError):
                self.manager.send(*args, text)
        for _ in range(4):
            self.manager.send(*args, "x" * 4096)
        with self.assertRaises(terminal.TerminalError) as err:
            self.manager.send(*args, "y" * 4096)
        self.assertEqual(err.exception.status_code, 429)
        wait_until(lambda: self.manager.poll(*args)["closed"])
        wait_until(lambda: self.channels["core-01"].closed)
        self.assertFalse(self.channels["core-01"].sent)
        with self.assertRaises(terminal.TerminalError):
            self.manager.send(*args, "x")

    def test_prazo_total_invalidate_e_shutdown(self):
        self.manager.max_seconds = 0.13
        session = self.manager.open("a", self.target)["terminal_id"]
        wait_until(lambda: self.channels["core-01"].closed)
        self.assertEqual(self.manager.poll("a", "core-01", session)["reason"], "prazo_total")
        self.manager.max_seconds = 60
        self.manager.open("a", self.target)
        self.manager.invalidate("core-01")
        wait_until(lambda: self.channels["core-01"].closed)
        self.manager.shutdown()
        with self.assertRaises(terminal.TerminalError):
            self.manager.open("a", self.target)

    def test_identidade_recusada_ou_fixture_nao_entrega_canal(self):
        with self.assertRaises(terminal.TerminalError):
            self.manager.open("a", dict(self.target, fixture=True))
        self.session.assert_not_called()
        self.identity.return_value = {"hostkey_sha256": "SHA256:other", "serial_declared": "LAB-01", "serial_match": False}
        with self.assertRaises(terminal.TerminalError):
            self.manager.open("a", self.target)
        self.assertEqual([step[0] for step in self.lifecycle], ["open", "close"])
        self.assertFalse(self.channels["core-01"].sent)

    def test_excesso_de_saida_nao_vira_historico_ilimitado(self):
        result = self.manager.open("a", self.target)
        chan = self.channels["core-01"]
        chan.incoming.extend([b"x" * 8192] * 33)
        wait_until(lambda: chan.closed)
        result = self.manager.poll("a", "core-01", result["terminal_id"])
        self.assertEqual(result["reason"], "saida_acima_do_limite")
        self.assertLessEqual(len(result["output"].encode()), 256 * 1024)


    def test_prompt_sensivel_bloqueia_entrada_ate_retorno_ao_ios(self):
        session = self.manager.open("a", self.target)["terminal_id"]
        args = ("a", "core-01", session)
        chan = self.channels["core-01"]
        chan.allow_send = False
        self.manager.send(*args, "entrada-pendente")
        chan.incoming.extend([b"\r\nPa", b"ssword", b": "])
        wait_until(lambda: self.manager.poll(*args)["input_blocked"])
        with self.assertRaises(terminal.TerminalError) as err:
            self.manager.send(*args, "texto-bloqueado")
        self.assertEqual(err.exception.status_code, 403)
        chan.allow_send = True
        self.manager.send(*args, "\x03")
        wait_until(lambda: bytes(chan.sent) == b"\x03")
        chan.incoming.extend([b"\r\nCO", b"RE-01#"])
        wait_until(lambda: not self.manager.poll(*args)["input_blocked"])
        self.manager.send(*args, "?")
        wait_until(lambda: bytes(chan.sent) == b"\x03?")
