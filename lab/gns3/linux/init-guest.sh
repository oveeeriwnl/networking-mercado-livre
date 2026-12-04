#!/bin/sh
# PID 1 do guest descartável. O disco de estado é um clone exclusivo do nó no GNS3.
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export HOME=/root TERM=vt100 PYTHONDONTWRITEBYTECODE=1
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
exec </dev/ttyS0 >/dev/ttyS0 2>&1
mkdir -p /dev/pts /run /var/lib/atlas-gns3
mount -t devpts devpts /dev/pts
mount -t tmpfs -o mode=755 tmpfs /run
for driver in virtio_blk virtio_net e1000 e1000e bridge 8021q ext4; do modprobe "$driver" || echo "Driver indisponível: $driver"; done
role=
for arg in $(cat /proc/cmdline); do case "$arg" in atlas.role=*) role=${arg#atlas.role=};; esac; done
emergency() {
    echo "BOOT INCOMPLETO: $1"
    exec /bin/sh -i
}
case "$role" in APP|S1|S2|A|B) ;; *) emergency 'papel ausente ou inválido';; esac
i=0
while [ ! -b /dev/vda ] && [ "$i" -lt 50 ]; do sleep .1; i=$((i+1)); done
[ "$(blkid -s LABEL -o value /dev/vda)" = ATLAS_STATE ] || emergency 'anexe o clone virtio ext4 ATLAS_STATE'
mount -t ext4 -o nodev,nosuid /dev/vda /var/lib/atlas-gns3 || emergency 'falha ao montar o disco de estado'
chmod 700 /var/lib/atlas-gns3
marker=/var/lib/atlas-gns3/guest-role
if [ -e "$marker" ]; then
    [ "$(cat "$marker")" = "$role" ] || emergency 'o overlay pertence a outro nó'
else
    (umask 077; echo "$role" >"$marker") || emergency 'falha ao gravar identidade do nó'
fi
cd /opt/atlas || emergency 'aplicativo ausente'
python3 lab/gns3/linux/guest.py "$role" || emergency 'bootstrap de NICs ou identidade falhou'
echo "ATLAS_READY $role"
export PS1="atlas-$role# "
exec /bin/sh -i
