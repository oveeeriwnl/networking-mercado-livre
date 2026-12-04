"""Teste do transporte de bytes entre o terminal Linux e o console GNS3."""
from contextlib import contextmanager
import os
from pathlib import Path
import select
import socket
import subprocess
import sys
import unittest


@unittest.skipUnless(sys.platform.startswith("linux") and sys.version_info < (3, 13), "Cliente serial do compute Linux usa telnetlib")
class ConsoleTest(unittest.TestCase):
    def test_bytes_utf8_e_fim_da_sessao(self):
        client_code = """
import socket, sys, telnetlib
from console_galpao import interagir
with telnetlib.Telnet() as client:
    client.sock = socket.socket(fileno=int(sys.argv[1]))
    interagir(client)
"""
        data = "mlv50 VLAN_SEGURAN\u00c7A\n".encode()
        for origem in ("teclado", "serial"):
            with self.subTest(origem=origem), self._pair() as pair:
                terminal, node = pair
                with subprocess.Popen(
                    [sys.executable, "-B", "-c", client_code, str(terminal.fileno())],
                    cwd=Path(__file__).parent, pass_fds=(terminal.fileno(),),
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                ) as proc:
                    try:
                        terminal.close()
                        node.settimeout(5)
                        node.sendall(data)
                        self.assertTrue(select.select([proc.stdout], [], [], 5)[0])
                        self.assertEqual(os.read(proc.stdout.fileno(), 1024), data)
                        proc.stdin.write(data)
                        proc.stdin.flush()
                        self.assertEqual(node.recv(1024), data)
                        if origem == "teclado":
                            proc.stdin.close()
                        else:
                            node.shutdown(socket.SHUT_WR)
                        self.assertEqual(proc.wait(timeout=5), 0)
                    finally:
                        if proc.poll() is None:
                            proc.kill()

    @staticmethod
    @contextmanager
    def _pair():
        terminal, node = socket.socketpair()
        with terminal, node:
            yield terminal, node

