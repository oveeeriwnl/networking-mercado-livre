"""Cenário público de quatro nós e credenciais exclusivas do operador WSL."""
from contextlib import ExitStack
from pathlib import Path
import json
import os
import re
import secrets
import stat

from paramiko import HostKeys
from paramiko.hostkeys import HostKeyEntry

from lab.campus.private_state import state_root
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
    try:
        return state_root(root)
    except (ValueError, OSError, RuntimeError):
        raise SetupError("Use um estado 0700 do operador, em filesystem Linux privado, fora de Git.") from None


def private_text(location, root=None):
    root = state_dir() if root is None else root
    path = Path(location)
    if not path.is_absolute() or not path.is_relative_to(root) or ".." in path.parts or path == root:
        raise SetupError("A referência precisa estar dentro do diretório privado deste portal.")
    parts = path.relative_to(root).parts
    flags = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW
    with ExitStack() as stack:
        parent = os.open(root, flags)
        stack.callback(os.close, parent)
        device = os.fstat(parent).st_dev
        for name in parts[:-1]:
            parent = os.open(name, flags, dir_fd=parent)
            stack.callback(os.close, parent)
            info = os.fstat(parent)
            if info.st_dev != device or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
                raise SetupError("Use subdiretórios 0700 do operador no mesmo filesystem do cadastro.")
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        stream = stack.enter_context(os.fdopen(fd, "rb"))
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_dev != device or info.st_nlink != 1
                or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600):
            raise SetupError("Use arquivos regulares 0600 do operador, sem links.")
        data = stream.read(262145)
        if len(data) > 262144:
            raise SetupError("Arquivo de acesso maior do que o limite do laboratório.")
        return data.decode("utf8")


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


def ios_state_dir():
    """O modo integrado requer uma matrícula Cisco explícita, separada do estado da banca."""
    value = os.environ.get("CAMPUS_IOS_STATE_DIR")
    if not value:
        raise SetupError("Cisco sem matrícula neste Site. Abra a ficha do equipamento e confira o preparo do acesso SSH de laboratório.")
    path = Path(value)
    try:
        if not path.is_dir() or (path / ".campus-fixture").exists():
            raise ValueError()
        return state_root(path)
    except (ValueError, OSError, RuntimeError):
        raise SetupError("Matrícula IOS indisponível. Confira o diretório privado do laboratório Cisco.") from None


def ios_registration(node):
    """Estado do cadastro, sem conectar ao equipamento ou carregar sua senha."""
    try:
        root = ios_state_dir()
        data = json.loads(private_text(root / "targets.json", root))
        entry = data.get(node["id"]) if isinstance(data, dict) else None
        required = ("username", "known_hosts", "password_file")
        if not isinstance(entry, dict) or not all(isinstance(entry.get(k), str) and entry[k] for k in required):
            return "unavailable", None
        serial = entry.get("expected_serial")
        if serial and (not isinstance(serial, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,72}", serial)):
            return "unavailable", None
        return "enrolled", serial or None
    except (ValueError, OSError):
        return "unavailable", None


def declared_serial(node):
    """Somente a série declarada segue para o inventário público local."""
    try:
        data = json.loads(private_text(state_dir() / "targets.json"))
        item = data.get(node["id"]) if isinstance(data, dict) else None
        serial = item.get("expected_serial") if isinstance(item, dict) else None
    except (OSError, ValueError):
        return None
    return serial if isinstance(serial, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,72}", serial) else None


def target(node, fixture=False, *, root=None):
    approved = next((n for n in scenario(fixture=fixture)["nodes"]
                     if isinstance(node, dict) and n["id"] == node.get("id")), None)
    if approved is None or any(approved.get(k) != node.get(k) for k in ("ip", "role", "port", "mgmt_vlan")):
        raise SetupError("Equipamento fora do cenário local aprovado.")
    root = state_dir() if root is None else root
    try:
        manifest = json.loads(private_text(root / "targets.json", root))
    except FileNotFoundError:
        raise SetupError("Credenciais e chave de host ainda não foram cadastradas para este cenário.") from None
    except (OSError, ValueError):
        raise SetupError("Confira o formato, a localização e as permissões do cadastro privado.") from None
    if not isinstance(manifest, dict) or set(manifest) - ROLES.keys():
        raise SetupError("Manifesto incompatível com o cenário Cisco.")
    entry = manifest.get(approved["id"])
    required = {"username", "known_hosts", "password_file"}
    if (not isinstance(entry, dict) or not required <= entry.keys()
            or entry.keys() - (required | {"secret_file", "expected_serial"})):
        raise SetupError("Conclua o cadastro privado desta caixa antes da leitura.")
    username = entry["username"]
    serial = entry.get("expected_serial", "")
    if (not isinstance(username, str) or not username.strip() or len(username) > 128
            or not username.isprintable() or not isinstance(serial, str)
            or (serial and not re.fullmatch(r"[A-Za-z0-9_.:-]{1,72}", serial))):
        raise SetupError("Confira usuário e série declarada no cadastro da caixa.")
    try:
        def reference(field):
            path = Path(entry[field])
            relative = path.relative_to(root)
            if (not relative.parts or relative.parts[0] in {"targets.json", "operator-code", "backups", "fixture-ios", "aprovacoes"}
                    or relative.parts[0].startswith(".")):
                raise SetupError("Use uma referência de autenticação dedicada.")
            return private_text(path, root)

        if entry["known_hosts"] in (entry["password_file"], entry.get("secret_file")):
            raise SetupError("Use arquivos distintos para o pin SSH e as senhas.")
        # Valide o pin do endpoint antes de ler a senha deste perfil.
        keys = HostKeys()
        for line in reference("known_hosts").splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                columns = line.split()
                if len(columns) < 3 or not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", columns[2]):
                    raise SetupError("Formato do pin SSH inválido.")
                pin = HostKeyEntry.from_line(" ".join(columns[:3]))
                if pin and pin.key:
                    for host in pin.hostnames:
                        keys.add(host, pin.key.get_name(), pin.key)
        host = approved["ip"] if approved["port"] == 22 else f"[{approved['ip']}]:{approved['port']}"
        if not keys.lookup(host):
            raise SetupError("O arquivo de pins não identifica o endpoint desta caixa.")
        password = reference("password_file").rstrip("\r\n")
        secret = reference("secret_file").rstrip("\r\n") if entry.get("secret_file") else ""
        if (not password or (entry.get("secret_file") and not secret)
                or any(c in password + secret for c in "\r\n\x00")):
            raise SetupError("Guarde cada senha em arquivo próprio de uma linha.")
    except SetupError:
        raise
    except Exception:
        # Parsers de known_hosts podem incluir a linha original na exceção.
        raise SetupError("Confira os arquivos privados e o pin SSH cadastrados.") from None
    return dict(approved, username=username, password=password, secret=secret,
                mgmt_vlan=approved.get("mgmt_vlan", 1), known_hosts=entry["known_hosts"],
                expected_serial=serial, evidence_type="fixture" if fixture else "lab", fixture=fixture)
