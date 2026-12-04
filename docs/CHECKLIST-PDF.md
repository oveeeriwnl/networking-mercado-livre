# Checklist de aceite do desafio Networking Mercado Livre

**Todos os obrigat�rios foram cumpridos? N�o.** Dos 37, h� 35 comprovados, 0 simulados e 2 pendentes. O formul�rio cl�ssico rodou em IOS no CML. Faltam a grafia literal confirmada para a VLAN 50 e a captura independente da CLI com as tr�s VLANs. GNS3 ou Packet Tracer seguem como crit�rio separado. [Ensaio Cisco CML](EVIDENCIA-CML.md)

A banca pode operar S1 e S2 no Galp�o de laborat�rio. Em S1, o Atlas configurou tr�s VLANs por NETCONF/SSH e o console do convidado confirmou os nomes, inclusive a cedilha. O hostname observado foi `ML-S1` antes e depois. O teste confirmou backup e persist�ncia ap�s reiniciar o **Atlas**. A evid�ncia de GNS3 identifica os convidados como Linux. [Como abrir a bancada](BANCA.md) � [Registro desta execu��o](ENSAIO-GALPAO.md)

Para reproduzir desde o clone, use o [guia Windows/WSL e Cisco DevNet CML](GUIA-BANCA-CML.md). A [galeria Cisco](evidencias/cml/README.md) relaciona cada a��o, a prova independente e o limite do ensaio. A trilha de um IOL L2 comprova o caminho Cisco em CML. A execu��o com IOS em GNS3 ou Packet Tracer, prevista na p. 6, mant�m aceite pr�prio.

## Resultado da Parte 1

**26 dos 28 itens obrigatórios mapeados para a Parte 1 têm evidência.** Esta contagem inclui a entrega pública (6.01), mas exclui os itens da VPN, os bônus e os critérios de avaliação. Não é nota nem aceite da banca.

| O que falta | Como fechar |
| --- | --- |
| **2.08 · Aplicação literal da VLAN 50** | Aplicar `VLAN_SEGURANÇA` pelo formulário e obter exatamente esse nome em `show vlan id 50`. O IOS XE 17.15.1 testado devolveu `VLAN_SEGURANCA`; documentar o desvio não o torna conforme. O critério 5.08 depende da mesma prova. |
| **3.15 · Captura CLI da mesma caixa** | No mesmo switch após a aplicação, registrar `show running-config \| include ^hostname`, `show vlan brief` e, se necessário, `show vlan id 50`. A galeria atual mostra as três VLANs na consulta do ACCESS-02 e o hostname final no console do ACCESS-01; não substitui a captura combinada de uma caixa no ensaio clássico. |
| **6.02b · Ambiente esperado** (critério separado) | Repetir a trilha com Cisco em GNS3 ou Packet Tracer. O IOS foi comprovado no CML; o ensaio GNS3 publicado foi com convidados Linux. [Roteiro GNS3](GNS3-DESAFIO.md) |

O alerta de divergência da VLAN 20 está comprovado no Cisco por releitura e CLI, sem alteração no equipamento. O [print no índice](evidencias/cml/README.md#validação-somente-leitura) mostra o mesmo contraste em **fixture** e não é apresentado como print do IOS. O save confirma a releitura da startup; não foi feito Stop/Start do switch nem restauração do backup.

## Como ler a contagem

A confer�ncia das seis p�ginas encontrou **59 marcadores impressos**. Por p�gina s�o 0, 9, 18, 8, 22 e 2. Cada marcador e submarcador tem sua refer�ncia abaixo. Nas colunas de evid�ncia, os n�meros junto a "S1 Linux" indicam os prefixos dos arquivos no �ndice do ZIP. O relato no Git organiza os mesmos eventos em etapas. O �ltimo da p. 4 continua na p. 5 e conta uma vez. A contagem foi reconferida no original de seis p�ginas (SHA-256 `61d4b1f15abf93c89335a3fc89e6c8e644fe8fdf0296e05f02ff9bf01e98b35f`). O �ltimo da p. 6 re�ne duas condi��es com resultados diferentes. Por isso, 6.02a trata do b�nus VPN e 6.02b trata do ambiente da Parte 1. As 60 condi��es desses marcadores somam-se a quatro linhas de prosa identificadas por P (capa, objetivo geral, requisito introdut�rio da Parte 1 e requisito introdut�rio da Parte 2). O total � **64 linhas**. Repeti��es do enunciado em entreg�veis e crit�rios conservam sua pr�pria linha.

| Categoria | Comprovado | Alternativo | Simulado | Pendente | N/A | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Obrigat�rio | 35 | 0 | 0 | 2 | 0 | 37 |
| B�nus | 5 | 1 | 0 | 0 | 0 | 6 |
| Crit�rio | 14 | 1 | 0 | 2 | 0 | 17 |
| Contexto | 0 | 0 | 0 | 0 | 4 | 4 |
| **Total** | **54** | **2** | **0** | **4** | **4** | **64** |

**Comprovado** indica evid�ncia para o alcance espec�fico da linha, como o formul�rio, um arquivo rastreado ou o conte�do do plano. **Alternativo** indica execu��o funcional em outra plataforma. **Simulado** indica que a resposta do switch veio da fixture de CLI. **Pendente** indica que falta uma prova pedida. **N/A** identifica contexto sem entrega. Os dois crit�rios opcionais da p. 5 mant�m a classifica��o "crit�rio". A classifica��o documenta o que a banca pode inspecionar. A atribui��o de nota � da banca.

## P�gina 1 � Apresenta��o

| Item | Categoria | Requisito | Status | Justificativa | Evid�ncia | A��o que fecha |
| --- | --- | --- | --- | --- | --- | --- |
| 1.P1 | contexto | Capa do Laborat�rio de Candidatos Networking Mercado Livre. | N/A | Identifica o exerc�cio. | T�tulo na p. 1. | Sem a��o de aceite. |

## P�gina 2 � Parte 1 e reposit�rio

| Item | Categoria | Requisito | Status | Justificativa | Evid�ncia | A��o que fecha |
| --- | --- | --- | --- | --- | --- | --- |
| 2.P1 | contexto | Objetivo geral do desafio. | N/A | Abrange automa��o Cisco por frontend, planejamento IPsec multivendor, valida��o e Git. | Enunciado, p. 2. As entregas aparecem nas duas partes abaixo. | Sem a��o separada. |
| 2.P2 | obrigat�rio | Desenvolver em Python e Git a automa��o de VLANs e hostname em switch Cisco real ou simulado pelo frontend. | comprovado | O formul�rio cl�ssico operou por Netmiko/SSH em IOL L2 no CML. A grafia da VLAN 50 tem condi��o pr�pria em 2.08. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | A evid�ncia de GNS3 ou Packet Tracer da p. 6 segue na linha 6.02b. |
| 2.01 | obrigat�rio | Reposit�rio Git p�blico. | comprovado | A API p�blica e a p�gina do reposit�rio responderam HTTP 200 sem login. | [Reposit�rio p�blico](https://github.com/oveeeriwnl/networking-mercado-livre) | Confer�ncia conclu�da no passo 4. |
| 2.02 | obrigat�rio | Iniciar Git com README que apresente o projeto. | comprovado | O primeiro commit inclui a apresenta��o. | `git show 0260663:README.md` | Conclu�do. |
| 2.03 | obrigat�rio | Frontend para entrada de informa��es das VLANs. | comprovado | O formul�rio Flask recebe IDs e nomes edit�veis. | [Tela do formul�rio](formulario.jpg) | Conclu�do para a entrada. |
| 2.04 | obrigat�rio | Permitir especificar pelo menos os tr�s pares ID/nome. | comprovado | A tela e o teste de submiss�o integram tr�s linhas edit�veis. | [Campos e envio](../tests/test_web.py) | Conclu�do para a entrada. |
| 2.05 | obrigat�rio | ? 10 - `VLAN_DADOS`. | comprovado | Valor inicial exibido e validado na interface. | [Formul�rio](formulario.jpg) | Conclu�do para a entrada. |
| 2.06 | obrigat�rio | ? 20 - `VLAN_VOZ`. | comprovado | A expectativa p�de ser editada e restaurada pelo formul�rio. | [Alerta da VLAN 20](alerta-fixture.jpg) | Conclu�do para a entrada. |
| 2.07 | obrigat�rio | ? 50 - `VLAN_SEGURAN�A`. | comprovado | O literal com � chegou � compara��o da fixture. | [Tabela com os tr�s pares](aplicacao-fixture.jpg) � [S1 Linux, evid�ncias 04b e 05](ENSAIO-GALPAO.md) | Conclu�do para a entrada. Confirmar a grafia na CLI do IOS em 2.08. |
| 2.08 | obrigat�rio | Aplicar no Cisco as VLANs recebidas do frontend, com biblioteca de rede. | pendente | O IOS confirmou 10 e 20. A VLAN 50 s� ficou conforme depois que o operador aceitou VLAN_SEGURANCA como valor desejado. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | Repetir com imagem autorizada e confirmar na CLI o literal VLAN_SEGURAN�A. |
| 2.09 | obrigat�rio | Configurar um hostname. Campo edit�vel opcional. | comprovado | Aplica��o e console confirmaram a mudan�a de SW-BOOT para SWITCH-AUTOMATIZADO. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | Conclu�do para o hostname no ensaio CML. |

## P�gina 3 � Save, backup, valida��o, README e entreg�veis

A valida��o da p. 3 usa os valores desejados que o operador enviou no formul�rio. A compara��o com backup anterior e o backup avulso do Atlas s�o extens�es. O envio do backup a servidor remoto � opcional. O projeto escolheu a c�pia local privada.

| Item | Categoria | Requisito | Status | Justificativa | Evid�ncia | A��o que fecha |
| --- | --- | --- | --- | --- | --- | --- |
| 3.01 | obrigat�rio | Salvar a configura��o atual do switch na NVRAM. | comprovado | O portal registrou write memory confirmado e releu o hostname e as tr�s VLANs no startup ap�s valida��o ASCII. | [Formul�rio no CML](EVIDENCIA-CML.md) � [Hostname conferido na startup pelo console no Atlas](EVIDENCIA-ATLAS-CML.md#altera��o-isolada-do-hostname) | Repetir a leitura ap�s Stop/Start controlado. |
| 3.02 | obrigat�rio | Fazer backup local nomeado pelo hostname e data/hora, ou enviar a servidor remoto opcional. | comprovado | O formul�rio registrou c�pia local privada verificada ap�s a valida��o ASCII. | [Formul�rio no CML](EVIDENCIA-CML.md) � [Downloads verificados no Atlas](EVIDENCIA-ATLAS-CML.md) | No cl�ssico, conferir de forma independente a c�pia daquela sess�o. |
| 3.03 | obrigat�rio | Ap�s aplicar, validar VLANs e hostname contra o desejado. | comprovado | O formul�rio comparou os quatro itens na releitura real. A proposta com cedilha divergiu e a seguinte convergiu com ASCII. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | Falta a grafia literal conforme em 2.08. |
| 3.04 | obrigat�rio | Alertar claramente quando a configura��o observada divergir. | comprovado | O alerta real destacou a VLAN 50 divergente e impediu salvar naquela opera��o. | [Formul�rio no CML](EVIDENCIA-CML.md) � [Alerta deliberado da VLAN 20 no Atlas em IOS](EVIDENCIA-ATLAS-CML.md#diverg�ncia-da-vlan-20-em-somente-validar) | Reproduzir o alerta da VLAN 20 no formul�rio cl�ssico. |
| 3.05 | obrigat�rio | Commits regulares, significativos e descritivos. | comprovado | Hist�rico distingue app, testes, backup, VPN e evid�ncias. | `git log --reverse --oneline` | Conclu�do no Git local. |
| 3.06 | obrigat�rio | README com as informa��es pedidas abaixo. | comprovado | Os subitens est�o identificados nas linhas 3.07-3.11. | [README](../README.md) | Conclu�do para as se��es obrigat�rias. |
| 3.07 | obrigat�rio | ? Descri��o geral do projeto. | comprovado | O README apresenta objetivo, trilhas de demonstra��o e arquitetura. | [README](../README.md) | Conclu�do. |
| 3.08 | obrigat�rio | ? Executar o script e instalar as depend�ncias. | comprovado | H� instru��es de clone, venv, depend�ncias e inicializa��o. | [Clone limpo](../README.md#come�ar-por-um-clone-limpo) | Conclu�do para as instru��es. |
| 3.09 | obrigat�rio | ? Interagir com o frontend. | comprovado | O roteiro explica editar, aplicar, validar e reproduzir o alerta. | [Comandos e opera��o](../README.md#montar-o-cen�rio-cl�ssico-com-ios) � [Uso do formul�rio](EVIDENCIAS.md) | Conclu�do. |
| 3.10 | obrigat�rio | ? Informar notas relevantes da implementa��o. | comprovado | Constam prote��o da ger�ncia, backup local e limita��es de persist�ncia. | [Backup e recupera��o](../README.md#backup-e-recupera��o) | Conclu�do. |
| 3.11 | b�nus | ? Opcional: capturas do frontend ou sa�da. | comprovado | A matriz do README cont�m links para a tela inicial e o alerta da VLAN 20. | [Formul�rio](formulario.jpg) � [Alerta](alerta-fixture.jpg) | Conclu�do. |
| 3.12 | obrigat�rio | Entregar a URL Git com fontes do backend e do frontend. | comprovado | O clone an�nimo inclui o backend Flask e o formul�rio. | [Backend](../app.py) � [Frontend](../templates/index.html) | Confer�ncia conclu�da no passo 4. |
| 3.13 | obrigat�rio | Entregar o README no reposit�rio. | comprovado | Arquivo rastreado junto ao c�digo. | [README](../README.md) | Conclu�do. |
| 3.14 | obrigat�rio | Evid�ncia do funcionamento do frontend, no README ou em arquivo separado. | comprovado | H� capturas de navegador e tabela de resultado. | [Aplica��o no navegador](aplicacao-fixture.jpg) � [S1 Linux, evid�ncias 01-06](ENSAIO-GALPAO.md) | Conclu�do para o frontend. |
| 3.15 | obrigat�rio | Capturas da CLI do switch com VLANs criadas e hostname alterado. | pendente | O console confirma IOS, SSH e hostname alterado. Os nomes das VLANs foram relidos pelo portal e falta a captura dos tr�s diretamente na CLI. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | Capturar show vlan brief e show vlan id 50 na mesma caixa. |
| 3.16 | obrigat�rio | Entregar o arquivo de backup ou indicar sua localiza��o no README. | comprovado | O caminho do arquivo privado est� documentado e o formul�rio confirmou a c�pia da caixa no CML. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | A c�pia integral permanece privada. |
| 3.17 | obrigat�rio | Evid�ncia da execu��o da valida��o e dos alertas. | comprovado | O caderno registra o alerta da VLAN 50 e a valida��o positiva do formul�rio no IOL. | [Formul�rio no CML](EVIDENCIA-CML.md) � [Diverg�ncia deliberada e releitura no Atlas em IOS](EVIDENCIA-ATLAS-CML.md#diverg�ncia-da-vlan-20-em-somente-validar) | Repetir o ensaio deliberado no formul�rio cl�ssico. |
| 3.18 | obrigat�rio | Entregar hist�rico demonstrando uso adequado de Git, se aplic�vel. | comprovado | H� hist�rico de altera��es descritivas e o projeto usa Git. | `git log --graph --oneline --all` | Conclu�do localmente. Preservar o hist�rico ao distribuir. |

## P�gina 4 � Plano de automa��o da VPN

| Item | Categoria | Requisito | Status | Justificativa | Evid�ncia | A��o que fecha |
| --- | --- | --- | --- | --- | --- | --- |
| 4.P1 | obrigat�rio | Planejar a automa��o IPsec FortiGate/Palo Alto no mesmo reposit�rio Git. | comprovado | O Markdown versionado cont�m os dois equipamentos e acompanha a Parte 1. | `git ls-files app.py docs/PLANO_VPN_IPSEC.md` � [Plano](PLANO_VPN_IPSEC.md) | Conclu�do para a documenta��o. |
| 4.01 | obrigat�rio | Criar no Git um plano detalhado FortiGate  Palo Alto, preferencialmente Markdown. | comprovado | O plano route-based documenta FortiOS 7.6.5 e PAN-OS 11.2. | [Plano](PLANO_VPN_IPSEC.md) | Conclu�do para planejamento. |
| 4.02 | obrigat�rio | ? Par�metros de WAN, redes locais, endere�os de t�nel e fases 1 e 2. | comprovado | Constam WAN 192.0.2.1/.2, LANs distintas e 169.255.1.1/.2 no /30 exigido, IKEv2 e ESP compat�veis. | [Endere�amento e propostas](PLANO_VPN_IPSEC.md) | Conclu�do para o plano. |
| 4.03 | obrigat�rio | ? Identificar ferramentas e APIs para cada fabricante. | comprovado | FortiGate REST CMDB e PAN-OS XML API com escopo e consultas pr�prios. | [M�todos, objetos e XPaths](PLANO_VPN_IPSEC.md#como-materializar-o-plano-pelas-apis) | Conclu�do para o plano. |
| 4.04 | obrigat�rio | ? Descrever passos de configura��o e estabelecimento do t�nel. | comprovado | O fluxo descreve objetos, propostas, rotas, NAT, pol�ticas e SAs. | [Ordem da automa��o](PLANO_VPN_IPSEC.md#ferramentas-e-ordem-de-execu��o) | Conclu�do para o plano. |
| 4.05 | obrigat�rio | ? Identificar particularidades da automa��o heterog�nea. | comprovado | Distingue aplica��o FortiOS, candidate/commit e job PAN-OS, seletores e recupera��o parcial. | [Falha parcial](PLANO_VPN_IPSEC.md#falha-parcial-e-rollback) | Conclu�do para o plano. |
| 4.06 | obrigat�rio | ? Definir valida��o e alertas, comandos ou chamadas nos dois lados. | comprovado | As matrizes vinculam WAN, IKE, Child SA, retorno e contadores a uma a��o. | [Valida��o operacional](PLANO_VPN_IPSEC.md#valida��o-operacional-planejada) | Conclu�do para o plano. |
| 4.07 | b�nus | Se poss�vel, incluir scripts ou configura��es de exemplo dos dois fabricantes, mesmo parciais. | comprovado | No Git h� exemplos conceituais dos dois lados, JSON de endere�o FortiGate e XML de t�nel PAN-OS. | [Exemplos no plano](PLANO_VPN_IPSEC.md#como-materializar-o-plano-pelas-apis) | Conclu�do no alcance conceitual aceito pelo PDF. |
| 4.08 | b�nus | Se houver ambiente, incluir script de conectividade atrav�s do t�nel. Continua na p. 5. | comprovado | O script executado inicia testes dos dois hosts atrav�s de uma VPN IPsec isolada com implementa��es livres. | [Script](../lab/vpn/ensaio.py) � [Sa�da](../lab/vpn/evidencia.txt) | Conclu�do no ambiente livre. O par comercial continua sem execu��o. |

## P�gina 5 � Entreg�veis, crit�rios e instru��es

As linhas 5.01-5.04 s�o entreg�veis da Parte 2, 5.05-5.12 avaliam a Parte 1 e 5.13-5.20 avaliam a Parte 2. As duas �ltimas linhas s�o orienta��es.

| Item | Categoria | Requisito | Status | Justificativa | Evid�ncia | A��o que fecha |
| --- | --- | --- | --- | --- | --- | --- |
| 5.01 | obrigat�rio | Entregar a Parte 2 no mesmo Git da Parte 1. | comprovado | Plano e c�digo est�o na mesma �rvore e no mesmo hist�rico. | `git ls-files app.py docs/PLANO_VPN_IPSEC.md` | Conclu�do. |
| 5.02 | obrigat�rio | Entregar o plano detalhado em formato leg�vel. | comprovado | O documento Markdown descreve constru��o, aplica��o e verifica��o. | [Plano da VPN](PLANO_VPN_IPSEC.md) | Conclu�do. |
| 5.03 | b�nus | Entregar scripts ou configura��es de exemplo para FortiGate e Palo Alto, opcional. | comprovado | Os fragmentos de configura��o dos dois fabricantes est�o no Markdown versionado. Os arquivos da VPN livre pertencem a outros produtos. | [JSON e XML](PLANO_VPN_IPSEC.md#como-materializar-o-plano-pelas-apis) | Conclu�do para exemplos parciais. |
| 5.04 | b�nus | Entregar script de teste de conectividade, opcional. | comprovado | Script rastreado exercita hosts, SAs, tr�fego, perda e recupera��o. | [Executor](../lab/vpn/ensaio.py) � [Medi��es](EVIDENCIA-VPN.md) | Conclu�do no ambiente livre. |
| 5.05 | crit�rio | Funcionalidade e efici�ncia do script e do frontend. | comprovado | Aplica��o e repeti��o com delta vazio no Cisco foram demonstradas por formul�rio e CLI de sess�o. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | O literal da VLAN 50 � verificado no crit�rio 5.08. |
| 5.06 | crit�rio | Clareza e organiza��o do backend/frontend. | comprovado | H� separa��o entre formul�rio, template e opera��es no equipamento. | [Flask](../app.py) � [Opera��es](../switch_ops.py) | Evid�ncia dispon�vel � banca. |
| 5.07 | crit�rio | Design e usabilidade b�sica do frontend. | comprovado | A tela permite editar os pares, escolher a a��o e ler resultados por item. | [Entrada](formulario.jpg) � [Sa�da](alerta-fixture.jpg) | Evid�ncia dispon�vel � banca. |
| 5.08 | crit�rio | VLANs e hostname configurados corretamente pelo frontend. | pendente | Hostname e VLANs 10/20 ficaram conformes. A VLAN 50 s� convergiu com a grafia ASCII explicitamente escolhida. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | Confrontar a grafia literal com show vlan id 50 em um IOS autorizado. |
| 5.09 | crit�rio | Salvamento e backup implementados com sucesso. | comprovado | Write memory, releitura de startup e backup privado foram confirmados pelo portal no CML. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | Completar confronto independente e Stop/Start. |
| 5.10 | crit�rio | Efic�cia da valida��o e apresenta��o de alertas. | comprovado | A diverg�ncia da VLAN 50 apareceu no formul�rio e bloqueou o save. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | Completar o teste deliberado sem escrita da VLAN 20. |
| 5.11 | crit�rio | Uso adequado de Git, commits e organiza��o do reposit�rio. | comprovado | Commits e estrutura est�o dispon�veis para inspe��o. | `git log --oneline --stat` | Evid�ncia dispon�vel � banca. |
| 5.12 | crit�rio | Qualidade e clareza do README. | comprovado | H� comandos por ambiente, primeiro diagn�stico e caminho de recupera��o. | [README](../README.md) | Evid�ncia dispon�vel � banca. |
| 5.13 | crit�rio | Compreens�o dos conceitos de VPN IPsec. | comprovado | O plano relaciona IKEv2, Child SA, ESP, tr�fego e pol�ticas � ida/volta. | [Plano](PLANO_VPN_IPSEC.md) | Evid�ncia dispon�vel � banca. |
| 5.14 | crit�rio | Defini��o correta dos par�metros da VPN. | comprovado | O plano apresenta IP em cada ponta, redes distintas e seletores correspondentes. | [Par�metros](PLANO_VPN_IPSEC.md#topologia-e-endere�amento) | Evid�ncia dispon�vel � banca. |
| 5.15 | crit�rio | Qualidade, detalhe e viabilidade do plano. | comprovado | H� ordem de depend�ncias, estrat�gia de execu��o e compensa��o por equipamento. | [Plano](PLANO_VPN_IPSEC.md) | Evid�ncia documental dispon�vel � banca. |
| 5.16 | crit�rio | Identifica��o adequada das ferramentas e APIs. | comprovado | O plano especifica endpoints e opera��es de consulta e configura��o por fabricante. | [APIs](PLANO_VPN_IPSEC.md#como-materializar-o-plano-pelas-apis) | Evid�ncia dispon�vel � banca. |
| 5.17 | crit�rio | Compreens�o dos desafios em ambientes heterog�neos. | comprovado | O plano distingue pol�ticas, NAT, seletores e aplica��o nos fabricantes. | [Recupera��o parcial](PLANO_VPN_IPSEC.md#falha-parcial-e-rollback) | Evid�ncia dispon�vel � banca. |
| 5.18 | crit�rio | Clareza e efic�cia da valida��o e dos alertas propostos. | comprovado | Tr�s cen�rios identificam o ponto de perda e a primeira checagem. | [Percurso e alertas](PLANO_VPN_IPSEC.md#packet-walk-e-alertas) | Evid�ncia dispon�vel � banca. |
| 5.19 | crit�rio | Opcional: qualidade e utilidade dos exemplos dos fabricantes. | comprovado | Os dois exemplos indicam opera��o e pr�-condi��es. A execu��o comercial continua sem comprova��o. | [Exemplos por fabricante](PLANO_VPN_IPSEC.md) | Evid�ncia dispon�vel � banca para avaliar exemplos conceituais. |
| 5.20 | crit�rio | Opcional: qualidade/funcionalidade do script de conectividade. | alternativo | AB 3/3 de cada origem, falha de retorno +2/+2/0/0, recupera��o 2/2 e rekey 1/1. | [Medi��es do script](../lab/vpn/evidencia.txt) | A funcionalidade foi medida com dois peers livres. Se for avaliar o par comercial, testar o tr�fego nesse par. |
| 5.21 | contexto | Uso de documenta��o, internet e outros recursos permitido. | N/A | Permiss�o ao candidato, sem entrega pr�pria. | PDF p. 5, instru��es. | Sem a��o de aceite. |
| 5.22 | contexto | Prazo estimado de sete dias. | N/A | Estimativa de esfor�o, sem teste operacional. | PDF p. 5, instru��es. | Sem a��o de aceite. |

## P�gina 6 � Entrega e ambiente

| Item | Categoria | Requisito | Status | Justificativa | Evid�ncia | A��o que fecha |
| --- | --- | --- | --- | --- | --- | --- |
| 6.01 | obrigat�rio | Entregar URL Git acess�vel com todo o c�digo e a documenta��o. | comprovado | O README respondeu HTTP 200. O clone integral confirmou 52 commits e a integridade do hist�rico p�blico com `git fsck --full`. | [Reposit�rio p�blico](https://github.com/oveeeriwnl/networking-mercado-livre) � [Documenta��o](../README.md#come�ar-por-um-clone-limpo) | Confer�ncia conclu�da no passo 4. |
| 6.02a | b�nus | Simula��o funcional da VPN, opcional. | alternativo | strongSwan/Libreswan negociaram IKEv2 e ESP. Os hosts tiveram 3/3 em cada sentido. A rota de retorno removida levou a 0/2 e sua restaura��o a 2/2. O par FortiGate/Palo Alto segue sem ensaio. | [SAs e contadores](../lab/vpn/evidencia.txt) � [Comando de repeti��o](EVIDENCIA-VPN.md) | Para atestar tamb�m o par comercial, repetir nos dois appliances autorizados e colher SAs e contadores em ambos. |
| 6.02b | crit�rio | Ambiente esperado para a Parte 1, Packet Tracer ou GNS3. | pendente | O ensaio cl�ssico chegou a IOS no CML. No GNS3 a prova feita permanece Linux. | [Ensaio Cisco CML](EVIDENCIA-CML.md) | Executar a trilha cl�ssica em um switch Cisco no ambiente esperado na p. 6. |

## O que falta para a banca

1. **Caixa Cisco e CLI.** No GNS3 da banca, o roteiro parte de um switch com apenas a ger�ncia preparada. Pelo console, registrar `show version`, a linha de hostname e `show vlan brief` antes de usar o formul�rio cl�ssico. Fixar a chave SSH da caixa pela ger�ncia. No portal, aplicar os tr�s pares e o hostname. Na CLI da mesma caixa, repetir a leitura do hostname e dos nomes completos de 10, 20 e 50. Registrar a grafia efetiva de `VLAN_SEGURAN�A` e eventual diverg�ncia. Uma imagem aceita em outro emulador pode demonstrar a p. 2. A linha 6.02b continua exigindo evid�ncia pr�pria. [Procedimento da banca](GNS3-DESAFIO.md)
2. **Persist�ncia e backup.** Com os valores conformes, conferir a resposta a `write memory`, o hostname na startup e onde a imagem armazena os nomes das VLANs. Se ficarem em base separada, registrar essa limita��o e verificar os dados ap�s rein�cio autorizado do n� com a mesma m�dia. No diret�rio privado indicado no README, reler a c�pia identificada pelo hostname e hor�rio, conferir permiss�es e validar os tr�s pares. Guardar apenas trechos sanitizados da CLI e metadados da c�pia como evid�ncia compartilh�vel. [Backup e recupera��o](../README.md#backup-e-recupera��o)
3. **Alerta e repeti��o.** Na mesma caixa, reaplicar os mesmos valores e conferir delta vazio. No formul�rio, trocar s� a expectativa da VLAN 20 por `VLAN_VOZ_TESTE` e acionar **Somente validar**. Capturar o esperado ao lado do observado. Restaurar apenas o campo do formul�rio e validar de novo. [Sequ�ncia demonstrada na fixture](EVIDENCIAS.md)
4. **Entrega p�blica verificada.** Em 03/12/2026 �s 22h55min46s UTC, a p�gina e o README abriram sem login. O clone an�nimo confirmou a revis�o inicial `ab33808d5a45529eb9cd4c5681a204449e443099`. A banca pode repetir a consulta de `main` e o teste de integridade. [Passos de verifica��o](../README.md#verificar-a-entrega-p�blica)

## Site Demo Cisco da revis�o atual

O [registro do Site Demo](SITE-DEMO-CISCO.md) documenta o diagn�stico inicial em 5241, as seis portas cadastradas e a regress�o visual hist�rica. O Site Demo � a revis�o ampliada dos quatro n�s. As linhas 2.P2, 2.08, 2.09, 3.01-3.04 e 3.15-3.17 exigem evid�ncia correspondente no Cisco conforme o requisito. A prova GNS3 com Linux permanece v�lida como extens�o. Para 6.02b, o teste conjunto usa um switch Cisco em GNS3 ou Packet Tracer conforme o enunciado. No ensaio controlado, o Chrome verificou aplica��o, alerta da VLAN 20, delta vazio e o download com hash igual ao de uma segunda consulta de running sint�tico. O cat�logo, o chassi e os testes controlados n�o mudam a contagem do PDF. Consulte o [aceite por runtime e papel](ACEITE-SITE-CISCO.md) para fechar as quatro identidades da extens�o.

## Como reproduzir as evid�ncias j� existentes

No Bash do WSL, na raiz do clone e com a venv preparada conforme o README, `python -B -m unittest discover -s tests -v` repete a su�te cl�ssica com CLI sint�tica, incluindo a troca do prompt, a valida��o do nome com cedilha, o save e as falhas de backup. O registro hist�rico dessa su�te contabiliza 31 testes. Para o navegador, `python -m tests.demo_fixture` inicia o formul�rio cl�ssico em `127.0.0.1:5190` quando a porta est� livre. O teste `tests.test_web.FormOverHTTP.test_aceitacao_http_com_cli_simulada` tamb�m verifica quatro POSTs e a releitura sem alterar a caixa na valida��o. [Resultado e capturas](EVIDENCIAS.md)

No Git local, `git show 0260663:README.md` recupera o README inicial. `git log --reverse --oneline` mostra os commits de implementa��o, ensaios e documenta��o. `git ls-files app.py switch_ops.py templates/index.html docs/PLANO_VPN_IPSEC.md` confirma os quatro artefatos na mesma �rvore.

## Provas do site Linux fora da contagem do PDF

O caderno **Caderno-Atlas-Banca.pdf** e o �ndice **evidencias/INDICE.md** do ZIP privado **Atlas-Banca-evidencias.zip** correlacionam capturas do Chrome com as transcri��es pela execu��o `galpao-20261203T202700Z`, em UTC. [Roteiro para a banca](BANCA.md) � [Registro do ensaio](ENSAIO-GALPAO.md)

| Onde conferir no caderno e no ZIP | O que a execu��o mostrou |
| --- | --- |
| 00 e 01, invent�rio e console inicial | GNS3 2.2.61 iniciou cinco convidados QEMU, o switch de ger�ncia e o n� de conex�o ao Atlas. No console de S1, �s 20:45:54 UTC, havia somente a VLAN 1. A leitura no Atlas identificou as interfaces l�gicas `swp1` e `swp2`. |
| 03, 04 e 05, portal e consoles | A pr�via apontou tr�s VLANs ausentes. A sess�o NETCONF 9 enviou um `edit-config running`, releu a configura��o e o estado operacional e executou `copy-config startup`. �s 20:47:40 UTC o console do S1 confirmou 10 `VLAN_DADOS`, 20 `VLAN_VOZ` e 50 `VLAN_SEGURAN�A`. S2 continuou com a VLAN 1. As VLANs novas apareceram na bridge. As portas de dados continuaram com a associa��o anterior. |
| 05a-05d e 07, esperado, observado e RPC | A expectativa `VLAN_VOZ_DIVERGENTE` revelou `VLAN_VOZ` como nome observado. Ao restaurar a proposta, a pr�via voltou a zero linhas. A sess�o 14 concluiu a reaplica��o sem `edit-config` ou `copy-config`. |
| 02, 06 e 07a-07c, backups | O clique em **Criar backup** obteve uma c�pia privada de `running`. Ap�s reiniciar o Atlas, a sess�o nova abriu o mesmo ID e SHA-256 e comparou 15 campos conformes. O XML permanece no backend. O caderno apresenta o recibo, o hash e o resultado da compara��o. |

A execu��o de tr�fego com tag 20 do [relat�rio de portabilidade](ACEITE-GNS3.md) pertence a outro ensaio. O [hist�rico da fixture Cisco](ENSAIO-CAMPUS.md) e a [execu��o nativa Junos](NETCONF-JUNOS.md) t�m seus pr�prios registros.

