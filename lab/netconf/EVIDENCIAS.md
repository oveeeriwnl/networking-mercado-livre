# Medições do laboratório NETCONF Linux

Coleta em 3 de dezembro de 2026, na distribuição WSL 2 `JuniperLab` do Windows conectado. As medições abaixo foram obtidas com os dois servidores SSH/NETCONF e o encaminhamento do kernel ativos. O switch Cisco da trilha anterior e o firewall da VPN não participaram destas sondas.

| Etapa | Consulta ou ação | Observação |
|---|---|---|
| Primeiro boot | `lab.py up`, `ss -lnt` em cada namespace e `bridge vlan show` | Listeners em 198.18.68.2:830 e .3:830. VLAN 1 em br0, swp1 PVID untagged 1 e swp2 tagged 1. Ambos os hosts se alcançaram com 2/2 respostas na linha de base. |
| Identidade de transporte | Leitura pelo ncclient após pin da chave de host | A primeira tentativa com host key RSA encontrou incompatibilidade de algoritmo. O bootstrap passou a ECDSA P-256 por dispositivo e o cliente autenticou usando sua própria chave RSA. O manifesto `targets.json` ficou com modo 0600. |
| Aplicação | Cliente do painel `noc.protocol.preview` e `apply`, em ordem, s1 e s2 | Dez operações concluíram com `status=ok`, running validado e startup conferido. Em cada switch foram criadas as VLANs 10 VLAN_DADOS, 20 VLAN_VOZ e 50 VLAN_SEGURANÇA. Swp2 passou de trunk [1] para [10,20,50]. Swp1 passou de access 1 para access 20. A apresentação anterior de descrição pelo formulário foi restaurada pelo agente do painel antes desta configuração. |
| Sonda positiva, 12:19 UTC | 3 pings `198.18.69.1 → .2`, depois 3 no sentido inverso | 3 enviados/3 recebidos em cada sentido. As duas FDBs aprenderam os MACs de A e B na VLAN 20. Em s1, A em swp1 e B em swp2. Em s2, B em swp1 e A em swp2. |
| Encapsulamento real no tronco | `tcpdump -p -ni swp2 -e -c 4 'vlan 20 and icmp'` em mlnc-s1 | Quatro quadros capturados, zero descartados pelo kernel. O filtro observou Echo Requests e Replies, EtherType externo 0x8100, VID 20 e EtherType interno 0x0800. |
| Persistência, 12:23 UTC | Parada seletiva e nova criação dos quatro namespaces e dos dois processos, preservando o startup | Consultas locais encontraram em ambos os switches `[(1,DEFAULT),(10,VLAN_DADOS),(20,VLAN_VOZ),(50,VLAN_SEGURANÇA)]`, swp1 access 20 e swp2 tagged 10,20,50. Ping A→B respondeu 2/2. A recriação eliminou as antigas veth. A configuração foi aplicada a objetos novos pelo bootstrap. |
| Peer do tronco após recriação | NETCONF `get` por OpenSSH em ambos, pin estrito | s1/swp2 reportou namespace `mlnc-s1`, ifindex 6, peer-ifindex 6 em `mlnc-s2`. s2/swp2 reportou o inverso. Uma coleta anterior mostrou 5/5, antes da recriação. A comparação exige a tupla namespace/ifindex. Os campos dos peers vieram do vínculo veth no kernel. |
| Perda de portadora, 12:23:48 UTC | `ip -n mlnc-b link set eth1 down` | S2/swp1 continuou administrativamente habilitada e passou a operacional down. No host B, eth1 ficou administrativamente down. A leitura NETCONF autenticada desse instante mostrou s2/swp1 down e s2/swp2 up. No painel foi registrada a captura `08-s2-admin-up-oper-down.png`. A reativação de eth1 recuperou s2/swp1 e o ping A→B voltou a responder 2/2. |
| Isolamento, 12:25 UTC | Subinterfaces de prova VLAN 10 nos dois hosts, ingressando pelas portas access 20 | A tentou resolver B por ARP com tag 10, comprovada em `tcpdump` na eth1 de A. Para .5 → .6, 3 enviados e 0 recebidos, vizinhança `INCOMPLETE`. A prova de controle sem tag sobre a VLAN 20 respondeu 2/2. As duas subinterfaces temporárias foram removidas. |
| Contrato YANG | pyang 2.6.1 em diretório temporário separado das venvs | Validação do módulo versão 1.1 retornou código 0. Houve um aviso de depreciação de pkg_resources no próprio validador. |
| Compensação e propriedade | `unshare --net --uts --fork …/python -B lab/netconf/test_lab.py -v` | 4 testes aprovados, zero skips. O caso de rollback usa bridge de kernel exclusiva e falha de timeout induzida após a criação de `mlv20`. A compensação devolveu running e startup ao estado original e removeu a interface e a associação da VLAN 20. Os demais cobriram os estados unknown/dormant/down, registro de boot antigo e recusa de teardown com inode trocado. |

## Reproduzir a prova de isolamento

**Bash do WSL**, com os dois alvos no estado de demonstração. O bloco usa somente os namespaces dos dois hosts, recusa nomes de interfaces já utilizados e remove cada interface que criou. O prefixo `198.18.69.4/30` da sonda existe apenas nesses namespaces.

```bash
(
  set -euo pipefail
  criadas=()
  limpar() { for n in "${criadas[@]}"; do ip -n "$n" link del mltest10; done; }
  trap limpar EXIT
  for n in mlnc-a mlnc-b; do
    if ip -n "$n" link show mltest10 >/dev/null 2>&1; then exit 1; fi
  done
  for n in mlnc-a mlnc-b; do
    ip -n "$n" link add link eth1 name mltest10 type vlan id 10
    criadas+=("$n")
    ip -n "$n" link set mltest10 up
  done
  ip -n mlnc-a addr add 198.18.69.5/30 dev mltest10
  ip -n mlnc-b addr add 198.18.69.6/30 dev mltest10
  timeout 8 ip netns exec mlnc-a tcpdump -p -eni eth1 -c 1 'vlan 10 and arp' &
  captura=$!
  sleep 1
  if ip netns exec mlnc-a ping -q -I mltest10 -c 3 -W 1 198.18.69.6; then exit 1; fi
  wait "$captura"
  ip -n mlnc-a neigh show dev mltest10
  ip netns exec mlnc-a ping -q -c 2 -W 1 198.18.69.2
)
```

A consulta dos vizinhos dos hosts e as capturas foram limitadas aos endereços e interfaces do desafio. Não foram incluídos dumps brutos de tráfego, chaves privadas, startups nem logs de autenticação.
