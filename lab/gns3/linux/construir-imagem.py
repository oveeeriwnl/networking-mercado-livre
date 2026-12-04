#!/usr/bin/env python3
"""Constrói mídia livre de teste para os nós QEMU do projeto Atlas-Linux.gns3."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile

PACKAGE_DIR = Path(__file__).resolve().parent
REPO = PACKAGE_DIR.parents[2]
MINIROOT = "https://dl-cdn.alpinelinux.org/alpine/v3.22/releases/x86_64/alpine-minirootfs-3.22.8-x86_64.tar.gz"
ROOT_SHA = "2d7f46af9b7e86ad64ebeba3fe9b75b62dd5b259e708afb2ab21268f627696e5"
WHEEL = ("https://files.pythonhosted.org/packages/5b/7c/c0c06d1696b03b901fa5a854b03e16f35"
         "c5c5cc8f00a0f43217dc467cd39/ncclient-0.7.1-py3-none-any.whl")
WHEEL_SHA = "47beeeee6074bd70a9215c4d353b51c7237af3c5c15269d81692810f2aa15147"
PACKAGES = ("linux-virt kmod iproute2 util-linux-misc blkid iputils-ping openssh-keygen "
            "openssh-client-default python3 py3-flask py3-paramiko py3-lxml py3-six "
            "curl tcpdump e2fsprogs").split()


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def digest(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def download(url, path, expected):
    with urlopen(url, timeout=90) as src, path.open("xb") as dest:
        shutil.copyfileobj(src, dest)
    if digest(path) != expected:
        raise ValueError(f"SHA-256 divergente em {path.name}.")


def namespace(root, *args, **kwargs):
    return run("unshare", "--user", "--map-root-user", "--mount", "--pid", "--fork",
               "chroot", str(root), *args, **kwargs)


def prepare(root, work):
    archive = work / "alpine.tgz"
    wheel = work / "ncclient.whl"
    download(MINIROOT, archive, ROOT_SHA)
    download(WHEEL, wheel, WHEEL_SHA)
    root.mkdir()
    run("tar", "--no-same-owner", "-xzf", archive, "-C", root)
    # APK 2.14 descompacta pacotes assinados na árvore do guest sob um único UID.
    (root / "dev/null").touch()
    shutil.copyfile("/etc/resolv.conf", root / "etc/resolv.conf")
    namespace(root, "/sbin/apk", "add", "--no-cache", "--no-scripts", "--no-chown", *PACKAGES)
    (root / "etc/resolv.conf").write_text("# Gerência isolada do laboratório.\n")
    with ZipFile(wheel) as source:
        source.extractall(next(root.glob("usr/lib/python3.*/site-packages")))
    versions = namespace(root, "python3", "-B", "-c",
        'import json,flask,ncclient.manager,lxml.etree,paramiko;from importlib.metadata import version;'
        'print(json.dumps({k:version(k) for k in ("Flask","ncclient","paramiko","lxml")}))',
        text=True, capture_output=True)
    installed = namespace(root, "/sbin/apk", "info", "-v", text=True, capture_output=True)
    return json.loads(versions.stdout), sorted(installed.stdout.splitlines())


def payload(root):
    files = [
        "lab/gns3/linux/guest.py", "lab/gns3/linux/aceitar.py",
        "lab/netconf/server.py", "lab/netconf/model.py", "lab/netconf/dataplane.py",
        "lab/netconf/ml-linux-switch.yang",
        "noc/app.py", "noc/backups.py", "noc/compare.py", "noc/inventory.py", "noc/junos.py",
        "noc/links.py", "noc/model.py", "noc/protocol.py",
    ]
    for pattern in ("noc/templates/*.html", "noc/static/*.js", "noc/static/*.css"):
        files.extend(path.relative_to(REPO).as_posix() for path in sorted(REPO.glob(pattern)))
    for rel in files:
        source = REPO / rel
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"Arquivo ausente ou indireto na aplicação: {rel}.")
        dest = root / "opt/atlas" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        dest.chmod(0o644)
    init = root / "init"
    init.write_bytes((PACKAGE_DIR / "init-guest.sh").read_bytes().replace(b"\r\n", b"\n"))
    init.chmod(0o755)


def pack(root, dest):
    """Arquivo newc com UID/GID do guest. Nenhum device precisa ser criado no builder."""
    with dest.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=2, mtime=0) as out:
        position = 0
        def emit(chunk):
            nonlocal position
            out.write(chunk)
            position += len(chunk)
        def entry(inode, name, mode, data=b"", major=0, minor=0):
            encoded = name.encode() + b"\0"
            fields = [inode, mode, 0, 0, 1, 0, len(data), 0, 0, major, minor, len(encoded), 0]
            emit(b"070701" + b"".join(f"{v:08x}".encode() for v in fields) + encoded)
            emit(b"\0" * (-position % 4))
            emit(data)
            emit(b"\0" * (-position % 4))
        inode = 0
        for path in sorted(root.rglob("*")):
            rel = path.relative_to(root).as_posix()
            if rel.startswith("boot/") or "__pycache__" in path.parts or rel in {"dev/null","dev/console"}:
                continue
            inode += 1
            mode = path.lstat().st_mode
            if stat.S_ISDIR(mode):
                data = b""
            elif stat.S_ISLNK(mode):
                data = os.readlink(path).encode()
            elif stat.S_ISREG(mode):
                data = path.read_bytes()
            else:
                raise RuntimeError("Entrada inesperada no minirootfs: " + rel)
            entry(inode, rel, mode, data)
        entry(inode+1, "dev/console", stat.S_IFCHR | 0o600, major=5, minor=1)
        entry(inode+2, "dev/null", stat.S_IFCHR | 0o666, major=1, minor=3)
        entry(inode+3, "TRAILER!!!", 0)
        emit(b"\0" * (-position % 512))


def build(output, qemu_img):
    root = output.resolve()
    if root == REPO or REPO in root.parents:
        raise ValueError("Use um diretório novo fora do repositório para a mídia privada.")
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    manifest = {"alpine": "3.22.8", "arch": "x86_64", "minirootfs_sha256": ROOT_SHA,
                "ncclient_wheel_sha256": WHEEL_SHA}
    with tempfile.TemporaryDirectory(dir=root) as temp:
        work = Path(temp)
        tree = work / "rootfs"
        manifest["python_packages"], manifest["apk"] = prepare(tree, work)
        payload(tree)
        kernel = root / "atlas-vmlinuz"
        shutil.copyfile(tree / "boot/vmlinuz-virt", kernel)
        manifest["kernel_release"] = next((tree / "lib/modules").iterdir()).name
        archive = root / "atlas-initrd.gz"
        pack(tree, archive)
        raw = work / "estado.raw"
        with raw.open("xb") as disk:
            disk.truncate(64 * 1024**2)
        run("mkfs.ext4", "-q", "-F", "-m", "0", "-L", "ATLAS_STATE", raw)
        state = root / "atlas-state.qcow2"
        run(qemu_img, "convert", "-f", "raw", "-O", "qcow2", raw, state)
        run(qemu_img, "check", state)
        manifest["files"] = {p.name: {"sha256": digest(p), "bytes": p.stat().st_size}
                             for p in (kernel, archive, state)}
    (root / "manifesto.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Mídia e manifesto em {root}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destino", type=Path, help="Diretório novo, dedicado e fora do Git")
    parser.add_argument("--qemu-img", default="qemu-img", help="Executável qemu-img do compute")
    args = parser.parse_args()
    if sys.platform != "linux" or os.uname().machine != "x86_64" or os.geteuid() == 0:
        parser.error("Execute em Linux x86_64 como usuário comum com user namespaces.")
    os.umask(0o077)
    build(args.destino, args.qemu_img)


if __name__ == "__main__":
    main()
