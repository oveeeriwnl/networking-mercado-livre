# Atlas Campus · sessão local, catálogo e seleção de portas

**Registro histórico da demonstração sintética.** A banca atual tem [outro fluxo de entrada e dois nós Linux](BANCA.md).

A revisão parte de `022b297801518acf2abab1b089c0c2a57d7b436f`. A bancada Atlas foi testada com CLI sintética. A demonstração principal Linux tem uma prova própria em GNS3. A integração do formulário clássico com Cisco IOS continua aguardando imagem autorizada para o runtime da banca.

## Abrir e autorizar

No computador do ensaio, o Chrome do Windows recebeu HTTP 200 em **http://127.0.0.1:5241/**. A instância foi iniciada em loopback no Ubuntu, com `campus.demo --pareamento-local`, quatro caixas simuladas e 32 fichas de exemplo. Os listeners anteriores foram preservados. Em outro computador, escolha uma porta livre e um diretório de estado privado. [Comandos e confirmação pelo terminal](CAMPUS.md#autorizar-uma-sessão-local-sem-digitar-o-código)

Em uma sessão nova, abrir a running-config de ACCESS-02 pediu aprovação. O navegador mostrou a referência pública, com o campo de código oculto. O operador aprovou essa referência na conta local. A rota de leitura devolveu HTTP 200. O teste ocultou e limpou a área de texto antes de capturar a tela. A mesma sessão criou uma cópia privada. A senha SSH ficou no backend durante todo o fluxo.

| Verificação de acesso | Resultado |
|---|---|
| Requisição sem aprovação, com cookie e token válidos, na origem correta | A leitura integral retornou 403. |
| POST para a própria bancada com Origin de outro site | 403. A requisição não gerou leitura da caixa. |
| Conexão com endereço de origem alternativo de loopback | 403 na rota de sessão. |
| Tentativa TCP na porta da própria interface IPv4 do Ubuntu, fora do loopback | Conexão recusada. A prova usou a interface do próprio host. |
| Perfil operacional, antes da autorização e após expirar o código de 15 minutos | Running integral, apply e criação de backup retornaram 403. O ensaio confirmou zero chamadas ao driver nas negativas. Um segundo cliente e uma nova instância ficaram sem autorização. |
| Duas fixtures locais em portas diferentes | Cookies independentes com HttpOnly e SameSite=Strict. A primeira sessão preservou seu nonce ao visitar a segunda. |

A renovação da autorização operacional foi testada com estado descartável e driver em memória. O pareamento simplificado é exclusivo da fixture. O acesso autorizado ao IOS continua dependendo do cadastro, da chave SSH fixada e da confirmação privada do operador.

## Credenciais e persistência

Em uma fixture criada para a prova, o manifesto tinha quatro referências distintas de senha em arquivos 0600 do backend. Duas sessões HTTP e dois processos sucessivos trabalharam sobre o mesmo estado privado. O primeiro processo criou um backup de running de ACCESS-01 (HTTP 201) e alterou o hostname sintético. No segundo, a lista devolveu o mesmo ID e hash. O diff encontrou exatamente uma divergência. Usar o ID em ACCESS-02 retornou 404. Após restaurar o hostname de ACCESS-01, o diff voltou a zero. [Perfis e prova reproduzível](CREDENCIAIS-LAB.md)

| Campo da cópia sintética | Valor conferido antes e depois |
|---|---|
| ID | `ccf83915137e3d8b704641a1e003bfc4` |
| SHA-256 | `7bc8d326893794d321f24b8ad98284a3c4758f2e59ebe25963a6ac3f0c30c99d` |

## Catálogo e chassi no Chrome

Com 4 alvos e 32 fichas consultivas, o filtro combinado de função, plataforma, estado e uso devolveu 24 registros distribuídos em cinco páginas. A identificação por nome, IP e série foi exercitada em desktop e viewport móvel. Abrir a ficha consultiva fez zero requisições. Um ensaio separado no Flask com 56 fichas adicionais confirmou que a rota de operação em um ID de catálogo devolve 404. [Como acrescentar e filtrar fichas](CATALOGO.md)

O renderizador do chassi usava as coordenadas da última pintura, mesmo quando o navegador já mostrava o canvas em outras dimensões. Na versão de referência, a seleção passou com os tamanhos normais. Sob uma transformação controlada de escala 0,76, clicar no centro desenhado de Ethernet0/0 manteve Ethernet0/1. A correção usa a dimensão real do canvas, sincroniza a pintura e exige que o gesto comece e termine na mesma porta. O teste automatizado também reproduziu a liberação de um arraste quando o navegador omite o último evento de movimento.

| Ação | Observação |
|---|---|
| ACCESS-01, Chrome Windows em 1440 × 900, mouse | A órbita mudou a perspectiva sem mudar a seleção. O clique no centro rotacionado abriu Ethernet0/1; após redimensionar, o clique atingiu Ethernet0/0. |
| ACCESS-02, mesmo Chrome em 390 × 844 com emulação de toque | A liberação do arraste preservou a interface anterior. O toque no novo centro selecionou Ethernet0/1, admin UP, operacional UP, trunk, VLANs permitidas 10/20/50/901 e nativa 1. Os valores coincidiram com a leitura da CLI simulada. Após resize, o toque atingiu Ethernet0/0, roteada. |
| Escala 0,76, vista frontal e teclado | O novo código selecionou Ethernet0/0 no controle de escala nos dois tamanhos. A face 2D e a seleção por teclado funcionaram com movimento reduzido. |

A espessura do corpo mudou por perfil. As proporções das bocas RJ45 e SFP permaneceram fixas. O ensaio móvel usou emulação de viewport e toque no Chrome do Windows.

## Repetição no GNS3

O GNS3 Server 2.2.61 importou e abriu outra cópia da topologia neutra em ambiente isolado. Para a prova de persistência, cinco convidados foram ligados com os discos exclusivos da execução anterior. A APP releu S1 e S2 por NETCONF/SSH, confirmou os quatro hashes de backup anteriores e a VLAN 20. O ping voltou a responder 2/2 em cada sentido. A repetição usou as configurações persistidas, sem reaplicar a proposta. Os processos do controlador temporário foram encerrados.

A exportação de topologia usa somente o blob do arquivo rastreado. A inspeção encontrou um único membro, `project.gns3`; seu SHA-256 reproduziu o pacote da revisão anterior (`273b4b2e159c29ac4a8d4d835bf6584e1851956f927ed394aa2e6c4ebdde4715` para o ZIP portátil). O teste manteve marcadores de credencial e backup ao lado da saída e verificou a ausência dos dois. Uma exportação gráfica com discos exige inspeção independente. [Receita de exportação neutra](GNS3-LINUX.md#exportar-a-topologia-para-outra-banca) · [Aceite Linux de referência](ACEITE-GNS3.md)
