# Site Demo Cisco no Atlas Campus

## O que a bancada abria

As duas capturas fornecidas mostram a porta 5241 no Chrome Windows em 3 de dezembro de 2026. A leitura indicada na tela foi às 21:29:34 UTC. Em **Bancada**, o **Galpão de laboratório** continha S1 e S2. O perfil Linux bridge de S1 mostrava NETCONF sobre SSH, a série virtual ML-LNX-001 e as interfaces lógicas `swp1` e `swp2`. Em **Configuração**, o lado observado trazia as VLANs 1, 10, 20 e 50 e um alerta de leitura antiga. O rascunho permanecia editável e o controle de conteúdo integral pertencia ao NETCONF.

Às 21:52 UTC, a captura controlada confirmou que `campus.js` servido correspondia a `0b02b1d88337af14150c9f28afb0b6fe157555b6`. Às 21:54, a porta 5241 no Windows ainda chegava por `wslrelay` ao processo Ubuntu `python -B -m campus.banca --linux --porta 5241`, no clone `atlas-galpao-banca`. O inventário vinha do manifesto Linux privado e tinha dois nós e um enlace cadastrado. Os seis assets consultados correspondiam à árvore de trabalho. Um deles, `campus.js`, já tinha bytes diferentes de HEAD durante a edição desta rodada. O arquivo de estado e o manifesto permaneceram nas pastas privadas do perfil Linux. O chassi Cisco pertence ao perfil do Site Demo. A migração da porta 5241 deve selecionar o galpão correto preservando o acesso Linux, seu inventário e seu armazenamento privado. [Prova anterior Linux](ENSAIO-GALPAO.md)

## Instância da revisão em 5241

O Windows confirmou HTTP 200 em `http://127.0.0.1:5241/` após iniciar o modo `--integrado`. **Site Demo** abriu como galpão inicial, com CORE-01, ACCESS-01, ACCESS-02 e R1 e os três enlaces cadastrados. A API marcou as quatro matrículas como indisponíveis. Na tela, as caixas exibiram **Não matriculado**. Às 22:08 UTC, o atalho abriu uma sessão limpa em **Bancada**. O **Galpão de laboratório** continuou com S1/S2 matriculados e um enlace. O Chrome leu S1 por NETCONF sobre SSH e reencontrou os quatro registros de histórico, inclusive `4237441f0b0fdfd0ffb822508d9cdb98`, SHA-256 `483f0389eddfd3450e4987978ef13f88bc585c299c426a9592f902d3e507c6a2`. A volta ao Site Demo recuperou apenas os quatro nós cadastrados, sem alterações. O navegador conferiu as três ligações como cadastradas. Na bancada 3D e na vista frontal de ACCESS-01, as baias ilustrativas ficaram inertes, com zero interfaces lidas. Abrir a CLI mostrou a dependência de imagem, boot e matrícula e manteve o comando desabilitado.

Abra **Abrir Atlas Banca** na conta Windows que preparou a sessão. Para reproduzir a instância em outro laboratório, inicie `python -B -m campus.banca --integrado --porta 5241` na venv, com o estado privado e os manifestos dos perfis matriculados. Consulte a [entrada local](BANCA.md) e o [preparo das chaves e identidade Cisco](../lab/campus/README.md#quatro-consoles-e-cadastro-com-chave-conferida).

| Ação disponível na bancada | Comportamento |
|---|---|
| **Abrir CLI** | Abre a CLI de consulta da caixa selecionada. Com sessão autorizada e alvo matriculado, o backend envia por SSH um dos quatro comandos fixos, `show version`, `show interfaces`, `show running-config` ou `show vlan brief`. Para um prompt Cisco interativo independente, use o console do runtime indicado no [guia](../lab/campus/README.md). |
| **Trecho CLI da interface** | A interface escolhida no chassi conserva o identificador canônico do nó e da porta. Em um alvo acessível, a consulta lê o trecho de configuração de interface. O inspetor indica a fonte dos dados operacionais. |
| **Configuração** | **Running atual** apresenta a leitura do alvo e seu horário. **Proposta do portal** conserva o rascunho com prévia, diff e **Somente validar**. Expandir o running integral usa uma consulta privada. |
| **Backups** | Com fonte running-config e alvo autorizado, **Criar backup** grava um snapshot privado. **Baixar running-config integral** recupera o arquivo verificado daquele `backup_id` e nó. O backend compara duas capturas completas antes de registrar estabilidade e mantém distintas a escrita na NVRAM e a geração do arquivo. |

A execução com IOS exige abrir as quatro sessões autenticadas, exercer as operações por caixa e comparar o running integral com uma CLI independente no mesmo estado. A verificação da interface e dos endpoints com respostas controladas documenta o comportamento da aplicação. O galpão Linux usa as operações e o modelo NETCONF daquela trilha.

## Topologia cadastrada

| Dispositivo | Papel | IP e porta de gerência do lab | Transporte esperado |
|---|---|---|---|
| CORE-01 | Switch de núcleo | 172.31.247.2, Ethernet0/0 | CLI IOS por SSH |
| ACCESS-01 | Switch de acesso | 172.31.247.3, Ethernet0/0 | CLI IOS por SSH |
| ACCESS-02 | Switch de acesso | 172.31.247.4, Ethernet0/0 | CLI IOS por SSH |
| R1 | Roteador | 172.31.247.5, Ethernet0/0 | CLI IOS por SSH |

| Ponta no núcleo | Ponta remota | Cadastro de dados | Descoberta e estado Cisco |
|---|---|---|---|
| CORE-01 Ethernet0/1 | ACCESS-01 Ethernet0/1 | trunk, VLANs 10, 20, 50 e 901 | Pendente de leitura |
| CORE-01 Ethernet0/2 | ACCESS-02 Ethernet0/1 | trunk, VLANs 10, 20, 50 e 901 | Pendente de leitura |
| CORE-01 Ethernet0/3 | R1 Ethernet0/1 | VLAN 901 no núcleo e subinterface dot1Q em R1 | Pendente de leitura |

A tabela reflete o [cadastro do cenário](../lab/campus/scenario.json). Confira os nomes em `show interfaces`, a descoberta em CDP ou LLDP quando disponível, e o estado operacional nas duas pontas. Use o hostname, a versão e a série relidos em cada caixa antes de atribuir um resultado ao IOS. O vínculo permanece pelo identificador estável do alvo e da interface.

## Referência visual anterior

Os relatórios privados **Atlas-Campus-frentes-e-mapa.pdf** e **Atlas-Campus-evidencias-visuais.pdf** usam a CLI de fixture. Na base `022b297`, com o canvas a 76%, clicar no centro desenhado de Ethernet0/0 em ACCESS-01 manteve Ethernet0/1 no inspetor. O ensaio posterior selecionou Ethernet0/0. Outro teste pós-órbita mostrou Ethernet0/1 como trunk UP/UP com VLANs 10, 20, 50 e 901, nativa 1. Em viewport 390 × 844, toque em perspectiva e teclado na vista frontal selecionaram Ethernet0/1 de ACCESS-02. Em R1, a proporção 2D da primeira porta foi corrigida de 18,645:1 para 1,345:1 em 1440 px e de 8,445:1 para 1,348:1 em 390 px. Esses registros medem geometria, interação e dados simulados. [Ensaio anterior da interface](ENSAIO-SESSAO-CATALOGO.md)

No Git, `9324fb3` corrige a proporção frontal. A correção `635543b` em `campus/static/scene.js` converte coordenadas do navegador pela área real do canvas e pelas dimensões do quadro. Ela exige o mesmo nó e a mesma porta no começo e no fim do gesto e impede que arrastar selecione uma porta. A regressão está em [tests/chassis-picking.test.js](../tests/chassis-picking.test.js).

## Ensaio controlado e inventário disponível

Na 5244, a fixture executou o mesmo fluxo da interface com respostas sintéticas. A janela de CLI mostrou a identidade sintética de cada um dos quatro IDs. Em ACCESS-01, o Chrome girou o chassi de 0,48 para 0,82 rad e alternou Ethernet0/1, Ethernet0/0 com o canvas a 76% e Ethernet0/1. A primeira linha da configuração retornada acompanhou cada porta. O ensaio verificou a vista frontal por teclado e a seleção em viewport 390 × 844 após órbita e por toque. Comparou Ethernet0/1 UP/UP, Ethernet0/2 admin-down/down e Ethernet0/3 UP/down. A leitura explícita da porta traz fonte e horário próprios; o snapshot global com mais de cinco minutos é marcado como leitura anterior. O lab em 5241 conserva sua própria fonte e suas matrículas.

Os catálogos consultados no Windows e no WSL não apresentaram mídia Cisco autorizada para iniciar os papéis nesta rodada. Resultado de runtime em IOS: **0/3 switches L2 e 0/1 roteador L3**. O Ubuntu que atende 5241 estava sem socket Docker. O JuniperLab tinha Containerlab 0.79.0 e cinco contêineres ativos no Docker consultado, sem tag ou contêiner Cisco. As referências de exemplo `vrnetlab/cisco_iol:L2-17.12.01` para os três switches e `vrnetlab/cisco_iol:17.12.01` para R1 estavam ausentes. O Docker Desktop estava parado. A versão efetiva de cada função será a lida em `show version` depois da matrícula. O controlador GNS3 2.2.61 do galpão usava QEMU 10.2.1 e enumerou APP, dois switches Linux, dois hosts, o switch de gerência e a conexão ao Atlas. O console serial independente de S1 confirmou Alpine 3.22.8, VLANs 1/10/20/50 em `br0` e VLAN 1 em `swp2`. S2 conservava somente VLAN 1. O pré-voo dos perfis IOL e IOSv conferiu estaticamente quatro nós e três enlaces. [Prova GNS3 Linux](ACEITE-GNS3.md)

## Ciclo de configuração, validação e backup na fixture

Entre 22:07:51 e 22:07:56 UTC, o Chrome da fixture abriu a sessão sem código da caixa e selecionou ACCESS-01. O cenário inicial tinha 10 `VLAN_DADOS`, 20 `VOZ_ANTIGA` e VLAN 50 ausente. A prévia preservou 10 e as entradas extras, alterou 20, acrescentou 50 e propôs hostname `ACCESS-01-TESTE`. A aplicação relida conservou `VLAN_SEGURANÇA`; a startup e a resposta de `write memory` vieram do simulador. A mudança só no rascunho para `VLAN_VOZ_DIVERGENTE` gerou alerta, com `VLAN_VOZ` em duas consultas sintéticas e nenhuma escrita nessa etapa. Restaurar a proposta produziu delta de zero linhas.

Em **Backups**, a cópia running **0fe55cb1a2dc22ed697d29a0e6b832d5** registrou **854 bytes**. O arquivo transferido e reaberto no Windows, o histórico e um novo `show running-config` nessa fixture concordaram no SHA-256 `d77604ed545e8b4843c58029f43cf0ddcd6bec73736bfd33e0548475d67cef2a`. O conferente validou hostname e presença de seções de interfaces e VTY. O caderno guarda o recibo e os hashes. A configuração integral continua privada.

## Como repetir com IOS autorizado

Em Bash no WSL do operador, na raiz do clone e com a venv ativa, confira a topologia e a disponibilidade antes da subida.

```bash
python3 -B lab/campus/campus.py check
python3 -B lab/campus/campus.py preflight
python3 -B lab/campus/campus.py status
```

A receita [Campus no WSL](../lab/campus/README.md) define referências distintas para IOL L2 e IOL L3, o executor e a matrícula com chave de host e identidade obtidas pelo console. Pré-validação e renderização do cadastro funcionam sem iniciar imagens. O roteiro [Campus no GNS3](GNS3.md) usa o ambiente e a imagem autorizada da banca. A [Parte 1 do PDF](GNS3-DESAFIO.md) continua disponível em um switch Cisco com o Flask original.

1. Abra as quatro CLIs autorizadas pela própria bancada. Para cada caixa registre prompt, hostname, gerência, `show version`, `show inventory`, `show interfaces` e `show running-config` no ambiente privado. Compare a mesma caixa no backend e na CLI independente.
2. Selecione ACCESS-01. Gire o chassi, escolha duas portas vizinhas, repita com escala reduzida e viewport móvel. Confira cada identificador com `show interfaces INTERFACE` e `show running-config interface INTERFACE`. Registre UP/UP e um estado de DOWN comprovados, com fonte e hora. R1 usa propriedades roteadas.
3. Gere a prévia de hostname e VLANs na caixa escolhida. Confira o delta, aplique, releia e salve quando indicado. Use `show vlan brief` e `show startup-config` para conferir a grafia e a persistência. Verifique onde o NOS mantém a base VLAN. Mude apenas o esperado da VLAN 20 em **Somente validar** e confira pela CLI que a caixa é a mesma e conserva `VLAN_VOZ`.
4. Crie o backup avulso pela sessão local autorizada e compare o arquivo integral, em estado estável, com `terminal length 0` e `show running-config` em outra CLI. Registre hostname observado, fonte, horário, tamanho, hash e método de comparação. Não inclua running integral, credenciais, chaves, imagem, licença ou a base de backups no pacote público.

O aceite IOS requer três instâncias L2 e um roteador executando versões autorizadas no runtime escolhido, mais as leituras e ações acima. O [roteiro de aceite por runtime](ACEITE-SITE-CISCO.md) confronta os catálogos locais, os perfis GNS3 e cada papel pendente. O relatório de ensaio deve registrar cada papel iniciado, a fonte de cada dado, o modo de transporte, a primeira causa de bloqueio e as verificações que puderam ser feitas.
