# Evidências da automação · Parte 1

O [índice Cisco IOS no CML](cml/README.md) é o ponto de partida. A sequência abaixo separa o que foi observado no equipamento das capturas feitas com CLI simulada.

## Cisco IOS no CML · execução no equipamento emulado

| Ação | Captura | Log ou verificação |
| --- | --- | --- |
| Comparar running com a proposta | [Comparativo no ACCESS-01](cml/00-running-vs-proposta.png) | [Caderno do ensaio](../EVIDENCIA-ATLAS-CML.md#access-01) |
| Aplicar VLANs e alterar hostname | [Envio do hostname](cml/01-aplicacao-hostname.png) | [Eventos do IOS e releitura](cml/logs/ios-console-recorte.txt) |
| Executar comando remoto | [Resposta a `show vlan brief`](cml/02-consulta-vlan.png) | [Consulta no ACCESS-02](../EVIDENCIA-ATLAS-CML.md#consulta-pela-cli-do-atlas) |
| Salvar configuração | [`write memory` e releitura](cml/03-write-memory.png) | [Running e startup conferidos pelo console](cml/logs/ios-console-recorte.txt) |
| Criar e baixar backup | [Sequência do backup](cml/README.md#04--backup-e-download) | [Dois recibos conferidos na APP](cml/logs/backup-recibos.jsonl) |
| Detectar divergência sem escrita | [Como o alerta é exibido (CLI simulada)](fixture/03-alerta-vlan20.jpg) | [Teste no IOS e nome confirmado pela CLI](../EVIDENCIA-ATLAS-CML.md#divergência-da-vlan-20-em-somente-validar) |

A pasta inclui a [janela de console da aplicação](cml/logs/access-01-console-aplicacao.txt), as [saídas coletadas após a mudança](cml/logs/access-01-console-pos-aplicacao.txt) e a [conferência dos downloads na APP](cml/logs/app-verificacao-dos-backups.txt). O [índice das configurações](cml/logs/README.md#configurações-coletadas-no-ios) reúne três saídas integrais de `show running-config` do console, com hashes de senha ocultados. O `show startup-config` integral e os backups originais da APP não estão publicados. O download está comprovado por tamanho e SHA-256, não por print. O print do alerta da VLAN 20 é da simulação; para IOS, use o registro da execução e a releitura do console.

**[Antes e depois da configuração](cml/logs/antes-e-depois.md)** · **[Arquivos de log para abrir ou baixar](cml/logs/README.md):** recortes de `show running-config`, `show startup-config`, `show vlan brief`, `show vlan id 20` e do estado inicial do SW-BOOT.

## Formulário com CLI simulada

- [Tela inicial](fixture/01-formulario.jpg)
- [Aplicação e validação positiva](fixture/02-aplicacao.jpg)
- [Divergência da VLAN 20: pedido × observado](fixture/03-alerta-vlan20.jpg)
- [Atlas Campus: inventário e chassi 3D](fixture/04-atlas-campus.png)

Essas capturas mostram a interface. Não comprovam uma operação no IOS. O [formulário clássico também teve ensaio próprio no CML](../EVIDENCIA-CML.md).

## GNS3 · ensaio com Linux

- [Caderno da execução no Atlas, com RPCs NETCONF e conferência no console](../ENSAIO-GALPAO.md)
- [Relatório da bancada GNS3 e medições](../ACEITE-GNS3.md)

Esse ensaio não substitui uma execução Cisco no GNS3. Para repetir, siga o [guia CML](../GUIA-BANCA-CML.md) ou o [roteiro GNS3](../GNS3-DESAFIO.md). O [checklist do PDF](../CHECKLIST-PDF.md#resultado-da-parte-1) aponta o que ainda falta comprovar.
