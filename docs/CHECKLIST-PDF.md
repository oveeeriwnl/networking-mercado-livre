# Checklist de aceite do desafio Networking Mercado Livre

**Parte 1: 28/28 na avaliação funcional; 26/28 no checklist estrito.** A automação rodou em Cisco IOS no CML. Na leitura estrita, permanecem a grafia literal da VLAN 50 e o formato da evidência final da CLI. GNS3 ou Packet Tracer são um critério de ambiente separado. [Ensaio clássico](EVIDENCIA-CML.md) · [Evidências no Atlas](EVIDENCIA-ATLAS-CML.md).

A banca pode operar S1 e S2 no Galpão de laboratório. Em S1, o Atlas configurou três VLANs por NETCONF/SSH e o console do convidado confirmou os nomes, inclusive a cedilha. O hostname observado foi `ML-S1` antes e depois. O teste confirmou backup e persistência após reiniciar o **Atlas**. A evidência de GNS3 identifica os convidados como Linux. [Como abrir a bancada](BANCA.md) · [Registro desta execução](ENSAIO-GALPAO.md)

Para reproduzir desde o clone, use o [guia Windows/WSL e Cisco DevNet CML](GUIA-BANCA-CML.md). A [galeria Cisco](evidencias/cml/README.md) relaciona cada ação, a prova independente e o limite do ensaio. A trilha de um IOL L2 comprova o caminho Cisco em CML. A execução com IOS em GNS3 ou Packet Tracer, prevista na p. 6, mantém aceite próprio.

## Resultado da Parte 1

**Score funcional: 28/28 (100%).** Conta a aplicação da VLAN 50 com a grafia ASCII observada no IOL e aceita para a demonstração, e a comprovação por coletas correlacionadas no console do mesmo ACCESS-01. **Checklist estrito: 26/28 (92,9%).** Nessa leitura, a grafia literal e a apresentação da captura final continuam abertas. As contagens incluem a entrega pública (6.01) e excluem VPN, bônus e o critério de ambiente da p. 6. São avaliações internas, não uma nota da banca.

| Ponto | Situação e próxima prova |
| --- | --- |
| **2.08 · VLAN 50** | Aplicação comprovada no Cisco com `VLAN_SEGURANCA`, grafia aceita para a demonstração. O PDF usa `VLAN_SEGURANÇA`; a imagem testada não preservou o Ç. A diferença não bloqueia a demo. Para marcar conformidade literal, comparar com `show vlan id 50` em uma imagem que preserve o nome. |
| **3.15 · Formato da evidência final** | A [coleta do console](evidencias/cml/logs/access-01-depois-vlans.console.txt) mostra as três VLANs do ACCESS-01 após a aplicação. Uma [coleta posterior no mesmo switch](evidencias/cml/logs/access-01-console-pos-aplicacao.txt) confirma o hostname novo na running e na startup, além da VLAN 20. A função está comprovada pelo conjunto; ainda não há uma captura de tela final publicada com o hostname novo e as três VLANs juntos na CLI. |
| **6.02b · Ambiente esperado** (critério separado) | Repetir com Cisco em GNS3 ou Packet Tracer. O IOS foi comprovado no CML; o ensaio GNS3 publicado foi com convidados Linux. [Roteiro GNS3](GNS3-DESAFIO.md) |

A [galeria](evidencias/cml/README.md#validação-somente-leitura) separa o print de divergência em fixture da prova de que o IOS manteve `VLAN_VOZ`. A releitura da startup confirma o salvamento observado. Não foi feito Stop/Start nem restauração do backup.

## Como ler a contagem

A conferência das seis páginas encontrou **59 marcadores impressos**. Por página são 0, 9, 18, 8, 22 e 2. Cada marcador e submarcador tem sua referência abaixo. Nas colunas de evidência, os números junto a “S1 Linux” indicam os prefixos dos arquivos no índice do ZIP. O relato no Git organiza os mesmos eventos em etapas. O último da p. 4 continua na p. 5 e conta uma vez. A contagem foi reconferida no original de seis páginas (SHA-256 `61d4b1f15abf93c89335a3fc89e6c8e644fe8fdf0296e05f02ff9bf01e98b35f`). O último da p. 6 reúne duas condições com resultados diferentes. Por isso, 6.02a trata do bônus VPN e 6.02b trata do ambiente da Parte 1. As 60 condições desses marcadores somam-se a quatro linhas de prosa identificadas por P (capa, objetivo geral, requisito introdutório da Parte 1 e requisito introdutório da Parte 2). O total é **64 linhas**. Repetições do enunciado em entregáveis e critérios conservam sua própria linha.

| Categoria | Comprovado | Alternativo | Simulado | Pendente | N/A | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Obrigatório | 35 | 0 | 0 | 2 | 0 | 37 |
| Bônus | 5 | 1 | 0 | 0 | 0 | 6 |
| Critério | 14 | 1 | 0 | 2 | 0 | 17 |
| Contexto | 0 | 0 | 0 | 0 | 4 | 4 |
| **Total** | **54** | **2** | **0** | **4** | **4** | **64** |

**Comprovado** indica evidência para o alcance específico da linha, como o formulário, um arquivo rastreado ou o conteúdo do plano. **Alternativo** indica execução funcional em outra plataforma. **Simulado** indica que a resposta do switch veio da fixture de CLI. **Pendente** indica que falta uma prova pedida. **N/A** identifica contexto sem entrega. Os dois critérios opcionais da p. 5 mantêm a classificação “critério”. A classificação documenta o que a banca pode inspecionar. A atribuição de nota é da banca.

## Página 1 · Apresentação

| Item | Categoria | Requisito | Status | Justificativa | Evidência | Ação que fecha |
| --- | --- | --- | --- | --- | --- | --- |
| 1.P1 | contexto | Capa do Laboratório de Candidatos Networking Mercado Livre. | N/A | Identifica o exercício. | Título na p. 1. | Sem ação de aceite. |

## Página 2 · Parte 1 e repositório

| Item | Categoria | Requisito | Status | Justificativa | Evidência | Ação que fecha |
| --- | --- | --- | --- | --- | --- | --- |
| 2.P1 | contexto | Objetivo geral do desafio. | N/A | Abrange automação Cisco por frontend, planejamento IPsec multivendor, validação e Git. | Enunciado, p. 2. As entregas aparecem nas duas partes abaixo. | Sem ação separada. |
| 2.P2 | obrigatório | Desenvolver em Python e Git a automação de VLANs e hostname em switch Cisco real ou simulado pelo frontend. | comprovado | O formulário clássico operou por Netmiko/SSH em IOL L2 no CML. A grafia da VLAN 50 tem condição própria em 2.08. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | A evidência de GNS3 ou Packet Tracer da p. 6 segue na linha 6.02b. |
| 2.01 | obrigatório | Repositório Git público. | comprovado | A API pública e a página do repositório responderam HTTP 200 sem login. | [Repositório público](https://github.com/oveeeriwnl/networking-mercado-livre) | Conferência concluída no passo 4. |
| 2.02 | obrigatório | Iniciar Git com README que apresente o projeto. | comprovado | O primeiro commit inclui a apresentação. | `git show 0260663:README.md` | Concluído. |
| 2.03 | obrigatório | Frontend para entrada de informações das VLANs. | comprovado | O formulário Flask recebe IDs e nomes editáveis. | [Tela do formulário](formulario.jpg) | Concluído para a entrada. |
| 2.04 | obrigatório | Permitir especificar pelo menos os três pares ID/nome. | comprovado | A tela e o teste de submissão integram três linhas editáveis. | [Campos e envio](../tests/test_web.py) | Concluído para a entrada. |
| 2.05 | obrigatório | ↳ 10 — `VLAN_DADOS`. | comprovado | Valor inicial exibido e validado na interface. | [Formulário](formulario.jpg) | Concluído para a entrada. |
| 2.06 | obrigatório | ↳ 20 — `VLAN_VOZ`. | comprovado | A expectativa pôde ser editada e restaurada pelo formulário. | [Alerta da VLAN 20](alerta-fixture.jpg) | Concluído para a entrada. |
| 2.07 | obrigatório | ↳ 50 — `VLAN_SEGURANÇA`. | comprovado | O literal com Ç chegou à comparação da fixture. | [Tabela com os três pares](aplicacao-fixture.jpg) · [S1 Linux, evidências 04b e 05](ENSAIO-GALPAO.md) | Concluído para a entrada. Confirmar a grafia na CLI do IOS em 2.08. |
| 2.08 | obrigatório | Aplicar no Cisco as VLANs recebidas do frontend, com biblioteca de rede. | pendente | O IOS confirmou 10 e 20. A VLAN 50 só ficou conforme depois que o operador aceitou VLAN_SEGURANCA como valor desejado. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | Repetir com imagem autorizada e confirmar na CLI o literal VLAN_SEGURANÇA. |
| 2.09 | obrigatório | Configurar um hostname. Campo editável opcional. | comprovado | Aplicação e console confirmaram a mudança de SW-BOOT para SWITCH-AUTOMATIZADO. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | Concluído para o hostname no ensaio CML. |

## Página 3 · Save, backup, validação, README e entregáveis

A validação da p. 3 usa os valores desejados que o operador enviou no formulário. A comparação com backup anterior e o backup avulso do Atlas são extensões. O envio do backup a servidor remoto é opcional. O projeto escolheu a cópia local privada.

| Item | Categoria | Requisito | Status | Justificativa | Evidência | Ação que fecha |
| --- | --- | --- | --- | --- | --- | --- |
| 3.01 | obrigatório | Salvar a configuração atual do switch na NVRAM. | comprovado | O portal registrou write memory confirmado e releu o hostname e as três VLANs no startup após validação ASCII. | [Formulário no CML](EVIDENCIA-CML.md) · [Hostname conferido na startup pelo console no Atlas](EVIDENCIA-ATLAS-CML.md#alteração-isolada-do-hostname) | Repetir a leitura após Stop/Start controlado. |
| 3.02 | obrigatório | Fazer backup local nomeado pelo hostname e data/hora, ou enviar a servidor remoto opcional. | comprovado | O formulário registrou cópia local privada verificada após a validação ASCII. | [Formulário no CML](EVIDENCIA-CML.md) · [Downloads verificados no Atlas](EVIDENCIA-ATLAS-CML.md) | No clássico, conferir de forma independente a cópia daquela sessão. |
| 3.03 | obrigatório | Após aplicar, validar VLANs e hostname contra o desejado. | comprovado | O formulário comparou os quatro itens na releitura real. A proposta com cedilha divergiu e a seguinte convergiu com ASCII. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | Falta a grafia literal conforme em 2.08. |
| 3.04 | obrigatório | Alertar claramente quando a configuração observada divergir. | comprovado | O alerta real destacou a VLAN 50 divergente e impediu salvar naquela operação. | [Formulário no CML](EVIDENCIA-CML.md) · [Alerta deliberado da VLAN 20 no Atlas em IOS](EVIDENCIA-ATLAS-CML.md#divergência-da-vlan-20-em-somente-validar) | Reproduzir o alerta da VLAN 20 no formulário clássico. |
| 3.05 | obrigatório | Commits regulares, significativos e descritivos. | comprovado | Histórico distingue app, testes, backup, VPN e evidências. | `git log --reverse --oneline` | Concluído no Git local. |
| 3.06 | obrigatório | README com as informações pedidas abaixo. | comprovado | Os subitens estão identificados nas linhas 3.07–3.11. | [README](../README.md) | Concluído para as seções obrigatórias. |
| 3.07 | obrigatório | ↳ Descrição geral do projeto. | comprovado | O README apresenta objetivo, trilhas de demonstração e arquitetura. | [README](../README.md) | Concluído. |
| 3.08 | obrigatório | ↳ Executar o script e instalar as dependências. | comprovado | Há instruções de clone, venv, dependências e inicialização. | [Clone limpo](../README.md#começar-por-um-clone-limpo) | Concluído para as instruções. |
| 3.09 | obrigatório | ↳ Interagir com o frontend. | comprovado | O roteiro explica editar, aplicar, validar e reproduzir o alerta. | [Comandos e operação](../README.md#montar-o-cenário-clássico-com-ios) · [Uso do formulário](EVIDENCIAS.md) | Concluído. |
| 3.10 | obrigatório | ↳ Informar notas relevantes da implementação. | comprovado | Constam proteção da gerência, backup local e limitações de persistência. | [Backup e recuperação](../README.md#backup-e-recuperação) | Concluído. |
| 3.11 | bônus | ↳ Opcional: capturas do frontend ou saída. | comprovado | A matriz do README contém links para a tela inicial e o alerta da VLAN 20. | [Formulário](formulario.jpg) · [Alerta](alerta-fixture.jpg) | Concluído. |
| 3.12 | obrigatório | Entregar a URL Git com fontes do backend e do frontend. | comprovado | O clone anônimo inclui o backend Flask e o formulário. | [Backend](../app.py) · [Frontend](../templates/index.html) | Conferência concluída no passo 4. |
| 3.13 | obrigatório | Entregar o README no repositório. | comprovado | Arquivo rastreado junto ao código. | [README](../README.md) | Concluído. |
| 3.14 | obrigatório | Evidência do funcionamento do frontend, no README ou em arquivo separado. | comprovado | Há capturas de navegador e tabela de resultado. | [Aplicação no navegador](aplicacao-fixture.jpg) · [S1 Linux, evidências 01–06](ENSAIO-GALPAO.md) | Concluído para o frontend. |
| 3.15 | obrigatório | Capturas da CLI do switch com VLANs criadas e hostname alterado. | pendente | O funcionamento está comprovado: a transcrição do ACCESS-01 contém as três VLANs e a releitura posterior no mesmo switch mostra o hostname novo. O status desta linha é estrito quanto à captura de tela final da CLI. | [Antes e depois](evidencias/cml/logs/antes-e-depois.md) · [Console com as três VLANs](evidencias/cml/logs/access-01-depois-vlans.console.txt) · [Console após renomear](evidencias/cml/logs/access-01-console-pos-aplicacao.txt) | Para a prova visual final, capturar o hostname e `show vlan brief` na mesma caixa após renomear. |
| 3.16 | obrigatório | Entregar o arquivo de backup ou indicar sua localização no README. | comprovado | O caminho do arquivo privado está documentado e o formulário confirmou a cópia da caixa no CML. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | A cópia integral permanece privada. |
| 3.17 | obrigatório | Evidência da execução da validação e dos alertas. | comprovado | O caderno registra o alerta da VLAN 50 e a validação positiva do formulário no IOL. | [Formulário no CML](EVIDENCIA-CML.md) · [Divergência deliberada e releitura no Atlas em IOS](EVIDENCIA-ATLAS-CML.md#divergência-da-vlan-20-em-somente-validar) | Repetir o ensaio deliberado no formulário clássico. |
| 3.18 | obrigatório | Entregar histórico demonstrando uso adequado de Git, se aplicável. | comprovado | Há histórico de alterações descritivas e o projeto usa Git. | `git log --graph --oneline --all` | Concluído localmente. Preservar o histórico ao distribuir. |

## Página 4 · Plano de automação da VPN

| Item | Categoria | Requisito | Status | Justificativa | Evidência | Ação que fecha |
| --- | --- | --- | --- | --- | --- | --- |
| 4.P1 | obrigatório | Planejar a automação IPsec FortiGate/Palo Alto no mesmo repositório Git. | comprovado | O Markdown versionado contém os dois equipamentos e acompanha a Parte 1. | `git ls-files app.py docs/PLANO_VPN_IPSEC.md` · [Plano](PLANO_VPN_IPSEC.md) | Concluído para a documentação. |
| 4.01 | obrigatório | Criar no Git um plano detalhado FortiGate ↔ Palo Alto, preferencialmente Markdown. | comprovado | O plano route-based documenta FortiOS 7.6.5 e PAN-OS 11.2. | [Plano](PLANO_VPN_IPSEC.md) | Concluído para planejamento. |
| 4.02 | obrigatório | ↳ Parâmetros de WAN, redes locais, endereços de túnel e fases 1 e 2. | comprovado | Constam WAN 192.0.2.1/.2, LANs distintas e 169.255.1.1/.2 no /30 exigido, IKEv2 e ESP compatíveis. | [Endereçamento e propostas](PLANO_VPN_IPSEC.md) | Concluído para o plano. |
| 4.03 | obrigatório | ↳ Identificar ferramentas e APIs para cada fabricante. | comprovado | FortiGate REST CMDB e PAN-OS XML API com escopo e consultas próprios. | [Métodos, objetos e XPaths](PLANO_VPN_IPSEC.md#como-materializar-o-plano-pelas-apis) | Concluído para o plano. |
| 4.04 | obrigatório | ↳ Descrever passos de configuração e estabelecimento do túnel. | comprovado | O fluxo descreve objetos, propostas, rotas, NAT, políticas e SAs. | [Ordem da automação](PLANO_VPN_IPSEC.md#ferramentas-e-ordem-de-execução) | Concluído para o plano. |
| 4.05 | obrigatório | ↳ Identificar particularidades da automação heterogênea. | comprovado | Distingue aplicação FortiOS, candidate/commit e job PAN-OS, seletores e recuperação parcial. | [Falha parcial](PLANO_VPN_IPSEC.md#falha-parcial-e-rollback) | Concluído para o plano. |
| 4.06 | obrigatório | ↳ Definir validação e alertas, comandos ou chamadas nos dois lados. | comprovado | As matrizes vinculam WAN, IKE, Child SA, retorno e contadores a uma ação. | [Validação operacional](PLANO_VPN_IPSEC.md#validação-operacional-planejada) | Concluído para o plano. |
| 4.07 | bônus | Se possível, incluir scripts ou configurações de exemplo dos dois fabricantes, mesmo parciais. | comprovado | No Git há exemplos conceituais dos dois lados, JSON de endereço FortiGate e XML de túnel PAN-OS. | [Exemplos no plano](PLANO_VPN_IPSEC.md#como-materializar-o-plano-pelas-apis) | Concluído no alcance conceitual aceito pelo PDF. |
| 4.08 | bônus | Se houver ambiente, incluir script de conectividade através do túnel. Continua na p. 5. | comprovado | O script executado inicia testes dos dois hosts através de uma VPN IPsec isolada com implementações livres. | [Script](../lab/vpn/ensaio.py) · [Saída](../lab/vpn/evidencia.txt) | Concluído no ambiente livre. O par comercial continua sem execução. |

## Página 5 · Entregáveis, critérios e instruções

As linhas 5.01–5.04 são entregáveis da Parte 2, 5.05–5.12 avaliam a Parte 1 e 5.13–5.20 avaliam a Parte 2. As duas últimas linhas são orientações.

| Item | Categoria | Requisito | Status | Justificativa | Evidência | Ação que fecha |
| --- | --- | --- | --- | --- | --- | --- |
| 5.01 | obrigatório | Entregar a Parte 2 no mesmo Git da Parte 1. | comprovado | Plano e código estão na mesma árvore e no mesmo histórico. | `git ls-files app.py docs/PLANO_VPN_IPSEC.md` | Concluído. |
| 5.02 | obrigatório | Entregar o plano detalhado em formato legível. | comprovado | O documento Markdown descreve construção, aplicação e verificação. | [Plano da VPN](PLANO_VPN_IPSEC.md) | Concluído. |
| 5.03 | bônus | Entregar scripts ou configurações de exemplo para FortiGate e Palo Alto, opcional. | comprovado | Os fragmentos de configuração dos dois fabricantes estão no Markdown versionado. Os arquivos da VPN livre pertencem a outros produtos. | [JSON e XML](PLANO_VPN_IPSEC.md#como-materializar-o-plano-pelas-apis) | Concluído para exemplos parciais. |
| 5.04 | bônus | Entregar script de teste de conectividade, opcional. | comprovado | Script rastreado exercita hosts, SAs, tráfego, perda e recuperação. | [Executor](../lab/vpn/ensaio.py) · [Medições](EVIDENCIA-VPN.md) | Concluído no ambiente livre. |
| 5.05 | critério | Funcionalidade e eficiência do script e do frontend. | comprovado | Aplicação e repetição com delta vazio no Cisco foram demonstradas por formulário e CLI de sessão. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | O literal da VLAN 50 é verificado no critério 5.08. |
| 5.06 | critério | Clareza e organização do backend/frontend. | comprovado | Há separação entre formulário, template e operações no equipamento. | [Flask](../app.py) · [Operações](../switch_ops.py) | Evidência disponível à banca. |
| 5.07 | critério | Design e usabilidade básica do frontend. | comprovado | A tela permite editar os pares, escolher a ação e ler resultados por item. | [Entrada](formulario.jpg) · [Saída](alerta-fixture.jpg) | Evidência disponível à banca. |
| 5.08 | critério | VLANs e hostname configurados corretamente pelo frontend. | pendente | Hostname e VLANs 10/20 ficaram conformes. A VLAN 50 só convergiu com a grafia ASCII explicitamente escolhida. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | Confrontar a grafia literal com show vlan id 50 em um IOS autorizado. |
| 5.09 | critério | Salvamento e backup implementados com sucesso. | comprovado | Write memory, releitura de startup e backup privado foram confirmados pelo portal no CML. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | Completar confronto independente e Stop/Start. |
| 5.10 | critério | Eficácia da validação e apresentação de alertas. | comprovado | A divergência da VLAN 50 apareceu no formulário e bloqueou o save. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | Completar o teste deliberado sem escrita da VLAN 20. |
| 5.11 | critério | Uso adequado de Git, commits e organização do repositório. | comprovado | Commits e estrutura estão disponíveis para inspeção. | `git log --oneline --stat` | Evidência disponível à banca. |
| 5.12 | critério | Qualidade e clareza do README. | comprovado | Há comandos por ambiente, primeiro diagnóstico e caminho de recuperação. | [README](../README.md) | Evidência disponível à banca. |
| 5.13 | critério | Compreensão dos conceitos de VPN IPsec. | comprovado | O plano relaciona IKEv2, Child SA, ESP, tráfego e políticas à ida/volta. | [Plano](PLANO_VPN_IPSEC.md) | Evidência disponível à banca. |
| 5.14 | critério | Definição correta dos parâmetros da VPN. | comprovado | O plano apresenta IP em cada ponta, redes distintas e seletores correspondentes. | [Parâmetros](PLANO_VPN_IPSEC.md#topologia-e-endereçamento) | Evidência disponível à banca. |
| 5.15 | critério | Qualidade, detalhe e viabilidade do plano. | comprovado | Há ordem de dependências, estratégia de execução e compensação por equipamento. | [Plano](PLANO_VPN_IPSEC.md) | Evidência documental disponível à banca. |
| 5.16 | critério | Identificação adequada das ferramentas e APIs. | comprovado | O plano especifica endpoints e operações de consulta e configuração por fabricante. | [APIs](PLANO_VPN_IPSEC.md#como-materializar-o-plano-pelas-apis) | Evidência disponível à banca. |
| 5.17 | critério | Compreensão dos desafios em ambientes heterogêneos. | comprovado | O plano distingue políticas, NAT, seletores e aplicação nos fabricantes. | [Recuperação parcial](PLANO_VPN_IPSEC.md#falha-parcial-e-rollback) | Evidência disponível à banca. |
| 5.18 | critério | Clareza e eficácia da validação e dos alertas propostos. | comprovado | Três cenários identificam o ponto de perda e a primeira checagem. | [Percurso e alertas](PLANO_VPN_IPSEC.md#packet-walk-e-alertas) | Evidência disponível à banca. |
| 5.19 | critério | Opcional: qualidade e utilidade dos exemplos dos fabricantes. | comprovado | Os dois exemplos indicam operação e pré-condições. A execução comercial continua sem comprovação. | [Exemplos por fabricante](PLANO_VPN_IPSEC.md) | Evidência disponível à banca para avaliar exemplos conceituais. |
| 5.20 | critério | Opcional: qualidade/funcionalidade do script de conectividade. | alternativo | A↔B 3/3 de cada origem, falha de retorno +2/+2/0/0, recuperação 2/2 e rekey 1/1. | [Medições do script](../lab/vpn/evidencia.txt) | A funcionalidade foi medida com dois peers livres. Se for avaliar o par comercial, testar o tráfego nesse par. |
| 5.21 | contexto | Uso de documentação, internet e outros recursos permitido. | N/A | Permissão ao candidato, sem entrega própria. | PDF p. 5, instruções. | Sem ação de aceite. |
| 5.22 | contexto | Prazo estimado de sete dias. | N/A | Estimativa de esforço, sem teste operacional. | PDF p. 5, instruções. | Sem ação de aceite. |

## Página 6 · Entrega e ambiente

| Item | Categoria | Requisito | Status | Justificativa | Evidência | Ação que fecha |
| --- | --- | --- | --- | --- | --- | --- |
| 6.01 | obrigatório | Entregar URL Git acessível com todo o código e a documentação. | comprovado | A página e o clone públicos foram verificados. O README mostra como conferir a revisão e o histórico. | [Repositório público](https://github.com/oveeeriwnl/networking-mercado-livre) · [Documentação](../README.md#começar-por-um-clone-limpo) | Conferência concluída no passo 4. |
| 6.02a | bônus | Simulação funcional da VPN, opcional. | alternativo | strongSwan/Libreswan negociaram IKEv2 e ESP. Os hosts tiveram 3/3 em cada sentido. A rota de retorno removida levou a 0/2 e sua restauração a 2/2. O par FortiGate/Palo Alto segue sem ensaio. | [SAs e contadores](../lab/vpn/evidencia.txt) · [Comando de repetição](EVIDENCIA-VPN.md) | Para atestar também o par comercial, repetir nos dois appliances autorizados e colher SAs e contadores em ambos. |
| 6.02b | critério | Ambiente esperado para a Parte 1, Packet Tracer ou GNS3. | pendente | O ensaio clássico chegou a IOS no CML. No GNS3 a prova feita permanece Linux. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | Executar a trilha clássica em um switch Cisco no ambiente esperado na p. 6. |

## O que falta para a banca

1. **Caixa Cisco e CLI.** No GNS3 da banca, o roteiro parte de um switch com apenas a gerência preparada. Pelo console, registrar `show version`, a linha de hostname e `show vlan brief` antes de usar o formulário clássico. Fixar a chave SSH da caixa pela gerência. No portal, aplicar os três pares e o hostname. Na CLI da mesma caixa, repetir a leitura do hostname e dos nomes completos de 10, 20 e 50. Registrar a grafia efetiva de `VLAN_SEGURANÇA` e eventual divergência. Uma imagem aceita em outro emulador pode demonstrar a p. 2. A linha 6.02b continua exigindo evidência própria. [Procedimento da banca](GNS3-DESAFIO.md)
2. **Persistência e backup.** Com os valores conformes, conferir a resposta a `write memory`, o hostname na startup e onde a imagem armazena os nomes das VLANs. Se ficarem em base separada, registrar essa limitação e verificar os dados após reinício autorizado do nó com a mesma mídia. No diretório privado indicado no README, reler a cópia identificada pelo hostname e horário, conferir permissões e validar os três pares. Guardar apenas trechos sanitizados da CLI e metadados da cópia como evidência compartilhável. [Backup e recuperação](../README.md#backup-e-recuperação)
3. **Alerta e repetição.** Na mesma caixa, reaplicar os mesmos valores e conferir delta vazio. No formulário, trocar só a expectativa da VLAN 20 por `VLAN_VOZ_TESTE` e acionar **Somente validar**. Capturar o esperado ao lado do observado. Restaurar apenas o campo do formulário e validar de novo. [Sequência demonstrada na fixture](EVIDENCIAS.md)
4. **Entrega pública verificada.** Em 03/12/2026 às 22h55min46s UTC, a página e o README abriram sem login. O clone anônimo confirmou a revisão inicial `ab33808d5a45529eb9cd4c5681a204449e443099`. A banca pode repetir a consulta de `main` e o teste de integridade. [Passos de verificação](../README.md#verificar-a-entrega-pública)

## Site Demo Cisco da revisão atual

O [registro do Site Demo](SITE-DEMO-CISCO.md) documenta o diagnóstico inicial em 5241, as seis portas cadastradas e a regressão visual histórica. O Site Demo é a revisão ampliada dos quatro nós. As linhas 2.P2, 2.08, 2.09, 3.01–3.04 e 3.15–3.17 exigem evidência correspondente no Cisco conforme o requisito. A prova GNS3 com Linux permanece válida como extensão. Para 6.02b, o teste conjunto usa um switch Cisco em GNS3 ou Packet Tracer conforme o enunciado. No ensaio controlado, o Chrome verificou aplicação, alerta da VLAN 20, delta vazio e o download com hash igual ao de uma segunda consulta de running sintético. O catálogo, o chassi e os testes controlados não mudam a contagem do PDF. Consulte o [aceite por runtime e papel](ACEITE-SITE-CISCO.md) para fechar as quatro identidades da extensão.

## Como reproduzir as evidências já existentes

No Bash do WSL, na raiz do clone e com a venv preparada conforme o README, `python -B -m unittest discover -s tests -v` repete a suíte clássica com CLI sintética, incluindo a troca do prompt, a validação do nome com cedilha, o save e as falhas de backup. O registro histórico dessa suíte contabiliza 31 testes. Para o navegador, `python -m tests.demo_fixture` inicia o formulário clássico em `127.0.0.1:5190` quando a porta está livre. O teste `tests.test_web.FormOverHTTP.test_aceitacao_http_com_cli_simulada` também verifica quatro POSTs e a releitura sem alterar a caixa na validação. [Resultado e capturas](EVIDENCIAS.md)

No Git local, `git show 0260663:README.md` recupera o README inicial. `git log --reverse --oneline` mostra os commits de implementação, ensaios e documentação. `git ls-files app.py switch_ops.py templates/index.html docs/PLANO_VPN_IPSEC.md` confirma os quatro artefatos na mesma árvore.

## Provas do site Linux fora da contagem do PDF

O caderno **Caderno-Atlas-Banca.pdf** e o índice **evidencias/INDICE.md** do ZIP privado **Atlas-Banca-evidencias.zip** correlacionam capturas do Chrome com as transcrições pela execução `galpao-20261203T202700Z`, em UTC. [Roteiro para a banca](BANCA.md) · [Registro do ensaio](ENSAIO-GALPAO.md)

| Onde conferir no caderno e no ZIP | O que a execução mostrou |
| --- | --- |
| 00 e 01, inventário e console inicial | GNS3 2.2.61 iniciou cinco convidados QEMU, o switch de gerência e o nó de conexão ao Atlas. No console de S1, às 20:45:54 UTC, havia somente a VLAN 1. A leitura no Atlas identificou as interfaces lógicas `swp1` e `swp2`. |
| 03, 04 e 05, portal e consoles | A prévia apontou três VLANs ausentes. A sessão NETCONF 9 enviou um `edit-config running`, releu a configuração e o estado operacional e executou `copy-config startup`. Às 20:47:40 UTC o console do S1 confirmou 10 `VLAN_DADOS`, 20 `VLAN_VOZ` e 50 `VLAN_SEGURANÇA`. S2 continuou com a VLAN 1. As VLANs novas apareceram na bridge. As portas de dados continuaram com a associação anterior. |
| 05a–05d e 07, esperado, observado e RPC | A expectativa `VLAN_VOZ_DIVERGENTE` revelou `VLAN_VOZ` como nome observado. Ao restaurar a proposta, a prévia voltou a zero linhas. A sessão 14 concluiu a reaplicação sem `edit-config` ou `copy-config`. |
| 02, 06 e 07a–07c, backups | O clique em **Criar backup** obteve uma cópia privada de `running`. Após reiniciar o Atlas, a sessão nova abriu o mesmo ID e SHA-256 e comparou 15 campos conformes. O XML permanece no backend. O caderno apresenta o recibo, o hash e o resultado da comparação. |

A execução de tráfego com tag 20 do [relatório de portabilidade](ACEITE-GNS3.md) pertence a outro ensaio. O [histórico da fixture Cisco](ENSAIO-CAMPUS.md) e a [execução nativa Junos](NETCONF-JUNOS.md) têm seus próprios registros.
