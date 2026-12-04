"""Fixa a chave pública RSA lida no console do switch IOL deste lab."""
from pathlib import Path
import os
import subprocess
import sys

ROOT = Path.home() / ".local/state/ml-candidato"
DEST = ROOT / "known_hosts"


def main():
    if ROOT.is_symlink() or ROOT.stat().st_uid != os.getuid() or ROOT.stat().st_mode & 0o077:
        sys.exit("Verifique titular e acesso 0700 ao diretório privado do lab.")
    print("Cole apenas os dígitos hexadecimais do Key Data de ML-HOST, do console. Termine com Ctrl+D.")
    der = bytes.fromhex(sys.stdin.read(32768))
    pem = subprocess.run(["openssl", "pkey", "-pubin", "-inform", "DER", "-pubout"],
                         input=der, capture_output=True, check=True).stdout
    key = subprocess.run(["ssh-keygen", "-i", "-m", "PKCS8", "-f", "/dev/stdin"],
                         input=pem, capture_output=True, check=True).stdout.decode().strip()
    if not key.startswith("ssh-rsa "):
        sys.exit("A chave do console precisa ser RSA.")
    record = f"172.31.249.10 {key}\n"
    os.umask(0o077)
    try:
        with DEST.open("x") as output:
            output.write(record)
    except FileExistsError:
        if DEST.read_text() != record:
            sys.exit("A chave diverge da chave já fixada. Confirme a identidade no console e investigue.")
    subprocess.run(["ssh-keygen", "-lf", str(DEST)], check=True)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError):
        sys.exit("Falha ao importar a chave pública RSA. Revise o Key Data completo e as ferramentas.")
