"""Matrícula por console confiável, ou console interativo de S1/S2. Python 3.12."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import selectors
import shlex
import subprocess
import stat
import sys
from uuid import UUID
import telnetlib
import time
from urllib.request import urlopen


def nodes(project):
    base = f"http://127.0.0.1:3080/v2/projects/{UUID(str(project))}"
    with urlopen(base, timeout=5) as response:
        meta = json.load(response)
    if meta.get("project_id") != str(project) or meta.get("name") != "Atlas-Galpao-S1-S2" or meta.get("status") != "opened":
        raise ValueError("Identidade do projeto aberto não confere.")
    with urlopen(base + "/nodes", timeout=5) as response:
        data = json.load(response)
    inventory = {n["name"]: n for n in data}
    for role in ("S1", "S2"):
        n = inventory.get(role, {})
        kernel = n.get("properties", {}).get("kernel_command_line", "").split()
        if (n.get("node_type") != "qemu" or n.get("compute_id") != "local"
                or n.get("console_type") != "telnet" or n.get("status") != "started"
                or "atlas.galpao=1" not in kernel or f"atlas.role={role}" not in kernel):
            raise ValueError(f"Identidade ou estado do convidado {role} não confere.")
    return inventory


def serial(node, command, timeout=20):
    if node["console_type"] != "telnet" or node["status"] != "started":
        raise ValueError("Console indisponível para o nó.")
    token = secrets.token_hex(8)
    begin, end = "__inicio" + token, "__fim" + token
    with telnetlib.Telnet("127.0.0.1", node["console"], timeout=4) as conn:
        conn.write(b"\r\n")
        time.sleep(.15)
        conn.read_very_eager()
        line = f"printf '\\n__inicio%s\\n' {token}; {command}; printf '\\n__fim%s\\n' {token}"
        conn.write(line.encode() + b"\n")
        out = conn.read_until(b"\n" + end.encode(), timeout=timeout).replace(b"\r", b"")
    _, found, selected = out.partition(b"\n" + begin.encode() + b"\n")
    if not found or b"\n"+end.encode() not in selected:
        raise ValueError("O console não confirmou a operação; verifique o boot da VM.")
    return selected.partition(b"\n"+end.encode())[0].decode().strip()


def enroll(project, backend):
    os.umask(0o077)
    backend = backend.absolute()
    backend.mkdir(mode=0o700, parents=True, exist_ok=True)
    if backend.is_symlink() or backend.stat().st_uid != os.geteuid() or backend.stat().st_mode & 0o077:
        raise ValueError("Diretório do backend precisa ser privado.")
    manifest = backend / "targets.json"
    keypath = backend / "client-rsa.pem"
    account_file = backend / "conta-netconf"
    for path in (account_file, keypath, manifest):
        if path.is_symlink():
            raise ValueError("Referência privada não deve ser um symlink.")
        if path.exists():
            st = path.stat()
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid() or stat.S_IMODE(st.st_mode) != 0o600:
                raise ValueError("Arquivo privado existente com dono ou modo incompatível.")
    if not account_file.exists():
        with account_file.open("x") as stream:
            print("galpao_" + secrets.token_hex(5), file=stream)
    account = account_file.read_text().strip()
    if not re.fullmatch("[a-z][a-z0-9_-]{0,30}", account):
        raise ValueError("Conta de automação inválida.")
    if not keypath.exists():
        subprocess.run(["ssh-keygen","-q","-N","","-t","rsa","-b","3072","-m","PEM",
                        "-f",str(keypath)],check=True)
    public = subprocess.check_output(["ssh-keygen", "-y", "-f", str(keypath)], text=True).strip()
    inventory = []
    targets = nodes(project)
    for index, name in enumerate(("S1", "S2"), 1):
        n = targets[name]
        guest = "python3 /opt/atlas/lab/gns3/linux/guest.py " + name
        host = serial(n, guest + " public")
        if not re.fullmatch(r"ecdsa-sha2-nistp256 [A-Za-z0-9+/=]+", host):
            raise ValueError(f"Falha na leitura da chave pública do console de {name}.")
        inventory.append(dict(name=name, ip=f"127.0.0.{index+1}", port=18830,
                              username=account, profile="ml-linux-switch", serial=f"ML-LNX-{index:03}",
                              key_path=str(keypath.resolve()), hostkey=host))
    if inventory[0]["hostkey"] == inventory[1]["hostkey"]:
        raise ValueError("Chaves dos switches idênticas; confira os overlays.")
    if manifest.exists() and json.loads(manifest.read_text()) != inventory:
        raise ValueError("Mudança de pin, identidade ou perfil. Confira os consoles.")
    for n in ("S1", "S2"):
        guest = "python3 /opt/atlas/lab/gns3/linux/guest.py " + n
        state = "/var/lib/atlas-gns3/"
        result = serial(targets[n], "printf '%s\\n' " + shlex.quote(public) + " | " + guest + " trust APP")
        if "registrada" not in result:
            raise ValueError("Matrícula da chave do backend recusada em " + n)
        cmd = ("umask 077; acct="+state+"conta-netconf; if test -e \"$acct\"; then "
               + "test \"$(cat \"$acct\")\" = "+shlex.quote(account)+"; else printf '%s\\n' "
               + shlex.quote(account)+" >\"$acct\"; fi && echo CONTA_OK")
        if "CONTA_OK" not in serial(targets[n], cmd):
            raise ValueError("Divergência de conta existente em " + n)
        ns = "mlnc-" + n.lower()
        if ":830 " not in serial(targets[n],"ip netns exec "+ns+" ss -lnt"):
            start = "nohup "+guest+" start >> "+state+"agente.log 2>&1 </dev/null &"
            serial(targets[n],"sh -c "+shlex.quote(start))
    temp = manifest.with_name(".targets-" + secrets.token_hex(8))
    with temp.open("x") as stream:
        json.dump(inventory, stream)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, manifest)
    print("S1/S2 matriculados por consoles independentes. Chave privada e manifesto no backend.")


def interagir(client):
    """Repassa bytes do console Linux, inclusive nomes de VLAN em UTF-8."""
    with selectors.DefaultSelector() as events:
        events.register(client, selectors.EVENT_READ, "serial")
        events.register(sys.stdin.buffer, selectors.EVENT_READ, "teclado")
        while True:
            for key, _ in events.select():
                if key.data == "teclado":
                    data = os.read(key.fd, 4096)
                    if not data:
                        return
                    client.write(data)
                else:
                    try:
                        data = client.read_eager()
                    except EOFError:
                        return
                    sys.stdout.buffer.write(data)
                    sys.stdout.buffer.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--projeto", required=True, type=UUID)
    parser.add_argument("--backend", type=Path)
    parser.add_argument("acao", choices=("matricular", "S1", "S2"))
    args = parser.parse_args()
    if args.acao == "matricular":
        if not args.backend:
            parser.error("Informe o diretório privado do backend")
        enroll(args.projeto, args.backend)
    else:
        n = nodes(args.projeto)[args.acao]
        if n["status"] != "started" or n["console_type"] != "telnet":
            raise SystemExit("Nó sem console serial disponível.")
        print(f"Atlas | Galpão Linux | {args.acao} | console serial GNS3", flush=True)
        with telnetlib.Telnet("127.0.0.1", n["console"]) as client:
            ns = "mlnc-" + args.acao.lower()
            view = ("clear\ntr ' ' '\\n' </proc/cmdline | grep '^atlas.role='\ndate -u +%Y-%m-%dT%H:%M:%SZ\n"
                    f"ip netns exec {ns} bridge vlan show\n"
                    f"ip netns exec {ns} sh -c 'for p in /sys/class/net/mlv*; do "
                    'echo "${p##*/} $(cat "$p/ifalias")"; done' + "'\n")
            client.write(view.encode())
            interagir(client)


if __name__ == "__main__":
    main()
