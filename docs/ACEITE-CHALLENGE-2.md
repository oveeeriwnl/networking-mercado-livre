# Challenge 2 · Score e aceite

**Resultado: 7/7 requisitos obrigatórios distintos (100% no escopo documental).** O enunciado original nas pp. 4–6 pede o **plano de automação** FortiGate ↔ Palo Alto no mesmo Git da Parte 1. A p. 6 não exige simulação funcional da VPN. Esta é uma avaliação de cobertura, não uma nota da banca nem a certificação do par comercial. A [matriz do PDF](CHECKLIST-PDF.md#página-4--plano-de-automação-da-vpn) também mantém as repetições do enunciado, somando 9/9 linhas obrigatórias da Parte 2. A URL pública (6.01) é a condição de entrega compartilhada; os critérios qualitativos e bônus não entram no score.

## Requisitos obrigatórios

| Item do PDF | Requisito e evidência verificável | Score |
| --- | --- | ---: |
| 4.01 / 5.02 | Plano detalhado, legível e versionado: [plano FortiOS 7.6.5 ↔ PAN-OS 11.2](PLANO_VPN_IPSEC.md). | **1/1** |
| 4.02 | WANs, LANs, `169.255.1.0/30` com IP por ponta, IKE/ESP e seletores espelhados: [endereçamento](PLANO_VPN_IPSEC.md#topologia-e-endereçamento) e [propostas](PLANO_VPN_IPSEC.md#propostas-e-seletores). | **1/1** |
| 4.03 | Ferramentas/APIs dos dois fabricantes: [REST CMDB e SSH no FortiGate, XML API no Palo Alto](PLANO_VPN_IPSEC.md#ferramentas-e-ordem-de-execução). | **1/1** |
| 4.04 | Sequência de pré-validação, delta, objetos, interfaces, políticas, NAT, rotas, ativação e aceitação: [ordem de execução](PLANO_VPN_IPSEC.md#ferramentas-e-ordem-de-execução). | **1/1** |
| 4.05 | Particularidades multivendor: contexto VDOM/VSYS, gravação ativa versus candidate/commit, seletores e [recuperação de falha parcial](PLANO_VPN_IPSEC.md#falha-parcial-e-rollback). | **1/1** |
| 4.06 | Estratégia de verificação e alertas por camada, com comandos para os dois lados: [validação operacional](PLANO_VPN_IPSEC.md#validação-operacional-planejada) e [packet walk](PLANO_VPN_IPSEC.md#packet-walk-e-alertas). A estratégia está documentada; alertas comerciais não foram executados. | **1/1** |
| 4.P1 / 5.01 | Mesmo repositório da Parte 1: o [README central](../README.md) liga as duas entregas, e o [histórico original](https://github.com/oveeeriwnl/networking-mercado-livre/commits/main/) permanece na `main`. | **1/1** |

## Bônus e validação operacional

| Item | Situação | Limite |
| --- | --- | --- |
| 4.07 / 5.03 · exemplos dos dois fabricantes | **Entregue no escopo opcional.** JSON de objeto FortiGate, XML de túnel e Proxy ID no Palo Alto, mais mapeamento de campos e XPaths no [plano](PLANO_VPN_IPSEC.md#como-materializar-o-plano-pelas-apis). | São exemplos conceituais/parciais, não um executor de ponta a ponta nem payloads aceitos em aparelhos. |
| 4.08 / 5.04 · script de conectividade | **Entregue e executado no Linux.** [Script](../lab/vpn/ensaio.py) e [registro do ensaio](../lab/vpn/evidencia.txt). | Não chama CMDB/XML API, não automatiza o commit PAN-OS e não consulta contadores dos firewalls comerciais. |
| 6.02a · simulação funcional | **Demonstrada em ambiente alternativo.** [strongSwan ↔ Libreswan em WSL2](EVIDENCIA-VPN.md). | Simulação do par FortiGate ↔ Palo Alto **pendente**. |

### O que o ensaio Linux realmente comprovou

Ensaio `23783f5d`, 3 de dezembro de 2026 (UTC), strongSwan 5.9.14 / Libreswan 5.2. A VTI leva o pacote à política XFRM pelos seletores LAN↔LAN e o ESP cruza a WAN isolada. O IP do túnel fica fora dos seletores; o aceite parte dos hosts.

- WAN **2/2** antes do IKE; IKEv2 e Child SA instaladas; tráfego **3/3** originado de A e **3/3** originado de B. Na amostra da WAN: seis ESP por sentido, zero ICMP interno.
- Sem a rota B → LAN A: **0/2**; duas solicitações chegaram e duas respostas saíram do host B, mas a FIB do gateway B estava sem retorno. Deltas **+2/+2/0/0**, na ordem A encapsula, B desencapsula, B encapsula, A desencapsula.
- Com a rota restaurada: **2/2** e **+2/+2/+2/+2**. Rekey manual da Child SA **#1 → #2** com ECP-384 e ping posterior **1/1**. O ensaio não equivale a esperar a renovação natural no lifetime comercial.

Não há evidência de autenticação nas APIs FortiGate/PAN-OS, configuração ativa comercial, commit PAN-OS, regras/zonas/NAT dos fabricantes, negociação entre os appliances ou tráfego nesse par.

## Próximos passos, em ordem

A entrega documental não tem débito obrigatório. Para obter também comprovação operacional nos fabricantes, execute em um lab autorizado, separado do Desafio 1:

1. **P1 · Preparar bancada e inventário.** Disponibilizar FortiGate, PAN-OS e dois hosts; registrar versão/modelo, interfaces, contexto, gerência, baseline e backup. Validar certificados e fazer consultas de leitura. Conferir o esquema CMDB da build e os XPaths no API Browser do aparelho antes de escrever.
2. **P2 · Conferir o delta e ativar.** Validar IDs, propostas, seletores, rotas, prioridades de regras, NAT e escopo da candidate. Revisar o delta sem aplicar primeiro. Em lab, acompanhar o job PAN-OS até `FIN/OK`, reler a configuração ativa, habilitar as políticas FortiGate e verificar que uma segunda passagem não cria objetos duplicados.
3. **P3 · Provar controle e tráfego.** Registrar WAN, IKE SA, Child SA e seu seletor efetivo; iniciar ping de A e de B; correlacionar consulta de rota, regra/NAT e deltas de encapsulamento/desencapsulamento por direção. Repetir a falha e recuperação da rota em janela controlada. Separar rekey forçado de rekey por lifetime.
4. **P4 · Publicar evidência revisável.** Guardar horário UTC, versões, comandos, resultado do commit e as janelas de contadores; incluir falhas e resultados negativos. Sanitizar PSK, tokens, chaves e exportações brutas antes de publicar. Só então mover o ensaio comercial de pendente para comprovado.
