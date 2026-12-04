# Matriz de aceite do desafio de Networking Mercado Livre

**Resultado do aceite integral: pendente.** O formulário Flask da Parte 1 está implementado com Netmiko/SSH. No CML, o formulário operou um switch IOS e confirmou o hostname e os nomes das VLANs 10 e 20. O nome com Ç para a VLAN 50 divergiu. A fixture também exercita a interface. A prova anterior do Atlas operou um alvo Linux real no GNS3 por NETCONF/SSH. Para atestar o combinado das pp. 2 e 6 ainda é preciso executar o formulário clássico contra Cisco no emulador esperado. A entrega pública foi verificada em 3 de dezembro de 2026 às 22h55min46s UTC. [Repositório público](https://github.com/oveeeriwnl/networking-mercado-livre)

O [checklist nominal](CHECKLIST-PDF.md) identifica cada marcador, página, evidência, situação e ação de fechamento. A releitura do PDF original confirmou 59 marcadores, com a última condição da p. 6 desdobrada em duas, mais quatro linhas de contexto ou requisito introdutório. Total de **64 registros**.

| Categoria | Comprovado | Alternativo | Simulado | Pendente | N/A | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Obrigatório | 35 | 0 | 0 | 2 | 0 | 37 |
| Bônus | 5 | 1 | 0 | 0 | 0 | 6 |
| Critério | 14 | 1 | 0 | 2 | 0 | 17 |
| Contexto | 0 | 0 | 0 | 0 | 4 | 4 |
| **Todos** | **54** | **2** | **0** | **4** | **4** | **64** |

## Onde está a prova

| Trilha | Ação e observação | Limite e primeira verificação |
| --- | --- | --- |
| Formulário original, IOS no CML, 4 dez 2026 | O formulário abriu SSH com o switch, alterou o hostname e releu as VLANs 10 e 20. Na VLAN 50, a divergência com Ç bloqueou o save. Após a escolha explícita da grafia sem Ç, o portal confirmou delta vazio, gravação, hostname e três nomes na startup e criação da cópia. [Ensaio Cisco CML](EVIDENCIA-CML.md) | Para fechar o aceite, conferir o arquivo de backup de modo independente, capturar as três VLANs na CLI, demonstrar o alerta deliberado da 20 e verificar o estado após reboot. GNS3 ou Packet Tracer seguem com ensaio próprio. |
| Atlas Campus, IOS no CML, 4 dez 2026 | ACCESS-01 e ACCESS-02 passaram por prévia, aplicação, releitura, save e conferência dos backups baixados na APP. No ACCESS-01, o alerta deliberado mostrou a VLAN 20 divergente. A releitura e o console confirmaram a VLAN inalterada. O console confirmou o novo hostname na running e na startup. [Caderno do Atlas em IOS](EVIDENCIA-ATLAS-CML.md) | A verificação após Stop/Start do IOS, a restauração e o ensaio Cisco no GNS3 seguem pendentes. |
| Formulário original, fixture de CLI | Em **Aplicar e validar** o operador envia hostname e três pares. **Somente validar** mostra o nome esperado e o observado. Com a expectativa `VLAN_VOZ_TESTE` para 20, a tela exibiu o nome observado `VLAN_VOZ`. A restauração do campo devolveu 4/4 itens conformes. [Aplicação](aplicacao-fixture.jpg) · [Alerta](alerta-fixture.jpg) · [Regressão HTTP](ENSAIO-HTTP.md) | Os valores desta linha vieram da fixture. O SSH com chave conferida foi exercitado no CML. [Guia da Parte 1](GNS3-DESAFIO.md) |
| Atlas e GNS3 Linux, 3 dez 2026 | O pacote foi importado (201), aberto (201) e iniciado (204) no GNS3 Server 2.2.61. S1 e S2 apareceram no **Galpão de laboratório**, sem fichas consultivas no inventário observado. A sessão limpa exibiu **Ambiente local**. [Entrada](BANCA.md) · [Inventário e navegador](ENSAIO-GALPAO.md) | GNS3 subiu convidados Linux. Conferir o perfil Linux bridge, a série virtual e o modelo YANG antes de comparar com o console. |
| Configuração de S1 e isolamento de S2 | No caderno, 01 e 03 mostram VLAN 1 e três itens faltando. 04–05 mostram a aplicação pela sessão NETCONF 9 e a releitura pelo console: 10 `VLAN_DADOS`, 20 `VLAN_VOZ`, 50 `VLAN_SEGURANÇA`. S2 permaneceu com a VLAN 1. O hostname do S1 permaneceu `ML-S1`. [Registro do S1](ENSAIO-GALPAO.md) · [Consoles](CONSOLES-GALPAO.md) | O arquivo de startup do S1 mudou. A nova associação constou em `br0`. Nas portas de dados permaneceu a VLAN 1. A prova anterior de tráfego com a 20 pertence ao [ensaio anterior específico](ACEITE-GNS3.md). |
| Validação, idempotência e acesso | 05a mostra esperado `VLAN_VOZ_DIVERGENTE` e observado `VLAN_VOZ`. 05b registra rejeição de ID duplicado. 05c/05d e 07 mostram retorno ao delta vazio e sessão NETCONF 14 sem nova escrita. Uma sessão anônima recebeu HTTP 403 ao pedir backup (08). [Relato e evidências](ENSAIO-GALPAO.md) | O estado do bridge vem de `get` e a configuração vem de `get-config`. Para investigar uma divergência, conferir o alvo e uma releitura do mesmo datastore. |
| Backup avulso do S1 | 02 e 06 mostram o clique no Atlas sem aprovação pelo terminal. 07a/07b registram o mesmo ID e SHA-256 depois de reiniciar o portal e os 15 campos conformes na comparação. 07c mostra outra cópia com novo ID e o mesmo hash do conteúdo. [Como abrir o histórico](BANCA.md) · [Registro](ENSAIO-GALPAO.md) | Persistência do arquivo privado do backend. O aceite NVRAM e base VLAN do Cisco exige o próprio IOS. |
| Parte 2 e bônus VPN | O plano versionado especifica FortiGate/Palo Alto, endereços dos dois lados, APIs e validação. No bônus livre strongSwan/Libreswan houve 3/3 sondas de cada host, queda de retorno e recuperação. [Plano](PLANO_VPN_IPSEC.md) · [Ensaio IPsec](EVIDENCIA-VPN.md) | Para o plano, avaliar percurso, propostas, seletores, rotas, regras e diagnóstico dos contadores. A negociação comercial permanece sem ensaio. |

A execução Linux está identificada por `galpao-20261203T202700Z`. Use **Caderno-Atlas-Banca.pdf** e o índice **evidencias/INDICE.md** de **Atlas-Banca-evidencias.zip** para correlacionar a mesma caixa, UTC, sessão SSH/NETCONF, CLI Linux e recibo. Os backups brutos permanecem privados.

## Site Demo Cisco

O [registro da revisão Site Demo](SITE-DEMO-CISCO.md) identifica o perfil Linux encontrado inicialmente em 5241, o cadastro Cisco de quatro nós, as portas em cada ponta e a evidência visual anterior com fixture. O aceite ampliado pede CLI autenticada dos quatro nós, correspondência de portas do desenho com a leitura, backup integral privado, conferência independente e prova de save. A instância integrada preservou a leitura S1 e os quatro registros de histórico Linux; a fixture separada comprovou o fluxo de porta, alerta e download. A execução clássica em um switch no CML tem escopo próprio. A prova dos quatro equipamentos do campus continua pendente. O planejamento IPsec e o ensaio livre têm seus próprios resultados. O [inventário por runtime](ACEITE-SITE-CISCO.md) registra as lacunas de IOS e a alternativa GNS3.

## Decisão por página

| Página e IDs | O que deve ser avaliado | Situação e ação |
| --- | --- | --- |
| 1.P1, 2.P1 | Capa e objetivo | Contexto. |
| 2.P2, 2.03–2.09 | Frontend editável, IDs e nomes, aplicação no Cisco e hostname | A entrada está comprovada, incluindo o literal com Ç. A execução em IOS no CML confirmou o hostname e as VLANs 10 e 20. Falta confirmar o nome literal da 50 no switch. Banca e Vinicius encerram as pendências pelo [passo a passo GNS3/IOS](GNS3-DESAFIO.md). |
| 2.01–2.02, 3.05, 3.12–3.13, 3.18, 6.01 | Git, README e URL | A página e o README responderam HTTP 200 sem login. O clone anônimo da revisão inicial confirmou backend, frontend e documentação. O comando `git fsck --full` verificou o histórico. [Repetir a verificação](../README.md#verificar-a-entrega-pública) |
| 3.01–3.04, 3.14–3.17 | NVRAM, backup local, comparação pós-aplicação, alerta e arquivos de evidência | No CML, o frontend registrou o bloqueio de save, a releitura da startup na segunda operação e a cópia privada. Na trilha do formulário clássico, faltam a captura independente da CLI final, a inspeção independente do arquivo e o alerta deliberado da VLAN 20. No Atlas em IOS, o console confirmou o hostname na startup e a VLAN 20 inalterada após o alerta. Os dois downloads foram conferidos por tamanho e SHA-256. O envio do backup a outro servidor é opcional. [Provas do Atlas em IOS](EVIDENCIA-ATLAS-CML.md) [Responsáveis e comandos](CHECKLIST-PDF.md#o-que-falta-para-a-banca) |
| 3.06–3.11 | Descrição, execução e dependências, interação, notas e capturas opcionais no README | Conteúdo documentado no [README](../README.md). |
| 4.P1, 4.01–4.06, 5.01–5.02 | Plano IPsec no mesmo Git | O plano cobre WAN/LAN, 169.255.1.1/.2 no /30 do enunciado, IKEv2/ESP e APIs FortiOS e PAN-OS. A matriz de diagnóstico cobre WAN inacessível, IKE sem Child SA e falta de retorno. [Plano e validação](PLANO_VPN_IPSEC.md) |
| 4.07–4.08, 5.03–5.04 | Bônus de exemplos para ambos os fabricantes e script de conectividade | Há exemplos conceituais FortiGate/PAN-OS e [script de teste](../lab/vpn/ensaio.py) com [saída do ensaio livre](../lab/vpn/evidencia.txt). |
| 5.05–5.12 | Avaliação da Parte 1 | Código, usabilidade, Git e README têm evidências. O ensaio no CML registrou alteração, divergência, gravação e conferência da startup. A fixture exercita o alerta da VLAN 20 no formulário clássico. No Atlas em IOS, o alerta e a releitura sem alteração foram comprovados no ACCESS-01. A prova de persistência após reboot segue pendente. A banca atribui a nota após a inspeção de código e o ensaio aceito. |
| 5.13–5.20 | Avaliação da Parte 2 | Plano e exemplos disponíveis para avaliação. Em 5.20 o ensaio funcional do script é alternativo. A avaliação comercial exige os appliances autorizados. |
| 5.21–5.22 | Uso de recursos e prazo estimado | Contexto sem teste próprio. |
| 6.02a, 6.02b | Bônus da VPN e ambiente esperado da Parte 1 | VPN funcional é bônus, com execução livre alternativa. O emulador GNS3 foi usado com sucesso para Linux. Para a Parte 1 o enunciado espera GNS3 ou Packet Tracer e a p. 2 especifica Cisco. O teste conjunto com IOS permanece pendente. |

As provas anteriores de [NETCONF no Junos](NETCONF-JUNOS.md), [Linux em namespaces](../lab/netconf/EVIDENCIAS.md) e [comparação com backup no outro painel](PORTAL-VALIDACAO.md) são independentes deste ensaio do Atlas.
