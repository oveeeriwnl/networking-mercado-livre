"""Relay do laboratório: um único endereço de escuta e um único PTX de destino."""
import ipaddress
import os
import pwd
import selectors
import socket
import socketserver
import sys
import threading

BIND = ("198.18.68.1", 1830)
GUEST = ("192.0.2.1", 830)
ORIGENS = ipaddress.ip_network("198.18.68.0/29")


class Relay(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self):
        self.slots = threading.BoundedSemaphore(8)
        super().__init__(BIND, Conexao)

    def verify_request(self, request, peer):
        return ipaddress.ip_address(peer[0]) in ORIGENS and self.slots.acquire(False)

    def process_request_thread(self, request, peer):
        try:
            super().process_request_thread(request, peer)
        finally:
            self.slots.release()


class Conexao(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            with socket.create_connection(GUEST, timeout=8) as guest, selectors.DefaultSelector() as poll:
                guest.settimeout(20)
                self.request.settimeout(20)
                poll.register(guest, selectors.EVENT_READ, self.request)
                poll.register(self.request, selectors.EVENT_READ, guest)
                while poll.get_map():
                    eventos = poll.select(150)
                    if not eventos:
                        return
                    for evento, _ in eventos:
                        dados = evento.fileobj.recv(65536)
                        if dados:
                            evento.data.sendall(dados)
                        else:
                            poll.unregister(evento.fileobj)
                            evento.data.shutdown(socket.SHUT_WR)
        except OSError:
            return


if __name__ == "__main__":
    # O socket de escuta pertence à rede do painel. Após setns, toda saída
    # pertence à rede privada da VM. Só o processo de relay muda de namespace.
    with Relay() as server:
        with open(f"/proc/{int(sys.argv[1])}/ns/net", "rb") as namespace:
            os.setns(namespace.fileno(), os.CLONE_NEWNET)
        conta = pwd.getpwnam("nobody")
        os.setgroups([])
        os.setgid(conta.pw_gid)
        os.setuid(conta.pw_uid)
        server.serve_forever()
