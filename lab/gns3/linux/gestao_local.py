"""Transporta bytes SSH entre o portal e apenas os dois agentes NETCONF do projeto."""
import argparse
import asyncio
import os
from pathlib import Path
import stat

PORT = 18830
SERVERS = (("s1", "127.0.0.2", "198.18.68.2"),
           ("s2", "127.0.0.3", "198.18.68.3"))


async def relay(reader, writer, connect):
    outgoing = None
    async def copy(source, destination):
        while block := await source.read(65536):
            destination.write(block)
            await destination.drain()
        if destination.can_write_eof():
            destination.write_eof()
    try:
        upstream, outgoing = await asyncio.wait_for(connect(), timeout=5)
        await asyncio.wait_for(asyncio.gather(copy(reader, outgoing), copy(upstream, writer)), 180)
    except (OSError, TimeoutError, ConnectionError):
        pass
    finally:
        for stream in (outgoing, writer):
            if stream:
                stream.close()


async def run(mode, directory):
    os.umask(0o077)
    details = directory.stat()
    if details.st_uid != os.geteuid() or stat.S_IMODE(details.st_mode) != 0o700:
        raise SystemExit("Diretório dos sockets deve pertencer ao usuário com modo 0700.")
    servers = []
    for name, loopback, address in SERVERS:
        path = directory / (name + ".sock")
        if mode == "portal":
            async def connect(path=path):
                return await asyncio.open_unix_connection(str(path))
            server = await asyncio.start_server(lambda r,w,c=connect: relay(r,w,c), loopback, PORT)
        else:
            async def connect(ip=address):
                return await asyncio.open_connection(ip, 830)
            server = await asyncio.start_unix_server(lambda r,w,c=connect: relay(r,w,c), path=str(path))
        servers.append(server)
    await asyncio.gather(*(server.serve_forever() for server in servers))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("modo", choices=("portal", "compute"))
    parser.add_argument("--diretorio", type=Path, default=Path.home()/".local/share/atlas-galpao-banca/sockets")
    args = parser.parse_args()
    asyncio.run(run(args.modo, args.diretorio))
