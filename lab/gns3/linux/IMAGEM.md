# Mídia Linux para o Atlas no GNS3

O projeto `Atlas-Linux.gns3` inicia cinco VMs QEMU x86_64 a partir do mesmo kernel e initramfs. A aplicação Flask, o cliente NETCONF e o agente que configura a bridge Linux estão no initramfs. Cada nó grava suas chaves e o estado da aplicação no próprio clone do disco de dados.

## Construir no compute Linux

No **Bash de um Linux x86_64**, entre na raiz do clone como usuário comum. Reserve cerca de 500 MiB durante a construção. O comando requer Python 3.11 ou mais recente, `tar`, `unshare`, `chroot`, `mkfs.ext4` e `qemu-img`. O kernel do *builder* precisa permitir user namespaces sem privilégio. O preparo consulta HTTPS em `dl-cdn.alpinelinux.org` e `files.pythonhosted.org`. O guest usa apenas seus cabos de laboratório.

```bash
command -v python3 tar unshare chroot mkfs.ext4 qemu-img
unshare --user --map-root-user --mount --pid --fork id -u
python3 lab/gns3/linux/construir-imagem.py "$HOME/atlas-gns3-midia"
```

O segundo comando imprime `0` dentro do namespace descartável. Se falhar com `Operation not permitted`, use um compute Linux de laboratório que já permita user namespaces. O construtor recusa execução como root e requer um diretório de saída novo fora do Git. Se o compute fornecer um `qemu-img` local, informe `--qemu-img /caminho/para/qemu-img`.

| Arquivo de saída | Uso no compute que executará o projeto |
|---|---|
| `atlas-vmlinuz` | Kernel Alpine `linux-virt` comum aos cinco nós. |
| `atlas-initrd.gz` | Filesystem da VM em RAM e fontes selecionadas do clone em `/opt/atlas`. |
| `atlas-state.qcow2` | Base virtio de 64 MiB virtuais. Contém ext4, rótulo `ATLAS_STATE`, inicialmente vazio. |
| `manifesto.json` | Versões do kernel e dos pacotes instalados, tamanhos e SHA-256 dos três arquivos. Guarde com a evidência do ensaio. |

Copie os **três arquivos de mídia** pelos meios locais do seu compute para o diretório de imagens **QEMU** configurado no servidor GNS3. Conserve os nomes da tabela. Confira a integridade no destino antes de abrir o projeto. No exemplo, defina `IMAGENS` para o diretório QEMU efetivo.

```bash
MIDIA="$HOME/atlas-gns3-midia"
: "${IMAGENS:?Defina IMAGENS com o diretório QEMU do compute de laboratório}"
cp --no-clobber "$MIDIA"/atlas-{vmlinuz,initrd.gz,state.qcow2} "$IMAGENS"/
python3 - "$MIDIA/manifesto.json" "$IMAGENS" <<'PY'
import hashlib, json, pathlib, sys
manifest = json.loads(pathlib.Path(sys.argv[1]).read_text())
for name, meta in manifest["files"].items():
    path = pathlib.Path(sys.argv[2]) / name
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != meta["sha256"]:
        raise SystemExit(f"Arquivo divergente no compute: {name}")
    print(name, actual)
PY
```

Um arquivo pré-existente com hash divergente requer um diretório dedicado de imagens no compute de teste. Não sobrescreva a mídia de outros projetos.

## Boot e persistência

O projeto fornece um papel único por VM pela linha do kernel, como `console=ttyS0,115200 net.ifnames=0 atlas.role=S1`. A APP tem uma NIC de gestão, cada switch tem três NICs e os hosts A/B têm uma NIC de dados cada. Mantenha o HDA virtio de todas as VMs em **linked clone**, uma camada gravável por nó sobre a base vazia. Use o console serial de cada convidado.

```sh
cat /proc/cmdline
blkid -s LABEL -o value /dev/vda
mount | grep '/var/lib/atlas-gns3'
cat /var/lib/atlas-gns3/guest-role
```

Em S1, o rótulo deve ser `ATLAS_STATE`, o ponto de montagem deve indicar ext4 em `/dev/vda`, e o marcador deve conter `S1`. O final do bootstrap imprime `ATLAS_READY S1`. Os outros quatro nós imprimem o respectivo papel. Um boot com disco inexistente, rótulo divergente ou marcador de outro nó abre o console de diagnóstico e mostra `BOOT INCOMPLETO`. Confira a associação do HDA e seu overlay no GNS3. As chaves de host nascem no primeiro boot de cada switch. Faça a matrícula pelo console antes de iniciar a aplicação e os servidores. [Bootstrap e prova do projeto](guest.py)

Para verificar a preservação do estado em um reboot, registre o fingerprint público de cada switch no console antes e depois de reiniciar **o mesmo nó com o mesmo overlay**. Deve permanecer igual para o mesmo switch e distinto entre S1 e S2. Confirme ainda o conteúdo pelo datastore `startup` e consulte os backups persistidos na APP. A raiz em RAM é recriada no boot.

## Proveniência e verificações

O construtor verifica os SHA-256 fixos do minirootfs oficial Alpine 3.22.8 e do wheel ncclient 0.7.1. O APK da distribuição valida as assinaturas dos pacotes da série `v3.22`. Os repositórios da série recebem correções. O manifesto de cada construção identifica as revisões efetivamente disponíveis. O ext4 ganha um UUID próprio ao construir e os arquivos da aplicação acompanham o checkout. [Releases Alpine](https://dl-cdn.alpinelinux.org/alpine/v3.22/releases/x86_64/) · [Kernel linux-virt](https://pkgs.alpinelinux.org/package/v3.22/main/x86_64/linux-virt) · [ncclient no PyPI](https://pypi.org/project/ncclient/0.7.1/)

Na reconstrução do ensaio, o kernel foi `6.12.120-0-virt`. O chroot importou Flask 3.0.3, ncclient 0.7.1, Paramiko 3.5.0 e lxml 5.3.1. As versões de sistema pertencem à mídia Alpine. O lock do painel fora da VM continua em `noc/requirements.txt`. O teste leu o arquivo newc e conferiu, por hash, os 19 arquivos de aplicação esperados. A base passou em `qemu-img check` e a inspeção do ext4 encontrou somente `lost+found`.

O diagnóstico de boot com TCG usou overlays separados e hubs restritos aos convidados. A chegou a `ATLAS_READY A`. A mídia reconstruída pelo script iniciou S1 com três NICs e chegou a `ATLAS_READY S1`. Os testes de encaminhamento entre convidados e o resultado do portal pelo controlador GNS3 têm evidência própria no guia do projeto.
