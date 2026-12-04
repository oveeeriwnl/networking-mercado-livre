"""Extremidade local do cabo UDP do MGMT-ATLAS no namespace privado do compute."""
import fcntl
import os
from pathlib import Path
import select
import socket
import subprocess
import json
import struct

def main():
    # A interface TAP deve ter sido criada com o usuário do compute como dono.
    # Exigir namespace diferente do PID 1 impede abrir a TAP na rede principal.
    links = {r["ifname"] for r in json.loads(subprocess.check_output(["ip", "-j", "link"]))}
    if "atlas-mgmt" not in links or links - {"lo", "atlas-mgmt", "ip_vti0"}:
        raise SystemExit("O namespace deve conter somente loopback e a TAP dedicada.")
    fd = os.open("/dev/net/tun", os.O_RDWR)
    try:
        fcntl.ioctl(fd, 0x400454CA, struct.pack("16sH", b"atlas-mgmt", 0x0002 | 0x1000))
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(("127.0.0.1", 18840))
            sock.connect(("127.0.0.1", 18841))
            while True:
                readable, _, _ = select.select([fd, sock], [], [])
                if fd in readable:
                    frame = os.read(fd, 65535)
                    try:
                        sock.send(frame)
                    except ConnectionRefusedError:
                        pass
                if sock in readable:
                    try:
                        frame = sock.recv(65535)
                    except ConnectionRefusedError:
                        continue
                    if len(frame) >= 14:
                        os.write(fd, frame)
    finally:
        os.close(fd)


if __name__ == "__main__":
    main()
