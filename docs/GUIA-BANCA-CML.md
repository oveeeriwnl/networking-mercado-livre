# Guia da banca · Atlas Campus no Cisco DevNet CML

**Responsável pelo projeto e pela demonstração:** Vinicius Almeida ([oveeeriwnl](https://github.com/oveeeriwnl)).

Para começar com um único switch, monte APP, OOB-LOCAL e ACCESS-01. Acrescente CORE-01, ACCESS-02 e R1 para a topologia completa. A trilha Cisco usa SSH/Netmiko. O formulário original é a entrega da Parte 1. O Atlas Campus acrescenta inventário, prévia, CLI de consulta e backup baixável. O [índice de evidências](evidencias/cml/README.md) separa o que foi ensaiado em cada trilha.

## 1. Clone limpo e preparação no Windows

No Windows, use PowerShell para abrir o WSL existente. Na distribuição Ubuntu, se faltarem Git, Python 3 com `venv` ou OpenSSH, instale com `sudo apt update` e `sudo apt install git python3 python3-venv openssh-client`. No **Bash do WSL**, execute:

```bash
git clone https://github.com/oveeeriwnl/networking-mercado-livre.git
cd networking-mercado-livre
git checkout --detach c057f3f17e9e5abe57c00c5ffcd3d382c45bea86
git rev-list --count HEAD
python3 -B lab/campus/campus.py check
```

O resultado esperado é `8` e confirmação de quatro caixas, três enlaces e seis pontas. A checagem é estática. Para rodar a demonstração local no Chrome do Windows, siga o [perfil Windows](BANCA-WINDOWS.md) com estado próprio e portas livres, e selecione `-Fixture` se usar a CLI sintética. Essa demonstração permite ensaiar a operação do portal sem reserva.

No **PowerShell do Windows**, conecte o cliente VPN autorizado e abra no Chrome o host HTTPS fornecido em **Access Details**. Se o painel falhar, teste apenas a porta HTTPS desse host com `Test-NetConnection -ComputerName $cmlHost -Port 443`, onde `$cmlHost` é o host indicado na reserva. Digite as credenciais diretamente nas telas da Cisco. Confirme que a reserva está **Active**, a versão e a janela disponível. A execução de referência usou **CML 2.7.2** e **Cisco IOL L2 IOS XE 17.15.1 fc4**. A disponibilidade de catálogo e a rota dos nós dependem da reserva. [Conexão oficial ao Sandbox](https://developer.cisco.com/docs/sandbox/connection/) · [Notas do CML 2.7](https://developer.cisco.com/docs/modeling-labs/2-7/cml-release-notes/)

O Windows e o WSL servem ao clone, à revisão e ao acesso ao painel CML. No ensaio, o navegador que operou o IOS foi o Firefox da **APP** dentro do CML. A VPN para o controlador não comprovou rota direta até a gerência dos switches pelo Windows. Para esta reprodução, mantenha o Atlas na APP e dispense bridge externa, encaminhamento de porta e rota da VPN para a rede OOB.

## 2. Topologia isolada no Workbench

Crie um **lab novo**. Deixe o lab padrão e outras reservas em funcionamento. Adicione **IOL L2** para os três switches, **IOL** para R1, **Desktop** para a APP Alpine e **Unmanaged Switch** para OOB-LOCAL. Se a capacidade da reserva for menor, use a montagem de um switch. Use somente as imagens disponibilizadas pelo catálogo com direito de uso no CML. O repositório contém somente código e configurações de exemplo. Para GNS3, use [seu procedimento e mídia autorizada próprios](GNS3-DESAFIO.md). [Importação no CML 2.7](https://developer.cisco.com/docs/modeling-labs/2-7/importing-labs/)

Use os rótulos e os endereços do [cenário](../lab/campus/scenario.json). Os prefixos abaixo são exemplos privados do lab, sem roteamento externo.

| Caixa | Definição | Porta OOB | IP de gerência | Trânsito 901 |
| --- | --- | --- | --- | --- |
| APP | Desktop Alpine | `eth0` → OOB-LOCAL porta 0 | `172.31.247.1/28` | — |
| CORE-01 | IOL L2 | `Ethernet0/0` → OOB-LOCAL porta 1 | `172.31.247.2/28` na SVI 99 | `10.247.1.1/29` |
| ACCESS-01 | IOL L2 | `Ethernet0/0` → OOB-LOCAL porta 2 | `172.31.247.3/28` na SVI 99 | `10.247.1.2/29` |
| ACCESS-02 | IOL L2 | `Ethernet0/0` → OOB-LOCAL porta 3 | `172.31.247.4/28` na SVI 99 | `10.247.1.3/29` |
| R1 | IOL L3 | `Ethernet0/0` → OOB-LOCAL porta 4 | `172.31.247.5/28` na porta L3 | `10.247.1.4/29` em `Ethernet0/1.901` |

- CORE `E0/1` ↔ ACCESS-01 `E0/1` e CORE `E0/2` ↔ ACCESS-02 `E0/1` são trunks para 10, 20, 50 e 901.
- CORE `E0/3` ↔ R1 `E0/1` carrega somente a tag 901. A Loopback0 de R1 é `10.247.255.1/32`.
- OOB-LOCAL liga somente gerência. Separe a segunda interface da APP, `eth1`, para o NAT temporário. Confira o nome e o carrier em `ip -br link`. Use portas livres equivalentes do nó não gerenciado se a numeração do painel começar em 1.

### Day-0 da APP e Internet temporária

Com a APP parada, coloque em **Config** o conteúdo de [app-day0.sh](../lab/cml/app-day0.sh). O CML 2.7 carrega esse script como root no boot. Ele configura apenas o endereço OOB de exemplo em `eth0`. Use uma conta local privada definida na reserva, sem versionar suas credenciais; evite a conta e senha padrão em uma APP ligada ao NAT. Abra **VNC** para o Firefox. Para preparar a rede e instalar pacotes, use o terminal da VNC com elevação local ou o console serial autorizado. [Desktop Alpine no CML 2.7](https://developer.cisco.com/docs/modeling-labs/2-7/desktop/)

Se a reserva permitir e a APP ainda precisar de dependências, adicione um **External Connector**, selecione **NAT** e ligue sua única porta à `eth1` da APP. Inicie o conector antes de solicitar DHCP. Na **APP, como administrador local**, execute:

```sh
ip -br link
ip -4 -br addr
ip link set dev eth1 up
udhcpc -i eth1 -n -q
ip -4 route show dev eth1
wget -q -O /dev/null https://github.com/
apk add git python3 py3-pip openssh-client-default openssl
```

Esperado na interface NAT: endereço oferecido por DHCP, rota e HTTPS funcional. A rede NAT padrão do CML costuma ser `192.168.255.0/24` e é configurável. Mantenha `172.31.247.1/28` somente em `eth0`. Se a reserva não oferece saída, solicite o canal de transferência aprovado para uma cópia do código e dependências compatíveis com o Python e o musl da APP. [External Connector no CML 2.7](https://developer.cisco.com/docs/modeling-labs/2-7/external-connectors/)

Enquanto a APP ainda tem acesso aos pacotes, abra um **terminal da conta que operará o portal**. O exemplo usa sua sessão gráfica, que pode ser diferente da sessão root do console serial:

```sh
id -un
printf '%s\n' "$HOME"
umask 077
base="$HOME/.local/share/atlas-cml"
mkdir -p "$base"
git clone https://github.com/oveeeriwnl/networking-mercado-livre.git "$HOME/atlas-cml-src"
cd "$HOME/atlas-cml-src"
git checkout --detach c057f3f17e9e5abe57c00c5ffcd3d382c45bea86
python3 -m venv "$base/venv"
"$base/venv/bin/python" -m pip install -r requirements.txt -r noc/requirements.txt
"$base/venv/bin/python" -B -c 'from campus.app import create_app'
```

Ao ler este guia de uma cópia de revisão que já contém os dois scripts de `lab/cml/`, transfira esses arquivos pequenos pelo canal aprovado, ou use os mesmos comandos diretamente no clone publicado conforme [a seção de partida](#4-partida-do-atlas-e-formulário-clássico). Após instalar, retire o cabo NAT no Workbench. Na **APP, como administrador**, confira `ip -4 route show dev eth1` e, se ainda houver lease, limpe somente esse enlace temporário:

```sh
ip -4 route flush dev eth1
ip -4 addr flush dev eth1 scope global
ip link set dev eth1 down
ip -4 -br addr
ip -4 route
```

Esperado: `eth0` continua com a rota conectada `172.31.247.0/28`. O navegador será local na APP. A prova anterior de egress foi pela interface ligada ao NAT naquela execução. Separá-lo em `eth1` é o procedimento de montagem deste guia.

## 3. Preparar IOS, conferir pin e matricular

No **console de cada IOL**, confira `show version`, `show ip interface brief` e `show ip ssh`. A cor verde do nó indica que o CML iniciou a caixa. Registre a versão e o modelo que o IOS devolveu. Para montar a primeira caixa (ACCESS-01), entre em modo privilegiado e prepare só a gerência. Substitua o valor entre sinais de menor/maior pela credencial descartável escolhida na hora. Digite essa linha fora de capturas e sessões gravadas.

```text
configure terminal
hostname ACCESS-01
vtp mode transparent
vlan 99
 name GERENCIA_OOB
exit
interface Ethernet0/0
 switchport mode access
 switchport access vlan 99
 no shutdown
exit
interface Vlan99
 ip address 172.31.247.3 255.255.255.240
 no shutdown
exit
ip domain name atlas-lab.example
username mlops privilege 15 secret <senha-local-descartavel>
ip ssh version 2
ip access-list standard ATLAS-OOB
 permit host 172.31.247.1
exit
line vty 0 4
 login local
 transport input ssh
 access-class ATLAS-OOB in
exit
end
```

Se `show ip ssh` indicar que não há chave, gere RSA na **caixa nova** com `crypto key generate rsa modulus 2048` em modo de configuração, depois reconfira. Preserve chave existente se já estiver habilitada. Confira outras linhas VTY presentes na imagem, o estado da SVI e o cabo. Na expansão, substitua hostname/IP pelos da tabela. Em R1, use a interface roteada `E0/0` diretamente, sem SVI. Mantenha as VLANs 10, 20 e 50 ausentes na caixa do ensaio inicial. Use `vlan 901` e `interface Vlan901` com a coluna trânsito nos switches quando montar o lab completo. Nos enlaces de dados, configure `switchport mode trunk` e `switchport trunk allowed vlan 10,20,50,901` nos trunks entre switches. Entre CORE e R1 use só 901 no CORE, `no shutdown` em `E0/1` de R1 e `encapsulation dot1Q 901` e IP/máscara `255.255.255.248` em `E0/1.901`. Configure `interface Loopback0` com `ip address 10.247.255.1 255.255.255.255`. Confira cada ponta no console. O percurso de Loopback e o aceite de R1 exigem ensaio próprio.

**Pin.** Obtenha a chave pública do host pelo console IOS independente com `show crypto key mypubkey rsa`. Identifique a chave RSA usada por SSH em `show ip ssh`, incluindo a variante `.server` se existir. Para IOS que exibe `Key Data` em hexadecimal DER, copie apenas os caracteres hexadecimais, com espaços e quebras de linha, para um arquivo local privado na APP. Na **APP**, na conta do portal:

```sh
umask 077
base="$HOME/.local/share/atlas-cml"
mkdir -p "$base/ios"
id=access-01
ip=172.31.247.3
# Crie o arquivo abaixo em editor local com apenas a Key Data obtida no console.
hex="$base/$id.console.hex"
pub="$base/$id.console.pub"
python3 -c 'import sys; sys.stdout.buffer.write(bytes.fromhex(sys.stdin.read()))' < "$hex" |
  openssl pkey -pubin -inform DER -pubout |
  ssh-keygen -i -m PKCS8 -f /dev/stdin > "$pub"
ssh-keygen -E sha256 -lf "$pub"
candidate="$base/$id.candidato"
ssh-keyscan -T 5 -t rsa "$ip" > "$candidate"
ssh-keygen -E sha256 -lf "$candidate"
```

Compare os fingerprints e confirme a identidade pela console antes de instalar o pin. Ao confirmar que ambos coincidem, use os comandos abaixo. Se divergirem, pare e examine a chave do serviço SSH pelo console. Nenhum valor aprendido pela rede substitui a conferência independente.

```sh
pin="$base/ios/$id.known_hosts"
if [ ! -e "$pin" ]; then
  install -m 600 "$candidate" "$pin"
else
  cmp "$candidate" "$pin"
fi
ssh -o StrictHostKeyChecking=yes -o GlobalKnownHostsFile=/dev/null -o UserKnownHostsFile="$pin" "mlops@$ip"
```

Espere o prompt da caixa esperada. Faça `show version`, `show privilege` e `show vlan brief`. Repita a verificação do pin por caixa. Na UI do Atlas já aberta pelo próximo passo, selecione o nó declarado no inventário, **Editar → Acesso SSH da caixa → Atualizar acesso SSH** e preencha usuário e senha da caixa. O arquivo `<id>.known_hosts` deve estar presente com a chave verificada. O backend salva as referências e credenciais no seu estado privado. Caso declare série, use a observada em `show version`, sem placeholder. O [guia de credenciais](CREDENCIAIS-LAB.md) explica a separação de identidade, pin e segredo.

## 4. Partida do Atlas e formulário clássico

Na **APP**, na raiz do checkout e na conta que criou o venv, execute em terminal interativo:

```sh
test -t 0 && test -t 2
sh lab/cml/iniciar-atlas.sh definir-senha
sh lab/cml/iniciar-atlas.sh servir
```

Se o checkout ainda não contém os scripts do guia, a partida equivalente é:

```sh
umask 077
base="$HOME/.local/share/atlas-cml"
export CAMPUS_STATE_DIR="$base/portal"
export CAMPUS_IOS_STATE_DIR="$base/ios"
mkdir -p "$CAMPUS_STATE_DIR" "$CAMPUS_IOS_STATE_DIR"
"$base/venv/bin/python" -B -m campus.banca --definir-senha
"$base/venv/bin/python" -B -m campus.banca --integrado --porta 5241
```

Use senha própria do portal com pelo menos 12 caracteres, digitada duas vezes sem eco. Ela é distinta da senha SSH. No **Firefox dentro da APP**, abra `http://127.0.0.1:5241/entrar`, expanda **Entrar com a senha da aplicação** e entre. Selecione ACCESS-01 e conclua a matrícula antes da leitura. A opção de visita local deixa operações sob outra rota de autenticação e deve ficar desativada neste procedimento. O broker da conta Windows é outro perfil. Mantenha o servidor CML em loopback. Se precisar usar porta diferente no lab novo, passe `ATLAS_CML_PORT=5261` ao lançador e abra a mesma porta no Firefox.

Para repetir a entrega original na mesma APP, abra outro terminal e, no checkout, execute:

```sh
base="$HOME/.local/share/atlas-cml"
export SWITCH_HOST=172.31.247.3 SWITCH_PORT=22 SWITCH_USERNAME=mlops SWITCH_MGMT_VLAN=99
export SWITCH_KNOWN_HOSTS="$base/ios/access-01.known_hosts"
"$base/venv/bin/python" -B -c 'import getpass, os, runpy; os.environ.pop("SWITCH_SECRET", None); os.environ["SWITCH_PASSWORD"] = getpass.getpass("Senha SSH da caixa: "); runpy.run_module("app", run_name="__main__")'
```

A lista de processos recebe somente o texto do prompt, sem senha. Abra `http://127.0.0.1:5188/` no Firefox da APP. Confirme a porta livre antes de iniciar. O procedimento [clássico em WSL](../README.md#montar-o-cenário-clássico-com-ios) usa outro endereçamento. Para evidências iniciais independentes em ambos os frontends, use caixas distintas ou faça o ensaio seguinte a partir de um baseline conhecido. Uma caixa já configurada produzirá delta vazio.

## 5. Operação e aceite

1. **Bancada → Ler equipamento.** Confirme no Atlas modelo, fonte SSH/Netmiko e hostname. No console IOS da mesma caixa, rode `show version` e `show vlan brief`. Registre o estado inicial com 99 e, se montado, 901, e confirme a ausência de 10/20/50.
2. **Configuração → Gerar prévia.** Preencha 10 `VLAN_DADOS`, 20 `VLAN_VOZ` e 50 `VLAN_SEGURANÇA`. O hostname pode ficar em branco para testar só VLANs. Leia o delta e confira o alvo. Marque a confirmação da prévia e clique **Aplicar prévia**. Em caso de expiração, releia e gere outra prévia. A leitura observada deve corresponder ao console ou identificar divergência. Na trilha clássica, o botão correspondente é **Aplicar e validar**.
3. **Cedilha.** No IOL L2 17.15.1 fc4 ensaiado, solicitação `VLAN_SEGURANÇA` e leitura `VLAN_SEGURANCA` divergiram. Registre os dois valores. Para reproduzir o save daquele ensaio, o operador deve aceitar explicitamente a expectativa ASCII, gerar outra prévia e verificar delta vazio. A grafia exigida pelo PDF continua pendente nessa imagem.
4. **Somente validar, sem escrita.** Troque apenas a expectativa da VLAN 20 por `VLAN_VOZ_TESTE`. Espere `Alterado` e valor observado `VLAN_VOZ`. No console, rode `show vlan id 20` para observar `20 VLAN_VOZ active`. Restaure só a expectativa no formulário.
5. **Hostname e NVRAM.** Gere separadamente uma prévia para `SWITCH-AUTOMATIZADO`, confira a única linha de configuração e aplique. Selecione a opção de salvar após validação positiva ou acione **Salvar configuração (NVRAM)** e confirme `write memory`. Confira tanto o ACK quanto os efeitos pela CLI:

   ```text
   show running-config | include ^hostname
   show startup-config | include ^hostname
   show vlan brief
   show vlan id 20
   show vlan id 50
   ```

   Running e startup devem mostrar `hostname SWITCH-AUTOMATIZADO`. O terceiro comando verifica a tabela ativa e os dois últimos mostram os nomes completos. A base VLAN pode viver em armazenamento próprio. Qualifique a prova de save pelo que o NOS expõe. A reconexão e a releitura da startup são evidências distintas de um Stop/Start.
6. **Backups → Criar backup → Baixar backup.** Selecione a fonte `running-config`. Na APP, compare o recibo da mesma execução com `wc -c < "$arquivo"` e `sha256sum "$arquivo"`, definindo `arquivo` com o caminho exato do download. Faça uma conferência privada de hostname e VLANs, publique só o recorte limpo. Mantenha as cópias em `$base/ios/backups/cisco_ios/` e a pasta Downloads da APP fora do Git. A captura verifica duas leituras independentes IOS. A verificação no Firefox confirma a cópia baixada. A restauração é um ensaio distinto.
7. **Operações → Abrir CLI.** Use `show vlan brief` pela consulta e compare com o console. A consulta tem evidência real. O terminal interativo opcional usa `CAMPUS_TERMINAL_IOS_IDS` para limitar IDs Cisco autorizados e ainda carece de validação em CML com apresentação de prompt, teclas e expiração. A reprodução básica deixa o terminal interativo desativado.

No lab completo, confronte os seis endpoints de dados e verifique o trânsito de `Vlan901` até `10.247.1.4`. Em R1, leia `show ip interface brief` e `show ip route 10.247.255.1`, e teste o retorno pelo trânsito. Para provar alcance da Loopback0 a partir de um nó distante, provisione a rota de ida nesse nó conforme o recurso L3 da imagem e verifique a volta e origem da sonda. Declare o teste só após ver resposta nas duas direções. R1, aplicação em CORE, Stop/Start do switch e restauração não fazem parte da evidência publicada dos dois acessos. Para o teste a frio, use Stop/Start em caixa descartável, confira startup e base VLAN e preserve a opção **Wipe** para um cenário independente de reconstrução. O [plano IPsec](PLANO_VPN_IPSEC.md) e o [ensaio livre](EVIDENCIA-VPN.md) seguem trilhas próprias.

## 6. Falhas de campo

| Sintoma | Primeiro diagnóstico e correção |
| --- | --- |
| Windows abre CML, mas SSH/Atlas do Windows não alcança o nó | Verifique a sessão VPN e o ponto onde o serviço escuta. Neste roteiro, use APP/VNC. A interface NAT atende apenas a saída de dependências. |
| DHCP fica repetindo discover | No Workbench verifique se o NAT está iniciado, o cabo vai até a segunda NIC e ela tem carrier em `ip -br link`. Use `udhcpc -i eth1 -n -q`. Preserve a porta OOB e deixe o controlador/bridge como fornecido pela reserva. |
| Porta 5241 ocupada | Na APP, verifique `ss -ltnp`, ou `netstat -ltn` se o primeiro comando faltar. Se outro serviço usa a porta, escolha outra e use a URL correspondente. No Windows, use o par de portas descrito no [perfil Windows](BANCA-WINDOWS.md). |
| O script termina sem pedir senha ou mostra aviso de TTY | Use o terminal interativo da VNC ou console serial. Rode `tty` e `test -t 0 && test -t 2`. Separe `definir-senha` de `servir`. A configuração day-0 é uma fase de boot. |
| `No such file` em venv, estado ou `known_hosts` | Compare `id -un`, `id -u`, `printf '%s\n' "$HOME"` e `pwd`. O console root usa `/root`. A conta gráfica geralmente usa `/home/cisco`. Use a mesma conta para pip, pin, matrícula, senha e servidor. |
| SSH recusado ou identidade divergente | Confira o cabo e SVI/porta da gerência, a porta 22, `show ip ssh`, o fingerprint conferido no console e, se declarado, o serial. Uma mudança de pin pede confirmação independente. |
| VLAN 50 volta ASCII ou o save falha | Confira o nome inteiro em `show vlan id 50`. Registre pedido e leitura. Trate separadamente divergência em apply, confirmação de `write memory` e releitura startup. |
| Sem `flask`, `ncclient` ou `lxml` | Confira o interpretador `$base/venv/bin/python`. Instale os dois arquivos de dependência na mesma venv. O modo integrado importa o backend Linux mesmo na instalação Cisco-only. Reabra NAT temporário apenas se autorizado. |

Para guardar evidência, siga o [índice e seus limites](evidencias/cml/README.md). A reprodução usa o Workbench, e o guia inclui um day-0 pequeno em texto simples. Um export do CML inclui as configurações dos nós. Mantenha o export da reserva e as cópias de configuração em armazenamento privado. [Extração e conteúdo do export no CML 2.7](https://developer.cisco.com/docs/modeling-labs/2-7/extracting-configurations/)
