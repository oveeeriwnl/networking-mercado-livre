# Ensaio do Atlas Campus em Cisco IOS

Em 4 de dezembro de 2026, o Atlas Campus na revisão `bfa99c62792b1b4e078f7d3f4172f118fc0c619a` operou por SSH/Netmiko nos switches `ACCESS-02` e `ACCESS-01` no Cisco Modeling Labs 2.7.2. O `ACCESS-02` era um Cisco IOL L2 com IOS XE 17.15.1. O navegador do ensaio foi o Firefox da máquina APP no CML.

## ACCESS-02

### Da leitura à gravação

| Etapa | Evidência observada |
| --- | --- |
| Estado inicial | No console, `show vlan brief` mostrou as VLANs de gerência OOB (99) e de trânsito (901). As VLANs 10, 20 e 50 estavam ausentes. A leitura do Atlas foi correlacionada com a autenticação SSH registrada pelo equipamento. |
| Prévia e aplicação | A prévia mostrou nove linhas para criar e nomear as três VLANs, sem comando de hostname. O syslog do IOS registrou a aplicação em `vty0` às 05h38min15s UTC. |
| Releitura independente | No console do IOS, `show vlan brief` confirmou as VLANs 10, 20 e 50 ativas. As VLANs 99 e 901 continuaram presentes. O hostname permaneceu `ACCESS-02`. |
| Divergência na VLAN 50 | A proposta continha `VLAN_SEGURANÇA` e a leitura devolveu `VLAN_SEGURANCA`. O operador ajustou explicitamente o esperado para a grafia ASCII observada. A revisão seguinte apresentou delta vazio. |
| Salvamento | O ensaio registrou `write memory` e a releitura pelo Atlas do hostname e dos nomes das VLANs 10, 20 e 50 no `startup-config`. |

| VLAN | Nome confirmado no console após a aplicação |
| ---: | --- |
| 10 | `VLAN_DADOS` |
| 20 | `VLAN_VOZ` |
| 50 | `VLAN_SEGURANCA` |

### Consulta pela CLI do Atlas

Às 05h52min00s UTC, o modal de consulta do Atlas executou `show vlan brief` por SSH/Netmiko no `ACCESS-02`. A saída no portal exibiu as VLANs 10, 20, 50, 99 e 901.

### Backup baixado e verificado na APP

O backup veio da `running-config` da caixa. O Firefox concluiu o download na própria máquina APP. A contagem por `wc -c` e o digest obtido por `sha256sum` do arquivo baixado coincidiram com o recibo exibido pelo Atlas.

| Campo | Resultado |
| --- | --- |
| Arquivo | `ACCESS-02_20261204T054551.292622Z_running.cfg` |
| Tamanho | 1857 bytes |
| SHA-256 | `8242a1e7e10b67ac7eed6ff7dec90caff80c3fce234039d344da30dd3abf4ca1` |

Linhas selecionadas no arquivo baixado. Os demais trechos da configuração foram omitidos.

```text
hostname ACCESS-02
vlan 10
 name VLAN_DADOS
vlan 20
 name VLAN_VOZ
vlan 50
 name VLAN_SEGURANCA
vlan 99
vlan 901
```

## ACCESS-01

| Etapa | Evidência observada |
| --- | --- |
| Prévia | O Atlas indicou que as VLANs 10, 20 e 50 estavam ausentes e mostrou o delta de configuração. |
| Aplicação | O Atlas enviou o delta. O console do switch registrou um evento `CONFIG_I` em `vty0` às 05:59:01.676 UTC. |
| Releitura | O hostname permaneceu `ACCESS-01`. A tabela mostrou `10 VLAN_DADOS`, `20 VLAN_VOZ` e `50 VLAN_SEGURANCA`, com a VLAN 99 presente. |
| Salvamento | O portal confirmou `write memory` e releu o `startup-config`. |

![Recorte do Atlas no ACCESS-01 com o running atual, a proposta de VLANs e a confirmação de gravação em NVRAM.](imagens/atlas-access-01-cml.png)

O recorte mostra os valores observados e propostos no portal após a aplicação, além da confirmação de save e releitura da startup.

### Backup baixado e verificado na APP

O Firefox da APP concluiu o download do backup da `running-config`. No arquivo baixado, `wc -c` e `sha256sum` produziram a mesma contagem e o mesmo SHA-256 exibidos no recibo do Atlas.

| Campo | Resultado |
| --- | --- |
| Arquivo | `ACCESS-01_20261204T060138.698854Z_running.cfg` |
| Tamanho | 1960 bytes |
| SHA-256 | `a7a716b0b99f52ece759e63893e971135912422916716d83e68f49f2a058ca50` |

Linhas selecionadas do arquivo baixado. Os demais trechos da configuração foram omitidos.

```text
hostname ACCESS-01
vlan 10
 name VLAN_DADOS
vlan 20
 name VLAN_VOZ
vlan 50
 name VLAN_SEGURANCA
```

### Divergência da VLAN 20 em Somente validar

Às 06:10:11 UTC, a ação **Somente validar** comparou o valor esperado `VLAN_VOZ_TESTE` com o nome observado `VLAN_VOZ`. O Atlas marcou a diferença como **Alterado** no comparativo e informou “divergência observada, sem escrita”. A leitura das 06:13:52 UTC confirmou que a VLAN 20 continuava com o nome `VLAN_VOZ`.

### Alteração isolada do hostname

Às 06:12:46 UTC, a prévia continha uma única linha, `hostname SWITCH-AUTOMATIZADO`. O IOS registrou `CONFIG_I` por `vty0` às 06:13:10.944 UTC. O console apresentou o prompt `SWITCH-AUTOMATIZADO>`. Às 06:13:52 UTC, o Atlas releu o novo hostname na `running-config` e continuou mostrando as VLANs 10, 20 e 50 como `VLAN_DADOS`, `VLAN_VOZ` e `VLAN_SEGURANCA`.

Uma conferência independente no console retornou `hostname SWITCH-AUTOMATIZADO` tanto em `show running-config | include ^hostname` quanto em `show startup-config | include ^hostname`. No mesmo console, `show vlan id 20` confirmou `20 VLAN_VOZ active` depois do teste de divergência.

## Escopo da comprovação

As releituras de `startup-config` descritas nos lotes iniciais de VLANs registram o estado após cada salvamento. A validação do terminal interativo e do autocomplete, a restauração do backup, a releitura após reinicialização fria e o ensaio do R1 exigem verificações próprias. O [ensaio anterior do formulário clássico](EVIDENCIA-CML.md) tem seu próprio registro.
