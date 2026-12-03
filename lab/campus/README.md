# Campus Cisco no WSL

O cenário possui quatro dispositivos e três cabos de dados. O WSL alcança os quatro por uma bridge de gerência própria. Os tipos de imagem e as seis pontas estão definidos em [scenario.json](scenario.json). O [template Containerlab](campus.clab.yml) referencia as duas imagens do operador. O comando de subida materializa essa topologia e os arquivos de boot no diretório privado. O recibo informa quais componentes estavam disponíveis no computador conectado. [Inventário desta execução](INVENTARIO.md).

| ID e papel | Gerência em Ethernet0/0, VRF `clab-mgmt` | Trânsito IPv4 |
|---|---|---|
| core-01 · CORE-01 · IOL L2 | 172.31.247.2/28 | Vlan901 · 10.247.1.1/29 |
| access-01 · ACCESS-01 · IOL L2 | 172.31.247.3/28 | Vlan901 · 10.247.1.2/29 |
| access-02 · ACCESS-02 · IOL L2 | 172.31.247.4/28 | Vlan901 · 10.247.1.3/29 |
| r1 · R1 · IOL L3 | 172.31.247.5/28 | E0/1.901 · 10.247.1.4/29 e Loopback0 · 10.247.255.1/32 |

| Enlace | Porta do CORE-01 | Par | 802.1Q no desenho |
|---|---|---|---|
| Core → primeiro acesso | Ethernet0/1 | ACCESS-01 Ethernet0/1 | trunk 10,20,50,901 |
| Core → segundo acesso | Ethernet0/2 | ACCESS-02 Ethernet0/1 | trunk 10,20,50,901 |
| Core → roteador | Ethernet0/3 | R1 Ethernet0/1 | trunk do core transporta apenas 901. No roteador, subinterface .901 com `encapsulation dot1Q 901` |

O ID 901 identifica trânsito do laboratório. A tabela de VLANs de cada switch começa com os padrões do IOS e a 901. O comando `switchport trunk allowed vlan` só reserva o transporte das VLANs do desafio nos enlaces entre switches. A criação e nomeação de 10, 20 e 50 cabem ao formulário. A própria gerência é roteada e fora das VLANs de dados. O bootstrap coloca VTP em transparente. As portas de dados de R1 não usam comandos de switchport nem criam VLAN L2.

## Pré-validar sem iniciar imagens

**PowerShell do Windows**, na raiz do clone, usando a conta dona do WSL.

```powershell
wsl.exe --list --verbose
wsl.exe -d JuniperLab --cd "$($PWD.Path)"
```

**Bash do WSL**, ainda na raiz, como a conta Linux da bancada com acesso autorizado ao daemon Docker local. Use a mesma conta e filesystem privado POSIX para gerar e matricular as caixas. A validação do desenho e a renderização pública `show` também funcionam em Python sem Docker. A saída de `show` sem ID usa a sintaxe JSON aceita por YAML. O preflight verifica o daemon local, rotas Windows/WSL, pools Docker, colisões de nomes e a presença de três imagens distintas por função, incluindo o executor. O IOL é binário Linux em contêiner e dispensa QEMU/KVM. A presença de `/dev/kvm` consta apenas como inventário.

```bash
python3 -B lab/campus/campus.py check
python3 -B lab/campus/campus.py show
python3 -B lab/campus/campus.py show core-01
python3 -B lab/campus/campus.py show r1
python3 -B lab/campus/campus.py preflight
python3 -B lab/campus/campus.py status
```

Esperado na falta de mídia: `check` aprovado, `preflight` com código 1 e referências ausentes, `status` sem nós.

## Preparar mídia fornecida pela banca

O campus usa uma imagem IOL-L2 para três instâncias e outra IOL para R1. A banca identifica a edição, a versão, o direito de uso nesse runtime e o SHA-256 de cada arquivo por um canal confiável. Conserve o material em diretório privado fora deste repositório. A licença das imagens de referência do CML limita seu uso ao próprio CML. [Licença Cisco](https://developer.cisco.com/docs/modeling-labs/vm-images-for-cml-labs/)

**Wrappers prontos.** Para dois arquivos gerados por `docker image save`, confirme com o fornecedor as tags contidas nos arquivos. Use uma instalação dedicada ou verifique previamente se essas tags já pertencem a outra bancada. A carga restaura as tags presentes no arquivo. [Docker image load](https://docs.docker.com/reference/cli/docker/image/load/)

Em **Bash no compute**, substitua o diretório, os nomes de arquivo e as duas tags pelos valores do manifesto fornecido. O manifesto SHA256SUMS deve cobrir os dois arquivos que serão carregados. Se a verificação falhar, interrompa o preparo.

```bash
export CAMPUS_IOL_L2='vrnetlab/cisco_iol:L2-17.12.01'
export CAMPUS_IOL_L3='vrnetlab/cisco_iol:17.12.01'
MIDIA_BANCA='/caminho/privado/da-banca'
engine=(docker --host unix:///var/run/docker.sock)
(
  set -eu
  cd "$MIDIA_BANCA"
  sha256sum --check SHA256SUMS
  "${engine[@]}" image load --input switch-docker-save.tar
  "${engine[@]}" image load --input router-docker-save.tar
  "${engine[@]}" image inspect --format '{{.Id}} {{.Os}}/{{.Architecture}}' \
    "$CAMPUS_IOL_L2" "$CAMPUS_IOL_L3"
)
```

**Binários de IOL licenciados para Containerlab.** Para arquivos soltos fornecidos com essa autorização, use um checkout privado do wrapper compatível com o build da mídia. Na receita do vrnetlab, os nomes esperados são `cisco_iol-L2-<versão>.bin` e `cisco_iol-<versão>.bin`. Com os dois binários conferidos em `cisco/iol/` desse checkout, a montagem é `DOCKER_HOST=unix:///var/run/docker.sock make -C "$VRNETLAB/cisco/iol" docker-image`, onde `VRNETLAB` aponta para esse checkout. Guarde a revisão do wrapper e os IDs retornados por `image inspect`. Um disco de VM IOSvL2/IOSv fornecido para GNS3 segue o [preparo dos appliances no compute QEMU](../../docs/GNS3.md). [Receita do vrnetlab](https://github.com/srl-labs/vrnetlab/tree/master/cisco/iol)

De volta ao **clone Atlas** e no compute que receberá os nós, mantenha as tags efetivas exportadas e rode `python3 -B lab/campus/campus.py preflight`. O resultado esperado são três IDs de imagem distintos (executor, switch e roteador) e aprovação das verificações de rotas, pools e nomes. O preflight não inicializa equipamentos. No ensaio de 3 de dezembro, o executor estava disponível e a ausência das duas imagens IOS interrompeu aqui o aceite de boot.

## Subir com duas imagens autorizadas

**Bash do WSL.** Substitua as tags de exemplo pelas referências locais conferidas para as duas plataformas. O programa bloqueia quando as referências L2 e L3 apontam para a mesma imagem. O runtime precisa do Docker Engine local da distribuição e da imagem Containerlab 0.79.0. O wrapper usa os namespaces de rede/PID e o socket do Docker para montar os veth. Cada nó tem `image-pull-policy: Never`, sem publicação de portas. A bridge não solicita liberação de acesso externo e desabilita masquerade. As ACLs da VRF de gerência limitam IPv4/IPv6 aos prefixos locais e permitem a descoberta IPv6 de vizinhos.

```bash
export CAMPUS_IOL_L2=vrnetlab/cisco_iol:L2-17.12.01
export CAMPUS_IOL_L3=vrnetlab/cisco_iol:17.12.01
python3 -B lab/campus/campus.py preflight &&
  python3 -B lab/campus/campus.py up &&
  python3 -B lab/campus/campus.py status
```

A topologia e os arquivos de boot ficam em `$CAMPUS_STATE_DIR/runtime` ou em `~/.local/state/ml-campus/runtime` no sistema de arquivos Linux. O bootstrap cria uma senha aleatória por dispositivo, guarda-a fora do repositório e configura `mlops` com privilégio 15 e SSHv2. O nome de chave `CAMPUS-SSH` conserva o vínculo do servidor ao mudar o hostname. O template do kind na versão escolhida usa `no switchport` em Ethernet0/0 para IOL L2 e VRF de gerência. A aceitação efetiva exige verificar a imagem no console. [Template oficial v0.79.0](https://github.com/srl-labs/containerlab/blob/v0.79.0/nodes/iol/iol.cfg.tmpl), [mapeamento e persistência do kind](https://github.com/srl-labs/containerlab/blob/v0.79.0/nodes/iol/iol.go).

## Quatro consoles e cadastro com chave conferida

**Bash no compute WSL com o Docker do campus.** Abra um terminal para cada caixa. Use o nome do nó, o rótulo do projeto e o PID do contêiner para escolher o console. Repita o bloco trocando `core-01` por `access-01`, `access-02` e `r1`. A inspeção mostra o entrypoint, o uso de TTY/stdin e os sockets do namespace. O caminho por TCP requer `nsenter`, `ss` e um cliente `telnet` no compute.

```bash
id_no=core-01
caixa="clab-ml-campus-$id_no"
engine=(docker --host unix:///var/run/docker.sock)
"${engine[@]}" inspect -f 'lab={{index .Config.Labels "containerlab"}} imagem={{.Image}} entrada={{json .Config.Entrypoint}} tty={{.Config.Tty}} stdin={{.Config.OpenStdin}} rede={{.HostConfig.NetworkMode}}' "$caixa"
"${engine[@]}" top "$caixa" -eo comm
(
  set -eu
  test "$("${engine[@]}" inspect -f '{{index .Config.Labels "containerlab"}}' "$caixa")" = ml-campus
  test "$("${engine[@]}" inspect -f '{{.State.Running}}' "$caixa")" = true
  pid_no=$("${engine[@]}" inspect -f '{{.State.Pid}}' "$caixa")
  test "$pid_no" -gt 1
  test "$(sudo readlink "/proc/$pid_no/ns/net")" != "$(readlink /proc/self/ns/net)"
  # Qualquer mapeamento para o host exige revisar o isolamento antes de abrir o console.
  test -z "$("${engine[@]}" port "$caixa")"
  sudo nsenter --net="/proc/$pid_no/ns/net" -- ss -lntp 'sport = :5000'
)
```

Com o entrypoint `/entrypoint.sh`, confirme o supervisor `iouyap` na lista de processos e o listener 5000 **no namespace do nó**. O wrapper de referência executa IOL sob esse supervisor. O listener pode atender também no endereço de gerência interno. Mantenha esse segmento exclusivo dos participantes do laboratório, sem publicação para o host ou encaminhamento para fora. O código e o comportamento da imagem disponível na banca determinam qual variante usar. [Entrypoint vrnetlab](https://raw.githubusercontent.com/srl-labs/vrnetlab/master/cisco/iol/docker/entrypoint.sh) · [Console do supervisor](https://raw.githubusercontent.com/clab-labs/iouyap-go/main/console.go)

Após a inspeção positiva, abra um cliente no próprio loopback do namespace. O comando usa o cliente Telnet instalado no compute. Pressione Enter para ver o prompt; para sair do cliente, pressione Ctrl+] e digite `quit`.

```bash
pid_no=$("${engine[@]}" inspect -f '{{.State.Pid}}' "$caixa")
sudo nsenter --net="/proc/$pid_no/ns/net" -- setpriv --reuid "$(id -u)" --regid "$(id -g)" --clear-groups telnet 127.0.0.1 5000
```

Em imagem cujo supervisor comprovadamente encaminha a entrada e a saída da TTY para o console IOS, com `tty=true` e `stdin=true`, também é possível usar `"${engine[@]}" attach --sig-proxy=false --detach-keys=ctrl-p,ctrl-q "$caixa"`. Pressione Ctrl+P e Ctrl+Q para desanexar. Um stream de mensagens de inicialização sem prompt exige conferir o entrypoint e o listener. Este ensaio não dispunha das imagens Cisco para testar essas rotas. Use o console inicial para obter identidade e chave pública; faça a leitura integral da running em sessão SSH privada, pois a TTY do supervisor pode ser copiada para stdout do contêiner.

**CLI Cisco dos quatro nós.** Registre por console modelo/build, série reportada, prompt de origem, IP de gerência e VRF. Confira a associação da interface roteada. Se `show inventory` não trouxer a série do chassis, confira `Processor board ID` em `show version`. Se o NOS não informar uma identidade confiável, registre a lacuna e mantenha o cadastro para escrita pendente. O identificador de um equipamento emulado é o valor apresentado pelo NOS. A chave RSA pública deve vir de `Key Data` do rótulo `CAMPUS-SSH` nesse mesmo console local.

```text
terminal length 0
show version
show inventory
show running-config | include ^hostname
show ip interface brief
show vrf
show running-config interface Ethernet0/0
show ip route vrf clab-mgmt
show ip ssh
show crypto key mypubkey rsa
```

**Bash do WSL.** Para cada ID, informe a série observada e cole apenas os dígitos hexadecimais do campo Key Data. Finalize com Ctrl+D. Um pin ou série diferente do registro prévio exige resolução da identidade pelo operador. A inscrição não altera o equipamento.

```bash
python3 -B lab/campus/campus.py enroll core-01
python3 -B lab/campus/campus.py enroll access-01
python3 -B lab/campus/campus.py enroll access-02
python3 -B lab/campus/campus.py enroll r1
```

A matrícula grava `targets.json` e o arquivo `<id>.known_hosts` em modo 0600 sob a raiz privada 0700 usada em `enroll`. A linha do pin associa o IP ao material RSA conferido no console. Entre pelo IP correspondente para que o SSH use essa associação. Do **mesmo ambiente do backend**, valide primeiro um único nó. Para os outros, substitua arquivo e IP juntos conforme a tabela inicial. O comando pede o segredo do usuário do lab por entrada privada no terminal. Use a CLI do portal para as consultas da banca.

```bash
raiz_ios=${CAMPUS_STATE_DIR:-"$HOME/.local/state/ml-campus"}
ssh -o StrictHostKeyChecking=yes -o GlobalKnownHostsFile=/dev/null \
    -o "UserKnownHostsFile=$raiz_ios/access-01.known_hosts" mlops@172.31.247.3
```

Esperado: prompt de ACCESS-01, `show version` e `show ip interface brief` da caixa. Se a chave divergir, confira-a no console daquele nó antes de atualizar o cadastro. Uma chave coletada somente da rede não estabelece o vínculo de confiança.

**Iniciar o portal integrado.** No shell da conta Linux proprietária da matrícula, na raiz do clone e com o venv do Atlas ativo, aponte `CAMPUS_IOS_STATE_DIR` para a raiz **já usada no enroll**, incluindo os caminhos absolutos que o manifesto registra. Separe dela o `CAMPUS_STATE_DIR` existente do portal para preservar históricos e backups. O exemplo mantém o galpão Linux já matriculado na mesma instalação. Preserve os valores reais de seu serviço se a instalação usa outras pastas, rede ou porta.

```bash
export CAMPUS_IOS_STATE_DIR="$raiz_ios"
export CAMPUS_STATE_DIR="$HOME/.local/state/atlas-galpao-banca"
export CAMPUS_LINUX_MANIFEST="$HOME/.local/share/atlas-galpao-banca/backend/targets.json"
export NOC_MGMT_CIDR=127.0.0.0/29
export CAMPUS_LINUX_RUNTIME=gns3
test "$CAMPUS_IOS_STATE_DIR" != "$CAMPUS_STATE_DIR" &&
  test -r "$CAMPUS_IOS_STATE_DIR/targets.json" &&
  test -r "$CAMPUS_LINUX_MANIFEST" &&
  python -m campus.banca --integrado --porta 5241
```

Em uma bancada nova com **somente o Site Demo Cisco**, inicie o portal com as matrículas dos nós já conferidas. Os manifestos Linux são opcionais. Na mesma venv do WSL, use:

```bash
env -u CAMPUS_LINUX_MANIFEST -u NOC_MANIFEST \
    CAMPUS_IOS_STATE_DIR="$raiz_ios" CAMPUS_STATE_DIR="$HOME/.local/state/atlas-banca" \
    python -B -m campus.banca --integrado --porta 5241
```

Use a porta livre reservada para o portal. Em uma instalação existente, este é o comando de partida da própria instância integrada. A conta que o executa precisa alcançar os quatro IPs de gerência e ser dona dos arquivos privados nos caminhos registrados. No Windows, a banca entra por **Abrir Atlas Banca** e usa a sessão local para **CLI**, leitura integral e backup. [Entrada local do Atlas](../../docs/SESSAO-BANCA.md)

## Aceite de controle, dados e configuração

| Momento, contexto CLI | Verificação | Resultado esperado e primeiro diagnóstico |
|---|---|---|
| Antes, nos três switches | `show vlan brief`, `show interfaces trunk`, `show interfaces switchport`, `show vtp status`, `show spanning-tree vlan 901` | VLAN 901 ativa. Confira VID permitido, VID ativo, estado forwarding e porta de cada par. A lista de permitido por si só não prova que a VLAN existe/encaminha. |
| Antes, em R1 | `show ip interface brief`, `show running-config interface Ethernet0/1.901`, `show ip route 10.247.255.1` | Loopback0 up, destino local e subinterface associada a 901. Se a subinterface estiver down, confira o estado da interface física e o cabo E0/1 ↔ CORE E0/3. |
| Ida, nos três switches | `show ip route 10.247.255.1`, `show ip arp 10.247.1.4`, `ping 10.247.255.1 source Vlan901 repeat 3` | A rota /32 aponta para 10.247.1.4 pelo SVI901. O tráfego dos ACCESS cruza primeiro seu trunk até CORE; o CORE encaminha os quadros da VLAN de trânsito ao R1. Confira ARP/estado do SVI se a rota não resolver o próximo salto. |
| Volta, em R1 | `ping 10.247.1.1 source Loopback0 repeat 3`, `ping 10.247.1.2 source Loopback0 repeat 3`, `ping 10.247.1.3 source Loopback0 repeat 3` | A rede .0/29 é diretamente conectada e cada SVI responde pela rota de volta à loopback. Confira `show arp` e as VLANs permitidas nas duas pontas do enlace correspondente. |
| Nos seis extremos | `show interfaces Ethernet0/X`, `show cdp neighbors detail` e, nos switches, `show interfaces Ethernet0/X switchport` com X conforme a tabela | Registre link/protocolo, último erro e contadores nos instantes anterior e posterior à sonda. A ponta de R1 usa `show interfaces Ethernet0/1.901`. CDP pode estar desativado na imagem; rótulos do desenho não são vizinhança medida. |
| Depois de aplicar no switch selecionado | Releia `show running-config \| include ^hostname`, `show vlan id 10`, `show vlan id 20`, `show vlan id 50`, `show interfaces trunk` | Registre o valor literal do nome incluindo `VLAN_SEGURANÇA`. Se um campo faltar ou divergir, guarde o observado no terminal, no alerta e no resultado da operação. O hostname é editável e o nome no desenho permanece a identidade de inventário do nó. |
| Após validação e save pelo painel | `show startup-config \| include ^hostname`, `show vtp status`, `dir flash:`, `show vlan brief`, e, se suportado, `show startup-config \| section ^vlan` | Hostname em startup, entradas VLAN no mecanismo efetivamente usado e backup privado do nó certo. Uma listagem de vlan.dat demonstra arquivo, sem provar quais nomes contém. Confirme os nomes depois de reinício seletivo apenas quando a exportação e a recuperação da sua imagem estiverem sob controle. |
| Idempotência e divergência | Reaplique os mesmos valores no mesmo nó. Em seguida altere só o esperado da VLAN 20 e use a ação de leitura. Restaure o campo e consulte novamente. | Guarde o delta vazio e a ausência de nova escrita, o texto esperado/observado do alerta e a recuperação de conformidade. As outras caixas e a 901 devem permanecer com seus estados iniciais. |

Se a imagem não aceitar a forma abreviada do ping com parâmetros, use o ping estendido interativo na CLI, informando o mesmo destino e a mesma origem. O teste utiliza somente os prefixos de bancada. Em uma rede com apenas esses quatro nós não há um host final da VLAN 20. O ping à loopback prova o caminho IP pela VLAN 901. Valide separadamente a presença/nome da VLAN 20 e sua elegibilidade no trunk via CLI, sem atribuir esse ping à VLAN de voz.

## Preservar a configuração e encerrar

**Bash do WSL.** Interrompa sondas do campus e preserve em área privada o backup validado de cada equipamento, as chaves e, se a imagem exigir, sua base VLAN separada. `down` confere nomes, rótulos do Containerlab, participantes da bridge e o arquivo de topologia proprietário. O comando de destruição se limita ao arquivo desse campus e conserva o diretório privado e as montagens de NVRAM. O comportamento de `vlan.dat` após recriar o contêiner depende da imagem.

```bash
python3 -B lab/campus/campus.py status
python3 -B lab/campus/campus.py down
python3 -B lab/campus/campus.py status
```

Para retomar, use as mesmas referências e repita a subida, o aceite em console e as consultas de persistência. Em estado parcial preserve o runtime da execução e confira o proprietário do contêiner antes de agir.
