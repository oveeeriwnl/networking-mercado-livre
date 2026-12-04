# Antes e depois · aplicação no Cisco IOS

## ACCESS-01 · Atlas Campus, CML

| Campo | Antes | Depois |
| --- | --- | --- |
| Hostname | `ACCESS-01` | `SWITCH-AUTOMATIZADO`, alterado em operação separada após as VLANs |
| VLAN 10 | Ausente na prévia | `VLAN_DADOS` |
| VLAN 20 | Ausente na prévia | `VLAN_VOZ` |
| VLAN 50 | Ausente na prévia | `VLAN_SEGURANCA`, grafia observada no IOS |

O console traz as configurações completas [antes](access-01-antes.running.txt) e [depois das VLANs](access-01-depois-vlans.running.txt), quando a caixa ainda se chamava ACCESS-01. O [console após aplicar](access-01-depois-vlans.console.txt) também mostra as três VLANs ativas. O [recorte do backup](show-running-config.txt) é uma coleta distinta, feita na APP. Após a troca do hostname, o console confirmou a linha de hostname na running e na startup e a VLAN 20 ativa; o portal releu as três VLANs. São coletas em momentos diferentes.

## ACCESS-02 · Atlas Campus, CML

| Campo | Antes | Depois |
| --- | --- | --- |
| Hostname | `ACCESS-02` | `ACCESS-02` (não alterado neste lote) |
| VLANs 10, 20 e 50 | Ausentes no `show vlan brief` inicial | `VLAN_DADOS`, `VLAN_VOZ` e `VLAN_SEGURANCA` |
| VLANs 99 e 901 | Presentes | Continuaram presentes |

O [console inicial](access-02-antes.console.txt) registra a ausência das três VLANs, mas não contém running completa. Após a aplicação, há [running completa](access-02-depois-vlans.running.txt), [console com as três VLANs](access-02-depois-vlans.console.txt) e [consulta remota](show-vlan.txt).

## SW-BOOT · formulário clássico, ensaio separado

O [console inicial](estado-inicial-sw-boot.txt) registra o hostname no prompt e a ausência das VLANs 10, 20 e 50. No [ensaio clássico](../../../EVIDENCIA-CML.md), o portal alterou o hostname para `SWITCH-AUTOMATIZADO`. O alerta apareceu para a grafia com Ç; a configuração foi validada e salva com `VLAN_SEGURANCA`.

Esta página cruza coletas de momentos diferentes. A captura de console das três VLANs no ACCESS-01 antecede a troca de hostname; a leitura filtrada após a troca comprova o hostname e a VLAN 20.
