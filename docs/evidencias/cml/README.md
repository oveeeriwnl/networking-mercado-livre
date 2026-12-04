InvalidOperation: Cannot set property. Property setting is supported only on core types in this language mode.
# Evid�ncias da banca � Cisco IOS no CML

O ensaio do Atlas usou dois switches IOL L2, por SSH/Netmiko, no CML 2.7.2. As a��es ocorreram no Firefox da APP Alpine. A revis�o executada e a sequ�ncia completa est�o no [caderno IOS](../../EVIDENCIA-ATLAS-CML.md). A [Parte 1 pelo formul�rio cl�ssico](../../EVIDENCIA-CML.md) teve ensaio pr�prio. A captura de demonstra��o do README usa CLI simulada.

| Caso | A��o no Atlas | Prova independente e resultado | Limite |
| --- | --- | --- | --- |
| [01 � Aplica��o](#01--aplica��o-da-configura��o) | Pr�via, envio de VLANs e, em etapa isolada, altera��o do hostname no ACCESS-01 | Console IOS registrou `CONFIG_I` via `vty0` e confirmou hostname `SWITCH-AUTOMATIZADO` e a VLAN 20 ativa | A grafia literal da VLAN 50 com � divergiu. O hostname foi uma aplica��o separada |
| [02 � Comando remoto](#02--comando-remoto-com-resposta) | **Abrir CLI  show vlan brief** no ACCESS-02 | O console da mesma caixa confirmou as VLANs ativas do ensaio. A consulta pelo Atlas retornou 10, 20, 50, 99 e 901 | Consulta de comando fixo, sem teste do terminal interativo |
| [03 � Salvamento](#03--salvamento-remoto) | `write memory` confirmado e startup relida | Em etapa posterior no ACCESS-01, console leu o hostname final na running e na startup | Sem Stop/Start. A base VLAN pode estar fora da startup |
| [04 � Backup e download](#04--backup-e-download) | Captura da running, duas leituras e download pelo Firefox na APP | APP conferiu `wc -c` e `sha256sum` nos dois arquivos baixados. Ambos coincidiram com os recibos | Sem prova de restaura��o. C�pias brutas ficaram privadas |
| [Valida��o sem escrita](#valida��o-somente-leitura) | Comparou VLAN 20 pretendida como `VLAN_VOZ_TESTE` no ACCESS-01 | Console confirmou `20 VLAN_VOZ active` e a releitura do Atlas manteve `VLAN_VOZ` | O teste alterou o valor esperado no formul�rio |

## 01 � Aplica��o da configura��o

![O Atlas aplica a pr�via do �nico comando hostname SWITCH-AUTOMATIZADO](01-aplicacao-hostname.png)

O aviso confirma que a aplica��o foi iniciada. A caixa � esquerda ainda mostra o salvamento anterior. A conclus�o da mudan�a vem da releitura e do console, abaixo.

O ACCESS-01 recebeu o lote de VLANs e apresentou `CONFIG_I` �s **05:59:01.676 UTC**. Depois, em pr�via isolada, o �nico comando foi `hostname SWITCH-AUTOMATIZADO`. O console registrou `CONFIG_I` via `vty0` �s **06:13:10.944 UTC**. A releitura do Atlas �s **06:13:52 UTC** devolveu o hostname novo e as VLANs. Registros apresentados como campos selecionados, sem linhas de log bruto. [Pr�via e aplica��o no caderno](../../EVIDENCIA-ATLAS-CML.md#access-01)

[Recorte real de Running atual � Proposta e confirma��o no ACCESS-01](../../imagens/atlas-access-01-cml.png)

## 02 � Comando remoto com resposta

![Modal de consulta no ACCESS-02 exibe show vlan brief e a tabela retornada por SSH](02-consulta-vlan.png)

O recorte cont�m o modal de consulta e a resposta do IOS.

No ACCESS-02, �s **05:52:00 UTC**, o modal executou `show vlan brief` por SSH/Netmiko. O retorno apresentou 10, 20, 50, 99 e 901. No console do IOS, a releitura independente do ensaio confirmou 10 `VLAN_DADOS`, 20 `VLAN_VOZ` e 50 `VLAN_SEGURANCA`. [Consulta no caderno](../../EVIDENCIA-ATLAS-CML.md#consulta-pela-cli-do-atlas)

## 03 � Salvamento remoto

![ACCESS-02 exibe write memory confirmado e startup relida](03-write-memory.png)

O recorte � do salvamento do ACCESS-02 ap�s a configura��o das VLANs. A verifica��o independente do hostname abaixo � uma etapa do ACCESS-01.

A tela do Atlas confirmou `write memory` e releu a startup do ACCESS-01 para o lote de VLANs. Na etapa posterior do hostname, os comandos abaixo foram executados no console independente. [Altera��o isolada no caderno](../../EVIDENCIA-ATLAS-CML.md#altera��o-isolada-do-hostname)

| Comando IOS | Resultado confirmado |
| --- | --- |
| `show running-config \| include ^hostname` | `hostname SWITCH-AUTOMATIZADO` |
| `show startup-config \| include ^hostname` | `hostname SWITCH-AUTOMATIZADO` |

## 04 � Backup e download

No ensaio, o Firefox da APP mostrou o download de 1857 bytes do ACCESS-02 como concluído. A comprovação publicada abaixo usa os recibos e as verificações do arquivo baixado; o print do download não foi publicado.

Campos selecionados dos recibos da APP. Em cada caso o tamanho e o SHA-256 coincidiram com `wc -c` e `sha256sum` executados sobre o arquivo baixado pelo Firefox. [ACCESS-02 no caderno](../../EVIDENCIA-ATLAS-CML.md#backup-baixado-e-verificado-na-app) � [ACCESS-01 no caderno](../../EVIDENCIA-ATLAS-CML.md#access-01)

```jsonl
{"created_at":"2026-12-04T05:45:51.292622Z","hostname":"ACCESS-02","source":"running","bytes":1857,"sha256":"8242a1e7e10b67ac7eed6ff7dec90caff80c3fce234039d344da30dd3abf4ca1","independently_verified":true}
{"created_at":"2026-12-04T06:01:38.698854Z","hostname":"ACCESS-01","source":"running","bytes":1960,"sha256":"a7a716b0b99f52ece759e63893e971135912422916716d83e68f49f2a058ca50","independently_verified":true}
```

## Valida��o somente leitura

�s **06:10:11 UTC**, no ACCESS-01, **Somente validar** marcou a VLAN 20 como **Alterado** e informou diverg�ncia sem escrita. �s **06:13:52 UTC**, a releitura do portal ainda mostrou `VLAN_VOZ`. A confer�ncia independente no IOS devolveu `20 VLAN_VOZ active` em `show vlan id 20`. [Valida��o no caderno](../../EVIDENCIA-ATLAS-CML.md#diverg�ncia-da-vlan-20-em-somente-validar)

[Guia de reprodu��o](../../GUIA-BANCA-CML.md) � [Checklist do PDF](../../CHECKLIST-PDF.md)

