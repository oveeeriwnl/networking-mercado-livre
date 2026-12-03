"""Cenário público de quatro nós e credenciais exclusivas do operador WSL."""
from pathlib import Path
import json
import os
import re
import secrets
import stat

from lab.campus.campus import PARTS as ROLES, read as campus_design


class SetupError(ValueError):
    pass


def scenario(fixture=False):
    try:
        return campus_design(gns3_enabled=not fixture)
    except (ValueError, KeyError, OSError) as exc:
        raise SetupError(f"Confira o cenário local do campus: {exc}") from None


def state_dir():
    root = Path(os.environ.get("CAMPUS_STATE_DIR", Path.home() / ".local/state/ml-campus"))
    if os.name != "posix" or not root.is_absolute() or root.resolve() != root or str(root).startswith("/mnt/"):
        raise SetupError("Use um diretório absoluto e privado do filesystem Linux.")
    if any((p / ".git").exists() for p in (root, *root.parents)):
        raise SetupError("O estado privado deve ficar fora do Git.")
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise SetupError("O diretório privado deve pertencer ao operador, com modo 0700.")
    return root


def private_text(location):
    path = Path(location)
    if not path.is_absolute() or path.resolve() != path:
        raise SetupError("O caminho do arquivo privado precisa ser absoluto e sem links.")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "r", encoding="utf8") as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
            raise SetupError("Confira o proprietário e o modo 0600 do arquivo privado.")
        if info.st_size > 262144:
            raise SetupError("Arquivo de acesso maior do que o limite do laboratório.")
        return stream.read()


def operator_code():
    path = state_dir() / "operator-code"
    try:
        code = private_text(path).strip()
    except FileNotFoundError:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        except FileExistsError:
            code = private_text(path).strip()
            if len(code) < 32:
                raise SetupError("Arquivo de autorização em criação ou inválido.")
            return code
        code = secrets.token_urlsafe(32)
        with os.fdopen(fd, "w", encoding="ascii") as handle:
            handle.write(code + "\n")
            handle.flush()
            os.fsync(handle.fileno())
    if len(code) < 32:
        raise SetupError("Arquivo de autorização do operador inválido.")
    return code


def declared_serial(node):
    """Somente a série declarada segue para o inventário público local."""
    try:
        data = json.loads(private_text(state_dir() / "targets.json"))
        item = data.get(node["id"]) if isinstance(data, dict) else None
        serial = item.get("expected_serial") if isinstance(item, dict) else None
    except (OSError, ValueError):
        return None
    return serial if isinstance(serial, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,72}", serial) else None


def target(node, fixture=False):
    location = state_dir() / "targets.json"
    try:
        manifest = json.loads(private_text(location))
    except FileNotFoundError:
        raise SetupError("Credenciais e chave de host ainda não foram cadastradas para este cenário.") from None
    if not isinstance(manifest, dict) or set(manifest) - ROLES.keys():
        raise SetupError("Manifesto incompatível com o cenário Cisco.")
    entry = manifest.get(node["id"])
    required = {"username", "known_hosts", "password_file"}
    if (not isinstance(entry, dict) or not required <= entry.keys()
            or entry.keys() - (required | {"secret_file", "expected_serial"})):
        raise SetupError("Conclua o cadastro privado desta caixa antes da leitura.")
    try:
        password = private_text(entry["password_file"]).rstrip("\r\n")
        secret = private_text(entry["secret_file"]).rstrip("\r\n") if entry.get("secret_file") else ""
        private_text(entry["known_hosts"])
    except (OSError, TypeError):
        raise SetupError("Confira os arquivos privados e o pin SSH cadastrados.") from None
    if not password or not isinstance(entry["username"], str) or not entry["username"]:
        raise SetupError("Dados de acesso incompletos.")
    return dict(node, port=22, mgmt_vlan=node.get("mgmt_vlan", 1), username=entry["username"], password=password, secret=secret,
                known_hosts=entry["known_hosts"], expected_serial=entry.get("expected_serial", ""),
                evidence_type="fixture" if fixture else "lab", fixture=fixture)
