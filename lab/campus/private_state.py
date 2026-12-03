"""Diretório local de segredos e backups. Requer semântica POSIX do Linux."""
import os
from pathlib import Path
import re
import stat


def state_root(path):
    if (os.name != "posix" or not path.is_absolute() or path == Path("/")
            or path.resolve() != path or path.parts[1] in {"mnt", "media", "dev", "sys", "proc"}):
        raise ValueError("Escolha um diretório absoluto e privado no filesystem local do Linux.")
    if any((p / ".git").exists() for p in (path, *path.parents)):
        raise ValueError("O estado privado deve ficar fora do Git.")

    # DrvFS/9p pode sintetizar modos POSIX. Considere a montagem mais específica.
    mount = None
    for entry in Path("/proc/self/mountinfo").read_text().splitlines():
        fields, kind = entry.split(" - ", 1)
        point = Path(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), fields.split()[4]))
        if path.is_relative_to(point) and (mount is None or len(point.parts) >= mount[0]):
            mount = (len(point.parts), kind.split()[0])
    if mount is None or mount[1] not in {"ext2", "ext3", "ext4", "xfs", "btrfs", "tmpfs", "overlay", "zfs", "f2fs"}:
        raise ValueError("Use um filesystem Linux local que preserve proprietário e modo POSIX.")

    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700 or info.st_uid != os.getuid():
        raise ValueError("O diretório de estado deve pertencer ao operador e ter modo 0700.")
    # Uma pasta 0700 em pai substituível por outra conta não protege o caminho
    # que o cliente SSH abrirá mais tarde. /tmp com sticky bit é permitido.
    for parent in path.parents:
        meta = parent.lstat()
        if meta.st_uid not in {0, os.getuid()} or (meta.st_mode & 0o022 and not meta.st_mode & stat.S_ISVTX):
            raise ValueError("Um ancestral do estado privado permite substituição por outra conta.")
    return path
