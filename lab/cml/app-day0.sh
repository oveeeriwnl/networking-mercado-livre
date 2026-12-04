#!/bin/sh
# Workbench > APP (Desktop) > Config. Usar somente na APP nova do guia.
# OOB em eth0. Ligue eth1 ao NAT somente se a reserva autorizar.
if ip link show dev eth0 >/dev/null 2>&1; then
    ip link set dev eth0 up &&
        ip -4 addr replace 172.31.247.1/28 dev eth0
else
    printf '%s\n' 'APP: confirme eth0 e o cabo OOB no Workbench.' >&2
fi
