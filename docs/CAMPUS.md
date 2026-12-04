# Operar o campus Cisco

O portal Atlas abre em **http://127.0.0.1:5192/** no Windows. A bancada inicia com o equipamento selecionado. A vista **Topologia** mostra quatro equipamentos e três enlaces declarados no cenário. **Ler equipamento** solicita uma leitura por Netmiko/SSH ao IP de gestão cadastrado. Confira horário, hostname, série, interfaces e vizinhança antes de interpretar uma ligação como observada. A indicação “desconhecido” representa a falta daquele dado na CLI. [Cenário versionado](../lab/campus/scenario.json) · [Inventário do ambiente](../lab/campus/INVENTARIO.md)

| Porta local | Entrada | Origem dos resultados |
|---|---|---|
| 5192 | `python -B -m campus.app` | Portal para os quatro alvos Cisco. A leitura requer IOS ativo e identidade SSH cadastrada. |
| 5195 | `python -B -m campus.demo` | Mesmo portal, com uma CLI sintética persistente. A faixa **FIXTURE** identifica a sessão. |
| 5190 | `python -B -m tests.demo_fixture` | Formulário original do desafio com uma caixa simulada em memória. O formulário clássico para IOS usa 5188. |

### Autorizar uma sessão local sem digitar o código

Em uma bancada dedicada, inicie a demonstração com o perfil de pareamento explícito. No Bash Linux da APP, na raiz do clone, ative a venv e escolha uma porta de loopback livre e uma pasta exclusiva no filesystem Linux.

~~~bash
export CAMPUS_PORT=5241
export CAMPUS_FIXTURE_DIR="$HOME/.local/state/atlas-sessao-catalogo-5241"
python -B -m campus.demo --pareamento-local
~~~

Abra **http://127.0.0.1:5241/** no navegador local. Em **Configuração**, escolha **Running-config integral** e solicite a autorização. A janela mostra uma referência pública. Abra outro terminal local com a mesma venv e o mesmo diretório de estado. Execute:

~~~bash
CAMPUS_FIXTURE_DIR="$HOME/.local/state/atlas-sessao-catalogo-5241" python -B -m campus.demo --aprovar-sessao
~~~

Compare a referência exibida pelo terminal com a que você vê no seu navegador. Se coincidirem, responda **s**. A confirmação interativa exige uma única solicitação vigente. Em caso de múltiplas solicitações, feche as janelas que abriu, aguarde a expiração ou forneça ao comando somente a referência pública da sua aba. Cada pedido vale três minutos. A sessão aprovada vale por até oito horas e termina ao reiniciar o processo. Uma nova sessão de navegador requer sua própria confirmação. Mantenha os arquivos privados de autenticação sob o usuário Linux que executa o portal. [Perfis e credenciais de automação](CREDENCIAIS-LAB.md)

O pareamento exige o transporte sintético e um servidor próprio em loopback. O serviço valida o socket aceito, a origem do POST e o token CSRF. A confirmação final ocorre na conta local. Uma conexão que chega por um retransmissor também precisa dessa confirmação. O perfil IOS usa o mecanismo de código privado e os pins SSH cadastrados, inclusive quando o operador o alcança por um túnel autorizado. Os estados e backups da demonstração trazem identificação de simulação.

### Navegar pela bancada

Consulte o [cadastro de fichas no catálogo](CATALOGO.md) para incluir outros equipamentos na busca do inventário.

Na bancada, a busca do inventário aceita nome, IP de gerência ou número de série. Filtre por função e estado antes de percorrer as páginas. No celular, abra a gaveta do inventário para selecionar outra caixa. A seleção acompanha a bancada, o mapa, a configuração e os backups.

Selecione **ACCESS-01** e solicite a leitura. Confira a origem e o horário no cabeçalho. Selecione **Ethernet0/1** no chassi ou pelo controle de interfaces. Compare o estado administrativo, o operacional e a VLAN. A frente é uma ilustração do perfil virtual. A leitura da CLI identifica interfaces pelo nome. Uma porta sem telemetria permanece desconhecida. Use a vista 2D e os controles de teclado quando preferir trabalhar sem perspectiva.

No mapa, R1 fica acima do núcleo, e os dois switches de acesso ficam abaixo. Selecione um enlace e confira o nome da interface em cada ponta, o estado disponível e a origem da associação. Na demonstração, as respostas de vizinhança são sintéticas.

Em **Configuração**, compare o retrato tipado da leitura com o patch da proposta. A lista de VLANs inclui a tabela retornada pela CLI. Em uma tela estreita, alterne entre leitura e proposta. O acesso à running-config integral requer autorização local. **Backups** mostra as cópias persistidas da caixa selecionada e permite compará-las com uma nova leitura da mesma fonte.

Para reproduzir as regressões da interface, execute no **PowerShell**, na raiz do clone, com Node.js e Chrome ou Chromium instalados. O teste abre uma página local com a API em memória e usa os módulos da bancada. Espere um teste aprovado. Se o navegador não for localizado, defina `CHROME_BIN` com o caminho do executável.

```powershell
node --test tests/operations.browser.test.js
```

O teste relê a caixa pelo editor e depois pelo botão principal. Também navega para fora da configuração enquanto uma resposta de running integral está pendente e verifica que o conteúdo antigo segue oculto ao retornar.

### Começar pelo Windows

**PowerShell**, na raiz do clone. Identifique a distro que contém o laboratório e abra o mesmo diretório no WSL.

```powershell
wsl.exe --list --verbose
wsl.exe -d JuniperLab --cd "$($PWD.Path)"
```

**Bash WSL**, na raiz do clone. Prepare a venv com as dependências do [README](../README.md#começar-por-um-clone-limpo). A venv criada por aquele procedimento permite executar estes comandos.

```bash
source "$HOME/.local/share/networking-mercado-livre/venv/bin/activate"
python -m pip check
python -B -m unittest discover -s campus -p 'test_*.py' -v
python3 -B lab/campus/campus.py check
```

Espere `OK` nos testes e a confirmação de quatro nós e três enlaces no desenho. Se faltar Flask, Netmiko ou Paramiko, confirme `which python` e a instalação de `requirements.txt` nessa venv.

Para abrir a demonstração em uma estação nova, execute **em um terminal Bash WSL dedicado**:

```bash
python -B -m campus.demo
```

Na primeira inicialização, a demonstração prepara seu próprio arquivo de alvos, chaves públicas sintéticas, código do operador e catálogo em `~/.local/state/ml-campus-fixture/`. No retorno à mesma pasta, conserva o estado das caixas e as cópias. Para um ensaio separado, use uma pasta Linux nova por meio de `CAMPUS_FIXTURE_DIR`. O lançamento pelo módulo de demonstração seleciona o transporte sintético.

**PowerShell**, com o servidor ativo. Confira a assinatura do cenário e a quantidade de nós.

```powershell
foreach ($porta in 5192,5195) {
  $uri = "http://127.0.0.1:$porta"
  $pagina = Invoke-WebRequest -UseBasicParsing "$uri/"
  $cenario = Invoke-RestMethod "$uri/api/scenario"
  [pscustomobject]@{Porta=$porta; HTTP=$pagina.StatusCode; Modo=$cenario.mode; Nos=$cenario.nodes.Count}
}
(Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:5190/').StatusCode
```

Com as três entradas iniciadas, o esperado é HTTP 200, `lab`/4 em 5192 e `fixture`/4 em 5195. Uma resposta HTTP do frontend confirma o processo web. A verificação do switch ocorre pelo botão de leitura. Em caso de porta ocupada, identifique o listener com `ss -ltnp` no WSL e reutilize o processo correto. Se o navegador receber a página de outra aplicação, confira o modo em `/api/scenario`.

Para reproduzir a revisão da bancada em paralelo aos processos acima, abra **duas janelas Bash na distro Ubuntu**, na raiz do novo clone, com a venv do projeto ativa. Cada comando usa uma pasta privada própria. Depois abra o endereço indicado em um navegador do Windows.

```bash
# Janela 1 · bancada do cadastro Cisco · http://127.0.0.1:5196/
CAMPUS_PORT=5196 CAMPUS_STATE_DIR="$HOME/.local/state/atlas-bancada-cadastro" python -B -m campus.app
```

```bash
# Janela 2 · bancada com CLI sintética · http://127.0.0.1:5197/
CAMPUS_PORT=5197 CAMPUS_FIXTURE_DIR="$HOME/.local/state/atlas-bancada-ensaio" python -B -m campus.demo
```

Uma pasta de demonstração nova começa com o estado inicial da fixture. Os pares de capturas desta revisão usam uma caixa sintética já em conformidade com as três VLANs, duas cópias privadas e um rascunho que altera apenas o nome da VLAN 20. Para reproduzi-los do zero, aplique e valide as três VLANs em ACCESS-01 na demonstração e crie uma cópia de cada fonte.

### Montar e identificar as caixas Cisco

| ID | Gestão via Ethernet0/0 | Dados na VLAN 901 | Porta de dados |
|---|---|---|---|
| core-01 | 172.31.247.2/28 | SVI 10.247.1.1/29 | Et0/1 para ACCESS-01, Et0/2 para ACCESS-02, Et0/3 para R1 |
| access-01 | 172.31.247.3/28 | SVI 10.247.1.2/29 | Et0/1 para CORE-01 Et0/1 |
| access-02 | 172.31.247.4/28 | SVI 10.247.1.3/29 | Et0/1 para CORE-01 Et0/2 |
| r1 | 172.31.247.5/28 | Et0/1.901 10.247.1.4/29 | Et0/1 para CORE-01 Et0/3, Loopback0 10.247.255.1/32 |

O preflight no WSL encontrou zero nós do campus. Faltavam as imagens locais autorizadas de IOL L2 e IOL L3. As tags abaixo são as esperadas pelo launcher. A versão efetivamente iniciada deve ser confirmada por `show version` em cada aparelho. [Preflight registrado](../lab/campus/INVENTARIO.md) · [Reprodução pela banca no GNS3](GNS3.md)

**Bash WSL**, com Docker local, executor Containerlab e as imagens autorizadas para esse runtime. Se houver tags locais diferentes, ajuste `CAMPUS_IOL_L2` e `CAMPUS_IOL_L3` para os nomes existentes no próprio daemon.

```bash
export CAMPUS_IOL_L2=vrnetlab/cisco_iol:L2-17.12.01
export CAMPUS_IOL_L3=vrnetlab/cisco_iol:17.12.01
python3 -B lab/campus/campus.py check
python3 -B lab/campus/campus.py show core-01
python3 -B lab/campus/campus.py preflight && python3 -B lab/campus/campus.py up
python3 -B lab/campus/campus.py status
```

`show` apresenta o bootstrap com marcador de senha. `up` prepara os arquivos privados e implanta o cenário após conferir imagens, endereços e isolamento. Em caso de recusa, inspecione a tag ou colisão indicada pelo preflight. Com o lab operacional, espere três switches e R1 no status. Abra o console de cada caixa. Exemplo para CORE-01:

```bash
docker attach --sig-proxy=false --detach-keys=ctrl-p,ctrl-q clab-ml-campus-core-01
```

**CLI do IOS**. Execute `show version`, `show ip ssh` e `show crypto key mypubkey rsa`. Identifique a série do sistema e o bloco público **CAMPUS-SSH**. Saia da sessão de console com Ctrl+P e Ctrl+Q. No **Bash WSL**, matricule cada equipamento com os dados obtidos pelo respectivo console confiável:

```bash
python3 -B lab/campus/campus.py enroll core-01
python3 -B lab/campus/campus.py enroll access-01
python3 -B lab/campus/campus.py enroll access-02
python3 -B lab/campus/campus.py enroll r1
```

O cadastro pede a série e a **Key Data** pública em hexadecimal, terminada por Ctrl+D. Grava o pin em `<id>.known_hosts` e a associação em `targets.json` no diretório privado do operador. A senha fica em arquivo exclusivo do bootstrap, referenciado pelo manifesto. O SSH verifica a chave da sessão e a leitura compara a série cadastrada com a observada. Se uma delas divergir, reconfira a identidade pelo console do nó antes de alterar o cadastro.

**Bash WSL**, na raiz do clone e com a venv ativa. Inicie a aplicação em outra janela:

```bash
python -B -m campus.app
```

O diretório padrão do modo operacional é `~/.local/state/ml-campus/`. O arquivo `operator-code` é gerado na primeira inicialização. Para autorizar uma operação no navegador, consulte o arquivo diretamente numa sessão privada do mesmo usuário Linux e digite o valor no campo **Autorizar**. Na demonstração iniciada sem o pareamento opcional, use o `operator-code` da pasta `ml-campus-fixture`. O código libera a sessão local por 15 minutos para aplicação ou leitura integral; o painel oculta e limpa a saída integral quando solicitado. Prints de evidência devem exibir somente a tela de operação e metadados. [Configuração dos arquivos privados](../campus/settings.py)

### Validar, aplicar e guardar a cópia

1. No **Inventário** ou no mapa, escolha ACCESS-01. Clique em **Ler equipamento**. No modo de demonstração confirme a faixa de fixture e a série virtual `DEMO-ACCESS-01`. Em IOS, registre a versão e a série obtidas da CLI.
2. Em **Configuração**, ajuste o hostname e os IDs e nomes das VLANs. Os valores do desafio são `10 VLAN_DADOS`, `20 VLAN_VOZ` e `50 VLAN_SEGURANÇA`. **Somente validar** e **Gerar prévia** leem a caixa e mostram a diferença. Verifique a grafia completa relida e deixe explícito qualquer limite de codificação observado no IOS escolhido.
3. Confira o patch. Para alterar o alvo, autorize a sessão, escolha se deseja salvar e clique em **Aplicar prévia**. O servidor valida o alvo e a revisão da prévia, envia o delta e relê a configuração. Ao marcar a opção de salvar, o IOS pode persistir outras mudanças que já estavam na running-config antes da prévia. Confira o conteúdo integral em sessão privada antes de escolher essa opção. No roteador o editor permite hostname. A gerência, a VLAN padrão, a VLAN 901 de trânsito e as VLANs reservadas ficam fora das operações editáveis. Preserve os demais IDs e nomes da caixa.
4. Reaplique os mesmos valores após uma nova prévia. O delta de configuração deve estar vazio. Para demonstrar o alerta em leitura, altere apenas o nome esperado da VLAN 20 para `VLAN_VOZ_TESTE`, use **Somente validar**, restaure `VLAN_VOZ` no formulário e valide outra vez. Para desfazer uma mudança já aplicada, use o valor anterior em nova prévia e confirme a aplicação.
5. Em **Backups**, escolha `running` ou `startup` e clique em **Criar backup**. Confira o hostname do datastore, a hora UTC, o ID, os bytes e o SHA-256. O histórico pode ser relido após reiniciar o portal. Selecione a cópia da mesma caixa para comparar com uma releitura da mesma fonte. A tabela de VLANs ativas é registrada separadamente por `show vlan brief` quando disponível. O roteador pode não fornecer essa tabela.
6. Verifique no IOS com `show running-config | include ^hostname`, `show startup-config | include ^hostname`, `show vlan brief` e `show vlan id 50`. A existência de `vlan.dat` só comprova a presença do arquivo. Quando o IOS armazenar parte da base fora de startup-config, documente o limite e agende um reboot controlado apenas do equipamento de teste para comprovar os nomes persistidos.

Cada cópia fica sob `$CAMPUS_STATE_DIR/backups/cisco_ios/<identidade>/<id>/`, ou em `~/.local/state/ml-campus/backups/cisco_ios/` com as opções padrão. Na demonstração, procure em `~/.local/state/ml-campus-fixture/backups/fixture/`. O arquivo `.cfg` no diretório do ID traz o hostname, UTC e fonte no nome. Os arquivos têm modo 0600 e diretórios 0700. A chave de vinculação contém endpoint, plataforma, pin e série observada quando disponível. Se houver somente identificação por endpoint autenticado, os metadados informam o alcance. Consulte a cópia integral em terminal privado para recuperação. O portal compara os campos de configuração cobertos pelo parser e preserva os extras. Uma recuperação segue prévia, confirmação e nova leitura.

**Ensaio de persistência do catálogo.** Dois processos Flask sucessivos abriram o mesmo diretório de fixture. O primeiro fez backup de running e startup e renomeou ACCESS-01 sem salvar. O segundo recuperou os mesmos IDs e hashes, identificou apenas a divergência de hostname em running, encontrou startup conforme e rejeitou o ID em ACCESS-02. Após o restauro explícito o running ficou conforme. Os comandos do intervalo de comparação foram leituras `show`. Repita na venv do **Bash WSL**:

```bash
python -B -m unittest -v campus.test_archive.PrivateArchive.test_restart_two_flask_processes_with_console_fixture
```

### Testar ida e retorno da Loopback0

O bootstrap define em R1 a Loopback0 `10.247.255.1/32` e a subinterface 802.1Q `Ethernet0/1.901`. Nos switches cria a SVI Vlan901 e a rota específica para a loopback via `10.247.1.4`. A sessão SSH percorre `Ethernet0/0` na VRF `clab-mgmt`. O teste abaixo exercita a tabela de roteamento de dados do lab e pode ser executado após boot de IOS autorizado.

| Onde executar | Primeira verificação IOS | O que procurar se falhar |
|---|---|---|
| CORE-01 e switches de acesso | `show ip route 10.247.255.1`, `show ip interface brief`, `show interfaces trunk` | Rota /32 via .4, Vlan901 up/up, VLAN 901 permitida e em forwarding no enlace correto |
| Em cada switch | `ping 10.247.1.4 source Vlan901` e `ping 10.247.255.1 source Vlan901` | Se .4 falhar, comparar portas e VLAN 901 nas duas pontas. Se .4 responder e a loopback falhar, conferir a rota /32 e o IP da loopback |
| R1 | `show ip interface brief`, `show running-config interface Ethernet0/1.901`, `show ip route 10.247.1.2` | Loopback0 up/up, tag 901 e rota conectada 10.247.1.0/29 |
| R1 | `ping 10.247.1.1 source Loopback0`, repetir para .2 e .3 | Localizar o lado sem resposta. Inspecionar ARP na subinterface, estado da SVI e rota de volta no switch atingido |
| Console de cada nó, para o caminho independente de gerência | `show ip route vrf clab-mgmt`, `show ip interface brief vrf clab-mgmt`, `show ip ssh` | IP em Ethernet0/0, rede conectada e serviço SSH habilitado. No WSL, conferir a rota ao endereço de gestão |

A bancada deve guardar a versão do IOS, as duas pontas e a saída real dos pings para atestar a Loopback0. O mapa sintético e um HTTP 200 não testam o encaminhamento desses pacotes. O acessor de CLI do portal aceita operações tipadas de hostname e VLAN. A manutenção das interfaces, do transporte e da Loopback0 consta do bootstrap e da CLI do laboratório.

A Parte 2 do desafio está no [plano FortiGate/Palo Alto](PLANO_VPN_IPSEC.md). A [extensão NETCONF histórica](PAINEL-NETCONF.md) e o [ensaio IPsec com implementações livres](EVIDENCIA-VPN.md) registram plataformas e provas distintas.
