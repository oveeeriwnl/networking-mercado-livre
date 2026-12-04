# Campus Cisco da banca no GNS3

O [roteiro mínimo da Parte 1](GNS3-DESAFIO.md) precisa de uma APP Linux e um switch L2. Ele usa o formulário original, com Flask e Netmiko. A página 2 admite switch Cisco real ou simulado e a página 6 indica GNS3 ou Packet Tracer. Este roteiro amplia a bancada para três switches e um roteador Cisco com Loopback0. O próprio GNS3 pode usar um compute local ou remoto. A banca pode executar todos os comandos Bash dentro de uma VM Linux APP conectada ao projeto, independentemente do sistema da estação ou da presença de WSL.

**Situação do Cisco.** Os dois perfis de geração foram exercitados offline com outra sub-rede e interfaces remapeadas. Boot da imagem, portas efetivas, SSH, aplicação e tráfego aguardam teste em uma bancada Cisco licenciada. O procedimento de outro sistema operacional no GNS3 tem [ensaio próprio](GNS3-LINUX.md).

## Escolher template e compute

| Perfil | Switches CORE-01, ACCESS-01, ACCESS-02 | Roteador R1 | Requisito do compute |
|---|---|---|---|
| `iou` | Três instâncias de um template **IOU/IOL L2** | Uma instância de **IOU/IOL L3** | Compute Linux/GNS3 VM com suporte a IOU e licença válida para o binário e runtime usados. GUI 2.x, **Preferences → IOS on UNIX / IOU Devices → New**. Selecione L2 ou L3 segundo o binário. |
| `iosv` | Três instâncias QEMU **Cisco IOSvL2** | Uma instância QEMU **Cisco IOSv** | GNS3 VM/servidor com KVM conforme appliances. **File → Import appliance**. Importe a definição e aponte **Required files** para o disco autorizado correspondente. |

Confirme a autorização de uso **no GNS3**. Templates descrevem o hardware. Forneça a imagem e, quando aplicável, a licença privadamente. Mantenha as imagens distribuídas para CML em seu ambiente licenciado, salvo direito independente aplicável. Como referência de compatibilidade de formato, o registro do GNS3 lista IOSvL2 15.2(6.0.81)E e IOSv 15.9(3)M12, ambos QEMU/KVM. A versão descrita pelo registro ainda precisa passar pelo console da banca. Registre GUI, servidor, compute, template, versão de `show version` e rótulos das interfaces. [Registro IOSvL2](https://github.com/GNS3/gns3-registry/blob/master/appliances/cisco-iosvl2.gns3a) · [Registro IOSv](https://github.com/GNS3/gns3-registry/blob/master/appliances/cisco-iosv.gns3a) · [IOU no GNS3](https://docs.gns3.com/docs/emulators/non-native-iou-for-windows-and-osx/) · [Licenciamento Cisco](https://developer.cisco.com/docs/modeling-labs/vm-images-for-cml-labs/).

## Ligar os nós

No GNS3, crie um projeto vazio. Ligue uma NIC dedicada da APP e as quatro portas de gerência em um Ethernet switch interno. Nenhum cabo desse segmento vai para NAT, rede física ou rede de dados. Para abrir o navegador em outra máquina, use a console gráfica da APP ou a segunda NIC administrativa e o túnel descritos no [guia do desafio](GNS3-DESAFIO.md#2-cabeamento-e-endereços). O NAT do GNS3 não fornece esse caminho de entrada.

```mermaid
flowchart TB
  APP["APP Linux · Flask"] --- MG["Segmento de gerência isolado"]
  MG --- R["R1 · Loopback0"]
  MG --- C["CORE-01"]
  MG --- A["ACCESS-01"]
  MG --- B["ACCESS-02"]
  R ---|"802.1Q 901"| C
  C ---|"Trunk 10,20,50,901"| A
  C ---|"Trunk 10,20,50,901"| B
```

| Enlace | Ponta A | Ponta B | Função |
|---|---|---|---|
| APP ↔ gerência | NIC livre da APP | Ethernet switch interno | Primeiro endereço útil do prefixo privado |
| CORE, ACCESS-01, ACCESS-02, R1 ↔ gerência | Porta de índice 0 de cada perfil | Quatro portas do Ethernet switch | Segundo ao quinto endereço útil, respectivamente. TCP/22 por nó. |
| CORE ↔ ACCESS-01 | Switch, índice 1 | Switch, índice 1 | Trunk |
| CORE ↔ ACCESS-02 | Switch, índice 2 | Switch, índice 1 | Trunk |
| CORE ↔ R1 | Switch, índice 3 | Roteador, índice 1 | VLAN 901 até a subinterface .901 de R1 |

Os índices referem-se à ordem das listas abaixo. Um IOU pode mostrar `Ethernet0/0` e um IOSvL2, `GigabitEthernet0/0`. Confirme pelo console. A gerência usa VLAN 99 e SVI nos switches, porta roteada em R1 e VRF IPv4 `CAMPUS-MGMT` nos quatro. A VLAN 99 fica fora dos trunks. No plano de dados, os IPs de trânsito são 10.247.1.1–4/29 na ordem da tabela. R1 tem Loopback0 10.247.255.1/32. Cada switch usa o trânsito .4 como próximo salto para a loopback. As VLANs 10, 20 e 50 entram pela aplicação.

## Parametrizar e conferir antes de subir

**Bash na APP, raiz do clone.** Confirme as redes livres com a alocação da banca, `ip -br address` e `ip -4 route show table all` no compute e na APP. No Windows participante, use `Get-NetRoute -AddressFamily IPv4`. Escolha uma sub-rede RFC1918 livre de /24 a /29. Reserve também o trânsito e a loopback do diagrama. O preflight GNS3 confere apenas coerência do desenho local.

```bash
export CAMPUS_GNS3_PROFILE=iou CAMPUS_GNS3_MGMT=172.31.247.0/28
export CAMPUS_STATE_DIR="$HOME/.local/state/atlas-gns3-cisco"
# iou gera Ethernet0/0…3 nos switches e Ethernet0/0…1 em R1.
# Para QEMU, use CAMPUS_GNS3_PROFILE=iosv; o padrão vira GigabitEthernet.
# Se o console mostrar outra ordem, informe quatro portas de switch e duas de roteador:
# export CAMPUS_GNS3_SWITCH_PORTS=GigabitEthernet1/0,GigabitEthernet1/1,GigabitEthernet1/2,GigabitEthernet1/3
# export CAMPUS_GNS3_ROUTER_PORTS=GigabitEthernet0/2,GigabitEthernet0/3
export CAMPUS_GNS3_TRUNK=selectable
python3 -B lab/campus/campus.py preflight
python3 -B lab/campus/campus.py check
python3 -B lab/campus/campus.py show
python3 -B lab/campus/campus.py show core-01
```

O preflight imprime nome, perfil, interface e IP:22 de cada nó e o endereço da APP. O `show` sem ID imprime o desenho. Com ID, mostra a configuração com marcador de senha. O modo `selectable` emite `switchport trunk encapsulation dot1q`. Escolha o modo com os nós inicializados na console. Use `fixed` se o console indicar encapsulamento 802.1Q fixo sem esse comando. Antes de gerar credenciais, confira `interface ?`, capacidades da SVI/VRF-lite, `ip vrf ?`, SSH RSA nomeado e VTY em `show line`. Para uma imagem que só suporta a gestão L2 simples use o [roteiro mínimo](GNS3-DESAFIO.md). A aceitação do campus requer as funções L3 e VRF descritas.

**Bash na APP.** Na NIC livre conectada ao segmento, configure o endereço indicado pelo preflight. O exemplo abaixo deriva os IPs da sub-rede escolhida. A APP não precisa de gateway nessa NIC.

```bash
export APP_IF=ens4
read -r APP_CIDR CORE_IP < <(python3 -c 'import ipaddress, os; n=ipaddress.ip_network(os.environ["CAMPUS_GNS3_MGMT"]); print(f"{n[1]}/{n.prefixlen}",n[2])')
ip -br addr
sudo ip link set dev "$APP_IF" up
sudo ip address add "$APP_CIDR" dev "$APP_IF"
ip route get "$CORE_IP"
umask 077
python3 -B lab/campus/campus.py console-inputs
```

Espere rota direta pela NIC da APP, com seu endereço de origem. A última operação gera quatro pares privados `console/<id>.cfg` e `console/<id>.password` em `$CAMPUS_STATE_DIR`. Uma senha aleatória é exclusiva de cada nó. O gerador preserva arquivos já existentes. Use um diretório de estado novo para outro projeto e mantenha as variáveis idênticas para o gerador, inscrição e portal.

## Bootstrap, pin e acesso

1. **Console privada do GNS3 de cada nó.** No novo equipamento dedicado, use `enable`, depois `configure terminal` e aplique somente o arquivo privado correspondente. Confira erros e respostas interativas. A configuração termina com `end`. A versão do IOS pode usar `ip domain name` em vez de `ip domain-name` ou `vrf definition`/address-family e `vrf forwarding` em vez da sintaxe clássica `ip vrf`. Confira a ajuda local. A VTY recebe uma ACL de origem da sub-rede de gestão com `in vrf-also`. Aplique às linhas VTY realmente presentes. Verifique `show ip vrf interfaces`, `show ip route vrf CAMPUS-MGMT`, `show ip interface brief`, `show ip ssh`, `show vlan brief` nos switches e `show interfaces trunk`. Se o IOS recusar uma proteção e não houver equivalente validado, pare a inscrição desse nó. Salve o bootstrap verificado com `copy running-config startup-config`.
2. **No mesmo console físico/lógico de confiança.** Execute `show version`, `show inventory` e `show crypto key mypubkey rsa`. Confira a série do sistema ou o Processor board ID reportado em `show version`. Identifique a chave pública rotulada **CAMPUS-SSH** usada por `ip ssh rsa keypair-name`. A matrícula abaixo pede a série e os dígitos hexadecimais DER de **Key Data** obtidos nesse canal. Digite a série, Enter, cole os dígitos, Enter, Ctrl+D. Uma chave apresentada somente pelo primeiro SSH ainda não comprova a identidade. Sem série verificável para a inscrição, ou com chave/serial divergente, registre a limitação.
3. **Bash na APP.** Matricule apenas os equipamentos conferidos. O cadastro usa um pin próprio por IP e mantém segredo e pin com modo 0600 no diretório 0700. Alterar IP, chave ou equipamento pede nova conferência pela console.

```bash
python3 -B lab/campus/campus.py enroll core-01 --console
python3 -B lab/campus/campus.py enroll access-01 --console
python3 -B lab/campus/campus.py enroll access-02 --console
python3 -B lab/campus/campus.py enroll r1 --console
ssh -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$CAMPUS_STATE_DIR/core-01.known_hosts" "mlops@$CORE_IP"
```

O prompt deve ser da CORE-01. Confira `show privilege` para o nível 15 e saia com `exit`. Timeout pede verificação de rota, cabo, SVI/VRF e ACL de VTY. Uma divergência de pin pede o console do nó correto.

**Bash na APP, raiz do clone.** Use Python 3.11+ e os pacotes do projeto. Se a APP for isolada, provisione os pacotes previamente ou use `pip install --no-index --find-links /caminho/do/wheelhouse -r requirements.txt` em um ambiente da mesma plataforma e versão de Python.

```bash
python3 -m venv "$HOME/.local/share/atlas-gns3-venv"
source "$HOME/.local/share/atlas-gns3-venv/bin/activate"
python -m pip install -r requirements.txt
python -m pip check
export CAMPUS_PORT=5192
python -m campus.app
```

Abra `http://127.0.0.1:5192/` no navegador da APP. No Windows, o encaminhamento da [seção de gerência remota](GNS3-DESAFIO.md#2-cabeamento-e-endereços) abre `http://127.0.0.1:5292/`. O operador confere o código local em `$CAMPUS_STATE_DIR/operator-code` numa segunda console privada. A conta, IP, porta e pin SSH são resolvidos no servidor. O operador escolhe um dos quatro nós cadastrados no inventário.

## Coletar as provas

| Fase | Ação no portal e conferência independente | Evidência a guardar |
|---|---|---|
| Antes | Abra as quatro consoles. Confira hostname, versão e interfaces com `show ip interface brief`. Nos switches execute `show vlan brief`. No Atlas, selecione a mesma caixa e use **Ler**. | Nome do template, fonte, horário, hostname e VLANs observados. Separe o desenho declarado da descoberta real. |
| Aplicação | Use o [formulário original](GNS3-DESAFIO.md#4-aceite-do-formulário-cisco) para o aceite da Parte 1. Na extensão Atlas, confira o delta, aplique explicitamente e releia. Confira `show vlan id 10`, `show vlan id 20`, `show vlan id 50` e hostname. | Nomes completos, incluindo `Ç`; erro literal e leitura se a imagem não aceitar o nome. Repetição, alerta de 20 e retorno à conformidade pelo formulário. |
| Persistência | Salve após o aceite, confira `show startup-config`, `show vtp status` e `dir flash:` (IOU pode oferecer `unix:`). Confirme se os nomes estão na startup ou em base VLAN externa. Após backup e autorização para reiniciar o nó dedicado, reabra com o mesmo disco e repita a leitura. | Presença de `vlan.dat` isoladamente só demonstra o arquivo. Guarde hostname e cada nome observado após boot; confira hash e histórico dos backups privados de running/startup. |
| Trânsito e loopback | Nos três switches, `show interfaces trunk`, `show spanning-tree vlan 901`, `show ip route 10.247.255.1` e `ping 10.247.255.1 source Vlan901`. Em R1, `show interfaces Loopback0`, `show ip route 10.247.1.0` e `ping 10.247.1.2 source Loopback0`. | Primeiro verifique SVI/trunk 901, depois subinterface dot1q, ARP, rota /32 e retorno à origem. Se o parser exigir, use o ping estendido interativo com os mesmos destino e origem. |

Remova de qualquer captura pública configurações integrais, senhas, códigos de operador, licenças, identificadores da máquina e material criptográfico. A [tabela de aceite do campus](../lab/campus/README.md#aceite-de-controle-dados-e-configuração) complementa os testes de ida e volta. Mantenha os arquivos de console e backups completos com o operador.
