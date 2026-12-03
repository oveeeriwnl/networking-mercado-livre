# Dois switches Linux com NETCONF sobre SSH

A aplicação controla dois processos em namespaces de rede e de hostname separados no WSL 2. Cada processo recebe NETCONF exclusivamente pelo subsistema SSH `netconf`, porta 830, e administra uma bridge Linux com filtro de VLAN ativo. A tabela do kernel determina se os quadros são encaminhados. A demonstração, incluindo a sonda de isolamento, está em [EVIDENCIAS.md](EVIDENCIAS.md).

```text
                               bridge de gerência mlnc-m
                WSL .1/29 ───────┬───────────────────────┐
                          mgmt0 .2/29              mgmt0 .3/29
mlnc-a:eth1 ─── swp1 [mlnc-s1:br0] swp2 ═══ swp2 [mlnc-s2:br0] swp1 ─── mlnc-b:eth1
198.18.69.1/30            acesso 20       tronco 10,20,50             acesso 20   198.18.69.2/30
```

A rede de gerência é `198.18.68.0/29`. O enlace de dados usa `198.18.69.0/30`. No primeiro boot as duas portas estão habilitadas em VLAN 1. O desenho descreve o estado final da demonstração. Ambos os switches e hosts de dados têm nomes prefixados `mlnc-`. Nenhuma porta da topologia é conectada à rede de dados Juniper.

## Inventário e escolha do agente

No Windows 11 Pro conectado, a distribuição `JuniperLab` mostrou Ubuntu 24.04.4, kernel WSL2 6.18.33.2 e iproute2/bridge 6.1.0. O daemon Docker local continha Containerlab 0.79.0, Alpine, Python, cJunosEvolved 25.2R1.8-EVO, hosts do lab Juniper e as duas imagens Linux do ensaio IPsec. A busca por nomes em `/opt`, `/root`, `/home`, `/srv`, imagens libvirt e até quatro níveis das pastas Windows Downloads/Documents/Desktop encontrou o arquivo cJunosEvolved. As consultas não encontraram IOSvL2, IOL L2, vJunos-switch, SONiC nem refplat nos locais consultados. O artefato cJunosEvolved foi tratado como candidato separado para um perfil de fabricante. A disponibilidade local e as condições de uso são verificações independentes. [Licenciamento Cisco CML](https://developer.cisco.com/docs/modeling-labs/vm-images-for-cml-labs/), [Juniper para laboratórios virtuais](https://www.juniper.net/us/en/dm/vjunos-labs.html).

O índice Ubuntu Noble oferecia `netconfd` do Yuma123 2.13-2.1build2, `sysrepo` 2.0.53-6.1build2 e módulos SIL para `ietf-interfaces` e `ietf-system`. O inventário não encontrou servidor Netopeer2, OpenSSH Server ou netconfd instalado, nem módulo da bridge/VLAN do desafio naquele catálogo. Instalar um agente YANG genérico ainda exigiria instrumentar o modelo para alterar as portas e ler o encaminhamento. Esta implementação usa Paramiko, namespaces, netlink via iproute2 e um modelo local para oferecer essas operações diretamente. O consumidor do painel usa ncclient. [Servidor Yuma123 no Ubuntu Noble](https://manpages.ubuntu.com/manpages/noble/man1/netconfd.1.html), [CLI bridge](https://man7.org/linux/man-pages/man8/bridge.8.html).

## Executar a partir do clone

**PowerShell, na raiz da branch NETCONF.** Abra o Bash da distribuição conectada no diretório atual.

```powershell
wsl.exe -d JuniperLab -u root --cd "$($PWD.Path)"
```

**Bash do WSL.** Requer Python 3, pip/venv, `ip`, `bridge`, `unshare`, openssh-client e Docker local para checar conflitos. O comando `tcpdump` é utilizado na prova de tráfego. O servidor usa a mesma venv do painel. Mantenha a janela do WSL aberta enquanto estiver usando o laboratório.

```bash
umask 077
VENV="$HOME/.local/share/ml-netconf/venv"
if [ ! -x "$VENV/bin/python" ]; then python3 -m venv "$VENV"; fi
if "$VENV/bin/python" -m pip --version >/dev/null 2>&1; then
  "$VENV/bin/python" -m pip install -r noc/requirements.txt
else
  "$HOME/.local/share/networking-mercado-livre/venv/bin/python" -m pip --python "$VENV/bin/python" install -r noc/requirements.txt
fi
"$VENV/bin/python" -B lab/netconf/lab.py preflight
"$VENV/bin/python" -B lab/netconf/lab.py up
"$VENV/bin/python" -B lab/netconf/lab.py status
```

Em um WSL limpo, a primeira criação de venv requer o pacote da distribuição que fornece venv/ensurepip. No computador inventariado, a venv do painel não contém seu próprio pip e o segundo ramo usa o instalador já presente na venv da trilha anterior. Ambas as formas instalam as dependências do painel apenas na venv selecionada.

O preflight lê as tabelas de rotas do Windows e do WSL e os pools das redes Docker, procura colisões de nomes das interfaces/namespaces e verifica escuta em 830 no WSL. `up` repete esse exame sob trava, cria os quatro namespaces, as veth e duas bridges com `vlan_filtering=1` e inicia processos em namespaces UTS exclusivos. O usuário NETCONF é `mlops`. O cliente usa chave RSA e o bootstrap gera uma chave de host ECDSA P-256 distinta para cada switch. A instância espera `LISTEN ... 198.18.68.2:830` e `LISTEN ... 198.18.68.3:830`. Se um listener faltar, consulte o `agent.log` privado do nó, os endereços de gerência e a instalação da venv.

O diretório Linux privado `$HOME/.local/state/ml-netconf` contém `targets.json` (0600), `known_hosts`, chave do cliente, chave de host e `startup.json` por dispositivo. O pin público vem diretamente da chave criada pelo bootstrap no host local. O cliente confere o pin antes da autenticação. O manifesto declara a ligação recíproca de swp2 em seus campos `peers`. Os identificadores `ML-LNX-001` e `ML-LNX-002` são IDs virtuais atribuídos pelo bootstrap e devolvidos em `get`. Evite mostrar chaves, conteúdo dos backups e arquivos privados em demonstrações. O perfil Junos usa seu próprio arquivo privado e seu próprio ciclo de vida.

**Bash do WSL, na mesma pasta.** Para conferir a CLI Linux e as chaves públicas, execute:

```bash
ip netns list
ip -n mlnc-s1 -br link
ip netns exec mlnc-s1 bridge vlan show
ip netns exec mlnc-s2 bridge vlan show
ip -n mlnc-s1 -j -d link show type vlan
ssh-keygen -lf "$HOME/.local/state/ml-netconf/s1/host-ecdsa.pub"
ssh-keygen -lf "$HOME/.local/state/ml-netconf/s2/host-ecdsa.pub"
```

## Modelo, RPCs e persistência

O contrato YANG está em [ml-linux-switch.yang](ml-linux-switch.yang), revisão 2026-12-03 e namespace `urn:ml:linux-switch`. `get-config` no running consulta hostname do namespace UTS, nomes das VLANs nos aliases de interfaces VLAN `mlv<ID>`, associação da bridge e estado administrativo das portas no kernel. As interfaces `mlv<ID>` identificam as VLANs e não recebem IP. As folhas operacionais de `get` vêm de `ip -s -d -j link` e do mapa local de namespaces. Nome de VLAN, descrição e hostname são validados antes de qualquer comando. Os executáveis recebem listas de argumentos, com alvos restritos a interfaces próprias.

O servidor implementa o recorte NETCONF 1.0 sobre SSH usado pela aplicação. Negocia framing `]]>]]>`, writable-running, startup e rollback-on-error. Os RPCs utilizados são `get`, `get-config`, `edit-config`, `lock`, `unlock`, `copy-config` e `close-session`. A filtragem de leitura aceita subárvores do modelo. `edit-config` edita a estrutura pretendida em memória, valida-a, aplica o delta ao kernel e reconfere o estado. Uma falha durante a aplicação desencadeia compensação local e nova leitura. O resultado distingue falha compensada e falha da própria compensação. `copy-config` de running para startup grava JSON via arquivo temporário, fsync e rename. Na próxima criação da instância o agente reaplica o startup ao kernel. Travas e sessões são voláteis. O servidor não anuncia `:candidate`, `:validate`, `:confirmed-commit`, `:xpath` nem `base:1.1`. A implementação serve a este lab e não passou por certificação geral de conformidade NETCONF. [RFC 6241](https://www.rfc-editor.org/rfc/rfc6241), [RFC 6242](https://www.rfc-editor.org/rfc/rfc6242).

No painel, crie VLANs 10, 20 e 50 com os nomes do desafio em cada alvo. Atribua `swp2` a trunk com 10,20,50 e `swp1` a access VLAN 20. Examine a prévia de cada mudança e confirme o resultado da releitura e do startup. Acesse a visão operacional das interfaces para comparar os dois lados do tronco.

Cada leitura de swp2 informa o nome e o ifindex locais e o índice/nome de namespace do peer recuperados por netlink. Valide as duas leituras em sentidos opostos contra o vínculo declarado. O valor de ifindex é local a um namespace e pode ser igual nos dois lados ou mudar após reinstanciar as veth. A telemetria do peer de swp1 vem da perspectiva do switch. Para confirmar o outro lado, consulte `ip -n mlnc-a -j link show eth1` ou `ip -n mlnc-b -j link show eth1` no host. O painel não fala NETCONF com esses hosts. A relação deriva do par veth. Não há descoberta LLDP neste cenário.

## Caminho do quadro e estado físico simulado

**Bash do WSL.**

```bash
ip netns exec mlnc-a ping -q -c 3 198.18.69.2
ip netns exec mlnc-b ping -q -c 3 198.18.69.1
ip netns exec mlnc-s1 bridge fdb show br br0
ip netns exec mlnc-s2 bridge fdb show br br0
ip -n mlnc-s1 -s link show dev swp2
ip -n mlnc-s2 -s link show dev swp2
```

Para observar os quadros, use em outro Bash `timeout 10 ip netns exec mlnc-s1 tcpdump -p -ni swp2 -e -c 4 'vlan 20 and icmp'` enquanto o ping estiver ativo. Espere ARP/MAC aprendidos na VLAN 20, tag 802.1Q no trunk e resposta do outro host. Com falha de ARP, confira as associações PVID/untagged nas duas portas de acesso, presença da VLAN 20 nos dois lados do trunk e estado operacional. O ping de dados utiliza as interfaces dos hosts e não passa pelo SSH nem pela bridge de gerência.

No ensaio de perda de portadora, somente o peer de host muda e o estado administrativo do switch permanece ativo. No Bash execute `ip -n mlnc-b link set eth1 down`, consulte `s2/swp1` no painel e restaure com `ip -n mlnc-b link set eth1 up`. Compare com desligar administrativamente a própria swp1 usando prévia e confirmação no painel e depois reativá-la. Use o primeiro caso para demonstrar admin habilitado com oper down e o segundo para demonstrar admin desabilitado. Valores desconhecidos ou dormentes só devem aparecer se o kernel devolver esses estados ou se a leitura estiver indisponível.

## Parar e retomar

**Bash do WSL.** Encerre as sondas de longa duração do próprio lab. Caso tenha subido também o perfil Junos com relay em `198.18.68.1:1830`, encerre esse relay pelo procedimento do perfil antes de desmontar a bridge compartilhada de gerência.

```bash
VENV="$HOME/.local/share/ml-netconf/venv"
"$VENV/bin/python" -B lab/netconf/lab.py down
"$VENV/bin/python" -B lab/netconf/lab.py status
"$VENV/bin/python" -B lab/netconf/lab.py up
```

A parada confere inodes dos namespaces, PID/argumentos e namespace dos agentes, atributos da bridge e participantes antes de terminar os processos. Aguarda encerramento/zumbi com prazo e preserva o registro para diagnóstico se houver proprietário ou processo inesperado. A remoção de recursos é restrita aos nomes e IDs desta instância. Chaves, inventário e startup permanecem privados. Se o WSL tiver reiniciado, o bootstrap arquiva o registro privado de um boot anterior e repete as verificações de colisão antes de criar recursos. Se houver estado parcial ou de terceiros no mesmo boot, examine `resources.json`, `ip netns list` e `ip -d link` em privado. A detecção de boot antigo foi testada com metadados controlados. A demonstração preservou o WSL e os outros serviços.

Para executar as quatro regressões, use um namespace efêmero separado, com hostname e rede isolados. O caso de timeout injeta uma falha entre a criação da VLAN no kernel e a atribuição de seu nome e confere a compensação e o startup.

```bash
unshare --net --uts --fork "$HOME/.local/share/ml-netconf/venv/bin/python" -B lab/netconf/test_lab.py -v
```
