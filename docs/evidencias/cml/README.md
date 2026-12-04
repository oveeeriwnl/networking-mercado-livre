# Evidências da banca · Cisco IOS no CML

O ensaio do Atlas usou dois switches IOL L2, por SSH/Netmiko, no CML 2.7.2. As ações ocorreram no Firefox da APP Alpine. A revisão executada e a sequência completa estão no [caderno IOS](../../EVIDENCIA-ATLAS-CML.md). A [Parte 1 pelo formulário clássico](../../EVIDENCIA-CML.md) teve ensaio próprio. A captura de demonstração do README usa CLI simulada.

| Caso | Ação no Atlas | Prova independente e resultado | Limite |
| --- | --- | --- | --- |
| [01 · Aplicação](#01--aplicação-da-configuração) | Prévia, envio de VLANs e, em etapa isolada, alteração do hostname no ACCESS-01 | Console IOS registrou `CONFIG_I` via `vty0` e confirmou hostname `SWITCH-AUTOMATIZADO` e a VLAN 20 ativa | A grafia literal da VLAN 50 com Ç divergiu. O hostname foi uma aplicação separada |
| [02 · Comando remoto](#02--comando-remoto-com-resposta) | **Abrir CLI → show vlan brief** no ACCESS-02 | O console da mesma caixa confirmou as VLANs ativas do ensaio. A consulta pelo Atlas retornou 10, 20, 50, 99 e 901 | Consulta de comando fixo, sem teste do terminal interativo |
| [03 · Salvamento](#03--salvamento-remoto) | `write memory` confirmado e startup relida | Em etapa posterior no ACCESS-01, console leu o hostname final na running e na startup | Sem Stop/Start. A base VLAN pode estar fora da startup |
| [04 · Backup e download](#04--backup-e-download) | Captura da running, duas leituras e download pelo Firefox na APP | APP conferiu `wc -c` e `sha256sum` nos dois arquivos baixados. Ambos coincidiram com os recibos | Sem prova de restauração. Cópias brutas ficaram privadas |
| [Validação sem escrita](#validação-somente-leitura) | Comparou VLAN 20 pretendida como `VLAN_VOZ_TESTE` no ACCESS-01 | Console confirmou `20 VLAN_VOZ active` e a releitura do Atlas manteve `VLAN_VOZ` | O teste alterou o valor esperado no formulário |

[Saídas coletadas: running, startup, VLANs, console e recibos](logs/README.md)

## 01 · Aplicação da configuração

![O Atlas aplica a prévia do único comando hostname SWITCH-AUTOMATIZADO](01-aplicacao-hostname.png)

O aviso confirma que a aplicação foi iniciada. A caixa à esquerda ainda mostra o salvamento anterior. A conclusão da mudança vem da releitura e do console, abaixo.

O ACCESS-01 recebeu o lote de VLANs e apresentou `CONFIG_I` às **05:59:01.676 UTC**. Depois, em prévia isolada, o único comando foi `hostname SWITCH-AUTOMATIZADO`. O console registrou `CONFIG_I` via `vty0` às **06:13:10.944 UTC**. A releitura do Atlas às **06:13:52 UTC** devolveu o hostname novo e as VLANs. Registros apresentados como campos selecionados, sem linhas de log bruto. [Prévia e aplicação no caderno](../../EVIDENCIA-ATLAS-CML.md#access-01)

[Recorte real de Running atual × Proposta e confirmação no ACCESS-01](00-running-vs-proposta.png)

## 02 · Comando remoto com resposta

![Modal de consulta no ACCESS-02 exibe show vlan brief e a tabela retornada por SSH](02-consulta-vlan.png)

O recorte contém o modal de consulta e a resposta do IOS.

No ACCESS-02, às **05:52:00 UTC**, o modal executou `show vlan brief` por SSH/Netmiko. O retorno apresentou 10, 20, 50, 99 e 901. No console do IOS, a releitura independente do ensaio confirmou 10 `VLAN_DADOS`, 20 `VLAN_VOZ` e 50 `VLAN_SEGURANCA`. [Consulta no caderno](../../EVIDENCIA-ATLAS-CML.md#consulta-pela-cli-do-atlas)

## 03 · Salvamento remoto

![ACCESS-02 exibe write memory confirmado e startup relida](03-write-memory.png)

O recorte é do salvamento do ACCESS-02 após a configuração das VLANs. A verificação independente do hostname abaixo é uma etapa do ACCESS-01.

A tela do Atlas confirmou `write memory` e releu a startup do ACCESS-01 para o lote de VLANs. Na etapa posterior do hostname, os comandos abaixo foram executados no console independente. [Alteração isolada no caderno](../../EVIDENCIA-ATLAS-CML.md#alteração-isolada-do-hostname)

| Comando IOS | Resultado confirmado |
| --- | --- |
| `show running-config \| include ^hostname` | `hostname SWITCH-AUTOMATIZADO` |
| `show startup-config \| include ^hostname` | `hostname SWITCH-AUTOMATIZADO` |

## 04 · Backup e download

No ensaio, o Firefox da APP mostrou o download de 1857 bytes do ACCESS-02 como concluído. A comprovação publicada abaixo usa os recibos e as verificações do arquivo baixado; o print do download não foi publicado.

Campos selecionados dos recibos da APP. Em cada caso o tamanho e o SHA-256 coincidiram com `wc -c` e `sha256sum` executados sobre o arquivo baixado pelo Firefox. [ACCESS-02 no caderno](../../EVIDENCIA-ATLAS-CML.md#backup-baixado-e-verificado-na-app) · [ACCESS-01 no caderno](../../EVIDENCIA-ATLAS-CML.md#access-01)

```jsonl
{"created_at":"2026-12-04T05:45:51.292622Z","hostname":"ACCESS-02","source":"running","bytes":1857,"sha256":"8242a1e7e10b67ac7eed6ff7dec90caff80c3fce234039d344da30dd3abf4ca1","independently_verified":true}
{"created_at":"2026-12-04T06:01:38.698854Z","hostname":"ACCESS-01","source":"running","bytes":1960,"sha256":"a7a716b0b99f52ece759e63893e971135912422916716d83e68f49f2a058ca50","independently_verified":true}
```

## Validação somente leitura

Às **06:10:11 UTC**, no ACCESS-01, **Somente validar** marcou a VLAN 20 como **Alterado** e informou divergência sem escrita. Às **06:13:52 UTC**, a releitura do portal ainda mostrou `VLAN_VOZ`. A conferência independente no IOS devolveu `20 VLAN_VOZ active` em `show vlan id 20`. [Validação no caderno](../../EVIDENCIA-ATLAS-CML.md#divergência-da-vlan-20-em-somente-validar)

Para ver como o alerta aparece, compare as duas colunas no print abaixo. **O print é do formulário clássico com CLI simulada.** A evidência do IOS vem da releitura no Atlas e da saída `20 VLAN_VOZ active` em `show vlan id 20`, na mesma caixa. Para repetir, siga o [passo 4 da operação](../../GUIA-BANCA-CML.md#5-operação-e-aceite).

![Somente validar exibe esperado VLAN_VOZ_TESTE, observado VLAN_VOZ e o alerta de divergência](../fixture/03-alerta-vlan20.jpg)

[Logs e evidências por ambiente](../README.md) · [Guia de reprodução](../../GUIA-BANCA-CML.md) · [Checklist do PDF](../../CHECKLIST-PDF.md)
