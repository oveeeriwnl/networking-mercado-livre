# Switch Cisco no WSL

O lab preparado contém um IOL L2 e dois hosts Linux. O Docker do WSL cria uma bridge exclusiva para a gerência e dois enlaces Ethernet dedicados para a VLAN 20. O frontend acessa a gerência via SSH. Quem encaminha os quadros dos hosts é o switch.

## Inventário verificado no computador conectado

| Consulta, em 3 de dezembro de 2026 | Resultado |
|---|---|
| Windows e WSL | Windows 11 Pro. `Ubuntu`, `JuniperLab` e `docker-desktop` cadastrados em WSL 2. A primeira consulta encontrou as três distribuições paradas. No inventário detalhado seguinte, Ubuntu já estava em execução. Abrir uma distribuição pode ativar seus serviços pelo systemd. |
| Ubuntu | Ubuntu 26.04 LTS. O cliente disponível por integração informou que Docker estava indisponível nessa distribuição. Uma segunda coleta exibiu aviso de inicialização da sessão systemd do usuário root e prosseguiu. |
| JuniperLab | Ubuntu 24.04.4 LTS, kernel WSL2 6.18.33.2 e Docker cliente/servidor 29.8.0, com socket local. Usuário padrão root. A consulta encontrou 16 CPUs lógicas, 21 GiB de memória total e cerca de 938 GiB disponíveis no sistema de arquivos da distribuição. As duas distribuições mostraram o dispositivo `/dev/kvm`. A execução de uma VM em KVM permanece sem teste. |
| Laboratório anterior | `/opt/juniper-evpn/topology.clab.yml` usa `juniper_cjunosevolved` e nós `linux`. O script `lab.sh` executa o Containerlab com Docker, via `ghcr.io/srl-labs/clab:0.79.0`, rede e PID do host e mounts de socket, netns e diretório do lab. Quatro hosts em execução e duas folhas Juniper encerradas na consulta ao daemon. |
| Imagens | Imagens locais de cJunosEvolved 25.2R1.8-EVO, hosts Alpine do Juniper, Alpine 3.22.1, Python Alpine 3.12 e Containerlab 0.79.0. A busca focada nos diretórios das distribuições e por nomes de imagens nas pastas usuais do Windows não encontrou uma candidata Cisco L2. Uma etiqueta, mesmo presente, não demonstraria licença de uso. |
| Redes e porta | Juniper em `172.31.250.0/24`. O preflight do projeto conferiu as tabelas Windows e WSL IPv4/IPv6, os pools das redes Docker e a porta TCP 5188. O prefixo de gerência proposto estava livre e a porta sem listener ao testar. |
| Resultado da pré-validação | O comando `labctl.py preflight` confirmou as imagens locais Alpine e Containerlab, depois encerrou com código 1 em `Imagem local indisponível: vrnetlab/cisco_iol:L2-17.12.01`. O comando `status` retornou zero nós do projeto. O inventário não iniciou um deploy nem enviou comandos de partida/parada aos contêineres Juniper. |

Para repetir todo o inventário, use este **único bloco no PowerShell do Windows**, na raiz do clone. O script consulta os nomes de imagens, portas, rotas e parâmetros públicos de topologia. O conteúdo de configurações, licenças e segredos fica fora da saída. Examine o resultado em privado antes de compartilhar trechos.

```powershell
& .\lab\inventario.ps1
```

## Gerência, dados e mídia

| Nó | Gerência na bridge `ml-candidato-mgmt` | Enlace de dados |
|---|---|---|
| Switch `sw` | `172.31.249.10/28`, SSH/22 na `Ethernet0/0` roteada em VRF `clab-mgmt` | `Ethernet0/1` para A e `Ethernet0/2` para B |
| `voz-a` | `172.31.249.11/28`, eth0 | `198.18.20.1/30`, eth1 |
| `voz-b` | `172.31.249.12/28`, eth0 | `198.18.20.2/30`, eth1 |

A bridge também reserva `fd42:6d6c:249::/64`. A gerência usa somente adjacência local no fluxo do app. A VLAN 1 fica reservada na aplicação. A gerência deste IOL está na porta roteada. As portas de dados começam desligadas para que a primeira criação das VLANs ocorra pelo formulário.

A topologia segue o kind `cisco_iol`, `type: L2`. O IOL executa como binário Linux encapsulado em imagem Docker e dispensa KVM. O IOSvL2, alternativa caso essa seja a mídia disponível futuramente, usa QEMU com kind `cisco_vios` e `type: switch`. Ele exige topologia, nomes de interfaces e bootstrap próprios e deve ser testado com a sua versão e aceleração. A tag do IOL usada no exemplo identifica o formato do wrapper local. A Cisco restringe imagens distribuídas com o CML ao próprio CML, salvo licença adequada para outro ambiente. Confirme a autorização específica para Containerlab e obtenha o artefato pelo seu canal autorizado. [Cisco sobre a licença das imagens](https://developer.cisco.com/docs/modeling-labs/vm-images-for-cml-labs/), [Containerlab IOL](https://containerlab.dev/manual/kinds/cisco_iol/), [Containerlab vIOS](https://containerlab.dev/manual/kinds/cisco_vios/).

## Preparar e subir o switch

1. **PowerShell do Windows, na raiz do clone.** Abra o Bash de JuniperLab no diretório atual.

   ```powershell
   wsl.exe -d JuniperLab --cd "$($PWD.Path)"
   ```

2. **Bash do WSL.** Se a imagem aprovada já constar do daemon, pule a importação. Para um arquivo recebido no formato `docker save`, obtenha o SHA-256 confiável pelo canal de distribuição que autorizou a mídia e rode o bloco abaixo. Um binário IOL cru precisa do empacotamento pelo vrnetlab compatível com a versão do Containerlab. O arquivo e a licença ficam em armazenamento privado externo ao clone. [Empacotamento do vrnetlab](https://github.com/srl-labs/vrnetlab/tree/master/cisco/iol).

   ```bash
   read -er -p 'Caminho do tar Docker autorizado: ' TAR_IOL
   read -r -p 'SHA-256 publicado pelo fornecedor da mídia: ' SHA_IOL
   [[ "$SHA_IOL" =~ ^[[:xdigit:]]{64}$ ]] &&
     printf '%s  %s\n' "$SHA_IOL" "$TAR_IOL" | sha256sum --check --strict - &&
     docker --host unix:///var/run/docker.sock load --input "$TAR_IOL"
   ```

3. **Bash do WSL.** Escolha a referência **local de IOL L2** confirmada na importação. Para a etiqueta de exemplo, execute a sequência abaixo. O wrapper usa o mesmo Docker Engine da distribuição e o mesmo executor Containerlab do Juniper. Os artefatos do novo lab ficam em `$HOME/.local/state/ml-candidato` no sistema de arquivos Linux. O diretório fica com modo 0700. O bootstrap gera um segredo aleatório local para `mlops` e restringe as VTY a SSH. Docker e Containerlab usam somente as imagens já presentes. O preflight de `up` se repete sob trava e recusa conflitos de IP, nomes, rede, socket remoto ou porta HTTP.

   ```bash
   export ML_IOL_IMAGE=vrnetlab/cisco_iol:L2-17.12.01
   python3 lab/labctl.py preflight &&
     python3 lab/labctl.py up &&
     python3 lab/labctl.py status
   ```

   Esperado após a inicialização com a mídia correta: três nós do projeto. Em caso de falha parcial, examine `status`. Use o console e a inspeção individual do contêiner para diagnosticar. O bootstrap contém `SW-BOOT`, gerência e SSHv2. Registre o nome e a versão reais lidos no passo seguinte. A saída do console e arquivos `boot.cfg`, `password`, `boot_config.txt`, NVRAM e `vlan.dat` são privados. [Implementação do IOL na versão 0.79.0](https://github.com/srl-labs/containerlab/tree/v0.79.0/nodes/iol).

4. **Bash do WSL.** Conecte pelo console associado ao contêiner do switch. Pressione Enter para obter o prompt. Esse caminho local funciona independentemente da confiança em SSH. O atalho de saída preserva o processo.

   ```bash
   docker --host unix:///var/run/docker.sock attach --sig-proxy=false --detach-keys=ctrl-p,ctrl-q clab-ml-candidato-sw
   ```

   **CLI Cisco, pelo console local.** Se estiver em `>`, use `enable`. Capture somente modelo/versão de software, hostname, estado da gerência e tabela inicial de VLANs. No último comando identifique a chave pública de nome `ML-HOST` e copie apenas os dígitos hexadecimais sob `Key Data`. Para sair do attach pressione **Ctrl+P** e depois **Ctrl+Q**.

   ```text
   terminal length 0
   show version
   show running-config | include ^hostname
   show ip interface brief
   show vrf
   show vlan brief
   show ip ssh
   show crypto key mypubkey rsa
   ```

5. **Bash do WSL, mesmo usuário Linux que iniciou o lab.** Cole os dígitos do console no primeiro comando e finalize a entrada com Ctrl+D. O importador converte a chave no formato OpenSSH, cria o `known_hosts` privado e mostra seu fingerprint SHA-256. Ele recusa uma chave diferente para a mesma instância. Uma divergência exige verificar novamente o console e a identidade do nó.

   ```bash
   command -v python3 openssl ssh-keygen
python3 lab/pin.py
   export SWITCH_HOST=172.31.249.10 SWITCH_PORT=22 SWITCH_USERNAME=mlops SWITCH_MGMT_VLAN=1
   export SWITCH_KNOWN_HOSTS="$HOME/.local/state/ml-candidato/known_hosts"
   export SWITCH_PASSWORD="$(< "$HOME/.local/state/ml-candidato/password")"
   unset SWITCH_SECRET
   ip route get "$SWITCH_HOST"
   ssh-keygen -lf "$SWITCH_KNOWN_HOSTS"
   ```

   Esperado: destino pela bridge de gerência, chave RSA fixada e usuário com privilégio 15. O bootstrap gera chave RSA com rótulo próprio para preservar a identidade SSH ao trocar o hostname. Mantenha esta sessão para iniciar o app pelos comandos do README. Se o TCP/22 não responder, confira a VRF, `Ethernet0/0`, chave e VTY no console. Qualquer divergência no hostname observado ou nas VLANs precisa ser investigada no resultado da aplicação.

## Tráfego da VLAN 20

Primeiro aplique e valide o formulário conforme o README e confira o backup. Para o ensaio de encaminhamento, prepare as duas portas exclusivamente dedicadas aos hosts. A atribuição das portas é feita pela CLI depois da criação da VLAN pelo formulário. Deixe explícito na evidência que essa associação é uma mudança separada.

**CLI Cisco.**

```text
show vlan id 20
configure terminal
interface range Ethernet0/1 - 2
 switchport mode access
 switchport access vlan 20
 spanning-tree portfast
 no shutdown
end
show interfaces Ethernet0/1 switchport
show interfaces Ethernet0/2 switchport
show spanning-tree vlan 20
show mac address-table dynamic vlan 20
```

**Bash do WSL.** Compare portas, MACs e contadores antes e depois do tráfego. Os endereços a seguir pertencem aos dois hosts dedicados.

```bash
docker exec clab-ml-candidato-voz-a ip addr show dev eth1
docker exec clab-ml-candidato-voz-b ip addr show dev eth1
docker exec clab-ml-candidato-voz-a ip -s link show dev eth1
docker exec clab-ml-candidato-voz-a ping -I eth1 -c 3 198.18.20.2
docker exec clab-ml-candidato-voz-b ping -I eth1 -c 3 198.18.20.1
docker exec clab-ml-candidato-voz-a ip neigh show dev eth1
docker exec clab-ml-candidato-voz-a ip -s link show dev eth1
```

**CLI Cisco.** Repita `show mac address-table dynamic vlan 20` e leia `show interfaces Ethernet0/1` e `show interfaces Ethernet0/2`. Espera-se o MAC de A em E0/1 e o de B em E0/2, ambos na VLAN 20. O quadro ARP de A entra sem tag pela porta de acesso. O switch aprende o MAC de origem e difunde a consulta pelas outras portas da VLAN em forwarding. A resposta de B permite aprender o segundo MAC. Os quadros ICMP unicast seguem pela porta associada ao destino e deixam a porta de acesso sem tag. A troca ocorre na mesma sub-rede, sem gateway. Se o ARP ficar incompleto, compare link/estado STP, VLAN operacional e MAC na porta de ingresso antes de procurar uma falha em IP. Esta demonstração usa hosts de teste como endpoints e não configura telefonia nem QoS.

Para manter a configuração das portas, valide a VLAN operacional em cada comando show interfaces ... switchport acima, execute `write memory` na CLI e releia `show startup-config | section ^interface Ethernet0/[12]`. Confira os dois blocos. Com hostname e VLANs já validados, o app pode pular o save. Faça um novo backup validado pelo formulário depois da verificação das portas. Para voltar ao bootstrap das duas portas exclusivas, execute na CLI `configure terminal`, `interface range Ethernet0/1 - 2`, `shutdown`, `no switchport access vlan`, `no spanning-tree portfast`, `end`. Confirme novamente o estado local e salve por CLI somente depois de validar o resultado desejado. A volta do nome esperado da VLAN 20 no exercício de **Somente validar** é exclusivamente no formulário.

## Parada seletiva e retorno

**Bash do WSL.** Antes de desmontar, confira o backup do app e a persistência efetiva conforme o README. Em plataformas que mantêm VLANs separadamente em `vlan.dat`, confirme sua localização e exporte a base por mecanismo suportado para guarda privada antes de descartar o contêiner. Na versão 0.79.0, o kind monta a NVRAM no diretório do nó. Isso sozinho não demonstra como uma imagem específica guarda todas as VLANs. A interrupção da sessão web é feita com Ctrl+C no terminal do Flask.

```bash
python3 lab/labctl.py status
python3 lab/labctl.py down
python3 lab/labctl.py status
unset SWITCH_PASSWORD SWITCH_SECRET
```

O comando de parada confere nomes, rótulos, topologia proprietária e eventuais participantes externos na rede própria. Executa `destroy -t` para essa topologia e mantém o diretório privado. Para retornar, repita o passo 3 com a mesma imagem e digest local e reconfira a chave no console. Registre separadamente a releitura após reinício, se realizada. As demais topologias e o daemon continuam sob o controle de seus operadores.

## Evidência desta entrega

Executados na distribuição JuniperLab: leitura da topologia e do executor anteriores, consulta de imagens/rotas/porta, preflight com bloqueio por imagem ausente, status com zero nós, leitura YAML por PyYAML 6.0.1 e análise sintática dos dois scripts Python. Um teste sintético com chave RSA temporária verificou importação, busca do IP em `known_hosts` e modo 0600. O script PowerShell de inventário também foi executado nas duas distribuições. O deploy, hostname/versão do Cisco, a aceitação de `Ç`, os estados de VLAN, a persistência e o tráfego de dados descritos no roteiro aguardam uma imagem Cisco compatível e autorizada.
