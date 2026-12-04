"""Integração HTTP do broker com dois servidores descartáveis em loopback.

O backend de teste não implementa CLI, aplicação ou backup. As decisões do
Windows sobre a titularidade dos sockets são injetadas; estes testes cobrem
o transporte do broker, sem certificar TokenUser ou o relay do WSL.
"""
from contextlib import ExitStack, contextmanager
from email.message import Message
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from secrets import token_hex
import threading
import unittest
from unittest.mock import Mock

from tools.atlas_windows_broker import BrokerServer, WinPeers


TARGET = "/api/nodes/core-01/read"
DOWNLOAD = "/api/nodes/core-01/backups/sintetico/download"
ATTACHMENT = b"\x00\xfd\x80\xff\r\nfixture\x00\x01"


class SyntheticApp(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def dispatch(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.received.append((self.command, self.path, self.headers, body))
        status = 200
        headers = []
        payload = b'{"source":"fixture"}'
        if self.path == DOWNLOAD:
            payload = ATTACHMENT
            headers += [("Content-Type", "application/octet-stream"),
                        ("Content-Disposition", 'attachment; filename="fixture.bin"')]
        elif self.path in ("/entrar", "/banca/operador", "/fixture-externo"):
            status = 302
            target = {"/entrar": "/#bancada", "/banca/operador": self.server.public + "/#bancada",
                      "/fixture-externo": "https://example.invalid/"}[self.path]
            headers.append(("Location", target))
        else:
            headers.append(("Content-Type", "application/json"))
        self.send_response(status)
        for key, value in headers:
            self.send_header(key, value)
        self.send_header("Set-Cookie", "qa_a=one; Path=/; HttpOnly")
        self.send_header("Set-Cookie", "qa_b=two; Path=/; SameSite=Strict")
        self.send_header("X-Atlas-Local-Broker", "cabecalho-de-resposta-sintetico")
        self.send_header("Connection", "X-QA-Hop, close")
        self.send_header("X-QA-Hop", "somente-no-enlace")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    do_GET = do_POST = do_HEAD = dispatch


@contextmanager
def listening(server):
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


class WindowsPeerPolicyTests(unittest.TestCase):
    def test_sid_diferente_e_troca_de_proprietario_fecham_o_handle(self):
        # Exercita a lógica que consome o resultado Win32, sem ler tokens do host.
        for behavior, returned_sid, pids in (
            ("outro SID", b"conta-B", [101]),
            ("proprietário mudou", b"conta-A", [101, 202]),
        ):
            with self.subTest(behavior=behavior):
                peers = object.__new__(WinPeers)
                peers.account = b"conta-A"
                peers._owner = Mock(side_effect=pids)
                peers.open_process = Mock(return_value=19)
                peers.close = Mock()
                peers._sid = Mock(return_value=returned_sid)
                connection = Mock()
                connection.getpeername.return_value = ("127.0.0.1", 61401)
                connection.getsockname.return_value = ("127.0.0.1", 61402)
                self.assertFalse(peers.client(connection))
                peers.close.assert_called_once_with(19)
                peers._sid.assert_called_once_with(19)

    def test_relay_precisa_da_conta_e_da_imagem_previstas(self):
        for sid, image, accepted in ((b"B", "wslrelay", False), (b"A", "outro", False), (b"A", "wslrelay", True)):
            with self.subTest(sid=sid, image=image):
                peers = object.__new__(WinPeers)
                peers.account = b"A"
                peers.relays = {"wslrelay"}
                peers._owner = Mock(return_value=101)
                peers.open_process = Mock(return_value=19)
                peers.close = Mock()
                peers._sid = Mock(return_value=sid)
                peers._image = Mock(return_value=image)
                self.assertEqual(peers.backend(Mock()), accepted)
                peers.close.assert_called_once_with(19)

    def test_peer_fora_de_loopback_e_rejeitado_sem_consultar_tabela(self):
        peers = object.__new__(WinPeers)
        peers.table = Mock()
        self.assertIsNone(peers._owner(("192.0.2.1", 61401), ("127.0.0.1", 61402)))
        peers.table.assert_not_called()


class LocalTransportTests(unittest.TestCase):
    def setUp(self):
        self.resources = ExitStack()
        self.addCleanup(self.resources.close)
        self.backend = self.resources.enter_context(listening(ThreadingHTTPServer(("127.0.0.1", 0), SyntheticApp)))
        self.backend.received = []
        self.key = token_hex(32)
        self.allow_peer = True
        self.allow_backend = True
        broker = BrokerServer(("127.0.0.1", 0), self.backend.server_port, self.key,
                              peer_check=lambda sock: self.allow_peer,
                              backend_check=lambda sock: self.allow_backend)
        self.broker = self.resources.enter_context(listening(broker))
        self.public_host = "127.0.0.1:" + str(self.broker.server_port)
        self.public = self.backend.public = "http://" + self.public_host

    def request(self, method, path="/api/session", headers=None, body=None):
        # Cada teste cria sua própria conexão. Redirecionamentos não são seguidos.
        client = HTTPConnection("127.0.0.1", self.broker.server_port, timeout=3)
        try:
            client.request(method, path, body=body, headers=headers or {})
            response = client.getresponse()
            payload = response.read()
            return response.status, response.headers, payload
        finally:
            client.close()

    def test_get_sem_origem_preserva_host_e_duas_cookies_distintas(self):
        status, response, body = self.request("GET", headers={"X-Descartar-Fixture": "exemplo"})
        self.assertEqual(status, 200)
        self.assertEqual(body, b'{"source":"fixture"}')
        method, target, seen, _ = self.backend.received[0]
        self.assertEqual((method, target), ("GET", "/api/session"))
        self.assertEqual(seen["Host"], self.public_host)
        self.assertIsNone(seen["X-Descartar-Fixture"])
        self.assertTrue(seen.get_all("X-Atlas-Local-Broker") == [self.key])
        self.assertEqual(response.get_all("Set-Cookie"),
                         ["qa_a=one; Path=/; HttpOnly", "qa_b=two; Path=/; SameSite=Strict"])
        self.assertIsNone(response["X-Atlas-Local-Broker"])
        self.assertIsNone(response["X-QA-Hop"])

    def test_head_sem_origem_nao_retornou_corpo(self):
        status, _, body = self.request("HEAD")
        self.assertEqual((status, body), (200, b""))
        self.assertEqual(self.backend.received[0][0], "HEAD")

    def test_post_de_leitura_preserva_origem_csrf_cookie_e_corpo(self):
        headers = {"Origin": self.public, "Content-Type": "application/json",
                   "X-NOC-Token": "csrf-sintetico", "Cookie": "qa_a=one; qa_b=two"}
        status, _, _ = self.request("POST", TARGET, headers, b"{}")
        self.assertEqual(status, 200)
        method, target, seen, body = self.backend.received[0]
        self.assertEqual((method, target, body), ("POST", TARGET, b"{}"))
        self.assertEqual(seen["Host"], self.public_host)
        for key in headers:
            self.assertEqual(seen[key], headers[key])

    def test_anexo_sintetico_preserva_bytes_incluindo_nul(self):
        status, response, body = self.request("POST", DOWNLOAD, {"Origin": self.public,
            "X-NOC-Token": "csrf-sintetico", "Content-Type": "application/json"}, b"{}")
        self.assertEqual((status, body), (200, ATTACHMENT))
        self.assertEqual(response["Content-Type"], "application/octet-stream")
        self.assertEqual(response["Content-Disposition"], 'attachment; filename="fixture.bin"')

    def test_redirecionamentos_publicos_e_relativos(self):
        for initial, target in (("/entrar", "/#bancada"), ("/banca/operador", self.public + "/#bancada")):
            with self.subTest(initial=initial):
                status, reply, _ = self.request("GET", initial)
                self.assertEqual(status, 302)
                self.assertEqual(reply["Location"], target)
        self.assertEqual(len(self.backend.received), 2)

    def test_redirecionamento_externo_bloqueado_antes_de_entregar_location(self):
        status, response, _ = self.request("GET", "/fixture-externo")
        self.assertGreaterEqual(status, 400)
        self.assertIsNone(response["Location"])

    def test_cabecalhos_reservados_do_cliente_rejeitados_antes_do_backend(self):
        for key in ("X-Atlas-Local-Broker", "X-Atlas-Outro", "Forwarded", "X-Forwarded-For"):
            with self.subTest(key=key):
                status, _, _ = self.request("GET", headers={key: "fixture"})
                self.assertEqual(status, 403)
        self.assertEqual(self.backend.received, [])

    def test_origem_divergente_e_post_sem_origem_nao_chegam_ao_backend(self):
        for headers in ({"Origin": "https://example.invalid"}, {}):
            with self.subTest(headers=headers):
                status, _, _ = self.request("POST", TARGET, headers, b"{}")
                self.assertEqual(status, 403)
        self.assertEqual(self.backend.received, [])

    def test_host_externo_no_cabecalho_nao_chega_ao_backend(self):
        status, _, _ = self.request("GET", headers={"Host": "example.invalid"})
        self.assertIn(status, {400, 403, 421})
        self.assertEqual(self.backend.received, [])

    def test_decisao_de_rejeitar_o_cliente_bloqueia_a_requisicao(self):
        self.allow_peer = False
        self.assertEqual(self.request("GET")[0], 403)
        self.assertEqual(self.backend.received, [])

    def test_backend_sem_prova_nao_recebe_requisicao_http(self):
        self.allow_backend = False
        status, _, _ = self.request("GET")
        self.assertGreaterEqual(status, 400)
        self.assertEqual(self.backend.received, [])

    def test_metodo_nao_suportado(self):
        self.assertIn(self.request("TRACE")[0], {405, 501})
        self.assertEqual(self.backend.received, [])

    def test_framing_ambiguo_e_rejeitado_em_memoria(self):
        # Testa o handler real com cabeçalhos já parseados. Não transmite
        # mensagens malformadas, nem cria uma segunda mensagem no corpo.
        for framing in ((("Content-Length", "0"), ("Content-Length", "0")),
                        (("Content-Length", "0"), ("Transfer-Encoding", "chunked"))):
            with self.subTest(framing=framing):
                headers = Message()
                for name, value in (("Host", self.public_host), ("Origin", self.public), *framing):
                    headers[name] = value
                cls = self.broker.RequestHandlerClass
                handler = object.__new__(cls)
                handler.server, handler.connection = self.broker, self.broker.socket
                handler.client_address = ("127.0.0.1", 55555)
                handler.command, handler.path = "POST", TARGET
                handler.request_version = "HTTP/1.1"
                handler.requestline = "POST " + TARGET + " HTTP/1.1"
                handler.close_connection = True
                handler.headers, handler.rfile, handler.wfile = headers, BytesIO(), BytesIO()
                handler.do_POST()
                self.assertEqual(handler.wfile.getvalue().split(b" ", 2)[1], b"400")
        self.assertEqual(self.backend.received, [])


if __name__ == "__main__":
    unittest.main()
