# Antes e depois · aplicação no Cisco IOS

## ACCESS-01 · Atlas Campus, CML

| Campo | Antes | Depois |
| --- | --- | --- |
| Hostname | `ACCESS-01` | `SWITCH-AUTOMATIZADO`, alterado em operação separada após as VLANs |
| VLAN 10 | Ausente na prévia | `VLAN_DADOS` |
| VLAN 20 | Ausente na prévia | `VLAN_VOZ` |
| VLAN 50 | Ausente na prévia | `VLAN_SEGURANCA`, grafia observada no IOS |

O **antes** das VLANs vem da prévia documentada no [caderno do ensaio](../../../EVIDENCIA-ATLAS-CML.md#access-01), não de um arquivo completo de running. O **depois** das VLANs está no [recorte do backup coletado na APP](show-running-config.txt), quando a caixa ainda se chamava ACCESS-01. Após a troca do hostname, o console confirmou a linha de hostname na running e na startup e a VLAN 20 ativa; o portal releu as três VLANs. São coletas em momentos diferentes.

## ACCESS-02 · Atlas Campus, CML

| Campo | Antes | Depois |
| --- | --- | --- |
| Hostname | `ACCESS-02` | `ACCESS-02` (não alterado neste lote) |
| VLANs 10, 20 e 50 | Ausentes no `show vlan brief` inicial | `VLAN_DADOS`, `VLAN_VOZ` e `VLAN_SEGURANCA` |
| VLANs 99 e 901 | Presentes | Continuaram presentes |

O [caderno](../../../EVIDENCIA-ATLAS-CML.md#access-02) registra a leitura inicial. O [comando remoto após aplicar](show-vlan.txt) e o [trecho da running baixada](show-running-config.txt) registram o estado final.

## SW-BOOT · formulário clássico, ensaio separado

O [console inicial](estado-inicial-sw-boot.txt) registra o hostname no prompt e a ausência das VLANs 10, 20 e 50. No [ensaio clássico](../../../EVIDENCIA-CML.md), o portal alterou o hostname para `SWITCH-AUTOMATIZADO`. O alerta apareceu para a grafia com Ç; a configuração foi validada e salva com `VLAN_SEGURANCA`.

Esta página compara evidências coletadas. Não contém saídas de `show running-config` integrais nem substitui a captura da mesma caixa com o hostname novo e as três VLANs na CLI.
