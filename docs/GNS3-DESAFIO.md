# Reproduzir o desafio Cisco no GNS3

Este roteiro se destina à banca que já dispõe de GNS3 e de uma imagem Cisco L2 licenciada para esse uso. A Parte 1 usa o formulário original, `app.py` e Netmiko sobre SSH. A p. 2 admite switch Cisco real ou simulado. A p. 6 pede GNS3 ou Packet Tracer. O procedimento GNS3 está documentado. A importação do appliance, a sessão com IOS e a execução do roteiro no GNS3 aguardam verificação pela banca. O [ensaio com CLI simulada](EVIDENCIAS.md) e o [campus ampliado com três switches e R1](GNS3.md) têm roteiros próprios. No mínimo, um Cisco L2 autorizado e uma APP Linux no mesmo enlace bastam para o formulário.

## 1. Escolher o appliance e criar o projeto

Use um projeto vazio, servidores de computação e VMs de laboratório da banca. Confirme a autorização para a **imagem, versão e ambiente de execução**. A Cisco limita as imagens distribuídas com CML ao uso no CML, salvo licença própria que permita outro uso. A banca fornece imagem e licença privadamente. O arquivo de template do GNS3 descreve o hardware virtual. [Licenciamento das imagens Cisco](https://developer.cisco.com/docs/modeling-labs/vm-images-for-cml-labs/) · [Arquitetura cliente e servidor do GNS3](https://docs.gns3.com/docs).

1. **GUI GNS3 2.x, IOL L2.** Em **Edit → Preferences → IOS on UNIX**, selecione a licença válida quando exigida pela imagem. Em **IOU Devices → New**, escolha a GNS3 VM ou servidor Linux autorizado, dê um nome ao template, marque **L2 image** e selecione o binário compatível fornecido pela banca. Finalize. Confira uma interface Ethernet para a gerência. Reserve duas adicionais se for demonstrar tráfego entre VPCS. [Procedimento oficial para IOU/IOL](https://docs.gns3.com/docs/emulators/non-native-iou-for-windows-and-osx).
2. **GUI GNS3 2.x, alternativa IOSvL2.** Obtenha o template oficial Cisco IOSvL2. Em **File → Import appliance**, selecione o arquivo `.gns3a`, escolha o servidor QEMU da GNS3 VM ou servidor Linux remoto e o binário QEMU proposto. Em **Required files**, selecione a versão correspondente ao seu disco autorizado e use **Import** para localizar o arquivo. O assistente deve reconhecer a imagem antes de finalizar. Confira KVM e o formato do disco quando a inicialização falhar. [Importação oficial do IOSvL2](https://docs.gns3.com/docs/using-gns3/beginners/install-from-marketplace) · [Funções L2 e SVI do IOSvL2](https://developer.cisco.com/docs/modeling-labs/iosvl2/).
3. Crie o projeto **ML-Candidato-GNS3**, arraste um switch do template, um nó Linux com terminal e navegador (a máquina **APP**). Para o teste adicional de tráfego, acrescente dois VPCS. A APP e o switch podem ser ligados diretamente no ensaio mínimo. O Ethernet switch embutido pode concentrar a gerência entre os nós. O alvo do Netmiko é o nó que executa o IOS. Ligue os cabos com os nós parados. Inicie os nós e abra as consoles. Registre versões do GNS3 GUI/servidor, template, nome da imagem, origem autorizada, `show version` e nomes de interfaces. Guarde detalhes da licença privadamente.

## 2. Cabeamento e endereços

```mermaid
flowchart LR
  APP["Linux APP · Flask na porta local 5188"] --- MG["Ethernet switch · segmento de gerência"]
  MG ---|"porta 0/0 · access 99"| IOS["Cisco L2 · SVI 99 · 10.253.77.3"]
  IOS ---|"porta 0/1 · access 20 após o aceite"| A["VPCS A · 10.253.78.2"]
  IOS ---|"porta 0/2 · access 20 após o aceite"| B["VPCS B · 10.253.78.3"]
```

| Enlace | Ponta A de exemplo | Ponta B de exemplo | Camada 3 |
|---|---|---|---|
| APP → segmento de gerência | Linux APP `ens4` | Ethernet switch porta 0, access VLAN 1 interna | APP `10.253.77.2/28`, sem gateway nesse enlace |
| Cisco → mesmo segmento | IOL `Ethernet0/0` ou IOSvL2 `GigabitEthernet0/0`, access 99 | Ethernet switch porta 1, access VLAN 1 interna | SVI `Vlan99` em `10.253.77.3/28`, SSH 22 |
| Alvo opcional NETCONF → mesmo segmento | Interface de gerência do alvo, TCP 830 | Ethernet switch porta 2, access VLAN 1 interna | Exemplo `10.253.77.4/28`, configurado no alvo |
| Host A → Cisco | VPCS A `e0` | IOL `Ethernet0/1` ou IOSvL2 `GigabitEthernet0/1` | `10.253.78.2/28`, sem gateway |
| Host B → Cisco | VPCS B `e0` | IOL `Ethernet0/2` ou IOSvL2 `GigabitEthernet0/2` | `10.253.78.3/28`, sem gateway |

O aceite do formulário requer apenas APP ↔ Cisco e a SVI. Host A, host B e o alvo NETCONF atendem a ensaios separados. Os quadros de gerência chegam sem tag à porta Cisco e entram na VLAN 99. Os números na tabela são referências do template. Confronte os rótulos de cabo da GUI com `show interfaces status` e `show ip interface brief` no IOS. Mantenha a porta de gerência fora da VLAN de teste.

**Verificação de colisão, antes de endereçar.** Em cada Linux que participará da gerência, execute `ip -br addr`, `ip -4 route show table all` e `ip route get 10.253.77.3`. Confira também o compute/hipervisor e a APP. No Windows da banca use `Get-NetIPAddress -AddressFamily IPv4` e `Get-NetRoute -AddressFamily IPv4`. Confirme com a alocação dos laboratórios que os dois /28 de exemplo estão livres nesse domínio de roteamento, inclusive de rotas mais abrangentes de VPN. Havendo sobreposição, escolha dois prefixos privados livres e ajuste SVI, IPs, variáveis, manifesto e chave por destino. A topologia padrão funciona inteiramente no servidor GNS3, com a rede de gerência isolada de NAT e da LAN física.

**Linux APP, console.** Use a interface dedicada exibida por `ip -br link`. O exemplo considera `ens4` livre e sem endereço. Prepare antes o clone dessa branch, Python 3.11+, pacote `venv`, OpenSSH, OpenSSL e as dependências Python na VM. Um clone ou wheelhouse pode entrar por mídia privada ou pela administração da VM.

```bash
export APP_IF=ens4 APP_CIDR=10.253.77.2/28 SWITCH_CIDR=10.253.77.3/28
export SWITCH_HOST="${SWITCH_CIDR%/*}" SWITCH_PORT=22 SWITCH_USERNAME=mlops SWITCH_MGMT_VLAN=99
export FORM_PORT=5188 GNS3_PROFILE=iou MGMT_PORT=Ethernet0/0
# Para IOSvL2: export GNS3_PROFILE=iosv MGMT_PORT=GigabitEthernet0/0
ip -br addr
sudo ip link set dev "$APP_IF" up
sudo ip address add "$APP_CIDR" dev "$APP_IF"
ip route get "$SWITCH_HOST"
```

Os comandos adotam TCP 22 no IOS e 5188 no loopback da APP como exemplos. Se a gerência SSH já estiver disponível em outra porta do seu projeto, defina `SWITCH_PORT` com a porta comprovada. Escolha `FORM_PORT` livre na APP.

Espere `dev ens4 src 10.253.77.2`. Se aparecer gateway externo, revise o cabeamento e a escolha da interface. Estes comandos configuram a sessão do Linux. Para reutilizar após boot, grave o endereço apenas no perfil da NIC dedicada da VM.

**Navegador local ou remoto.** O caminho mais curto é abrir o navegador do nó APP pela console gráfica da GUI, inclusive quando a GNS3 VM está em outro computador. Se a banca usar navegador Windows, acrescente uma segunda NIC à APP e ligue-a a um nó Cloud no **mesmo compute**, associado a um adaptador host-only dedicado. Exemplo de enlace administrativo livre: Windows `10.253.79.1/30`, segunda NIC de APP `10.253.79.2/30`, sem gateway nesse enlace. Mantenha o encaminhamento IPv4 da APP desligado. Com SSH da APP já provisionado e chave pública de host conferida pelo console, use, no PowerShell:

```powershell
ssh -o StrictHostKeyChecking=yes -N -o ExitOnForwardFailure=yes -L 127.0.0.1:5188:127.0.0.1:5188 -L 127.0.0.1:5292:127.0.0.1:5192 operador@10.253.79.2
```

Em servidor remoto, o adaptador host-only existe **no servidor remoto**. Se o Windows só alcançar o servidor por SSH, use a conta autorizada desse servidor como salto, por exemplo `ssh -J operador@servidor-gns3 -o StrictHostKeyChecking=yes -N -o ExitOnForwardFailure=yes -L 127.0.0.1:5188:127.0.0.1:5188 -L 127.0.0.1:5292:127.0.0.1:5192 operador@10.253.79.2`. Nesse caso o servidor remoto tem `10.253.79.1/30` na rede administrativa e precisa alcançar diretamente a APP. Confira as chaves dos dois hosts previamente. O nó NAT do GNS3 fornece saída dos nós para a Internet. Por padrão, a LAN do avaliador não consegue iniciar conexões diretas aos nós por esse caminho. O enlace host-only e o túnel SSH acima fornecem o acesso de entrada. [Comportamento do nó NAT](https://docs.gns3.com/docs/using-gns3/advanced/the-nat-node).

O túnel termina no loopback da VM APP. A APP abre SSH para `10.253.77.3` pelo primeiro enlace. A porta de console/API do GNS3 atende a GUI e dispensa qualquer alteração. O segundo encaminhamento do exemplo leva `127.0.0.1:5292` no Windows ao painel opcional em `127.0.0.1:5192` na APP. [Nó Cloud e interfaces do compute](https://docs.gns3.com/docs-3.1-en/web-ui/template-preferences-builtin).

## 3. Bootstrap da gerência e chave de host

**Console do Cisco no GNS3.** Em um nó novo e dedicado, entre em `enable`. Confira a porta de cabo e `show line`. Crie a conta local `mlops` com privilégio 15 usando a sintaxe suportada, por exemplo `username mlops privilege 15 secret <senha-local>` em `configure terminal`. Informe o segredo apenas na console privada. Em seguida execute `end`. Evite gravar esse trecho em capturas ou histórico público.

**Bash da APP, na raiz do clone.** Na mesma sessão que definiu os endereços na seção 2, gere o [bootstrap de gerência](../lab/gns3/bootstrap.cfg.in) para o perfil, porta e endereço reais. Este comando escreve na tela. A conta e a senha ficam na console privada.

```bash
python3 -B lab/campus/gns3.py --profile "$GNS3_PROFILE" --interface "$MGMT_PORT" --mgmt "$SWITCH_CIDR"
```

Confira a interface, o endereço IPv4 e a máscara da SVI no texto gerado. Pela console, aplique no nó novo. O template cria a SVI de gerência 99, define VTP transparente e habilita SSHv2. As VLANs 10, 20 e 50 ficam para o formulário. Em IOS clássico que aceite a grafia `ip domain-name ml.lab`, use-a se o parser rejeitar `ip domain name ml.lab`. Caso o nó ofereça as VTY 5–15, aplique nelas o mesmo `login local` e `transport input ssh`. Confira identidade e estado antes de salvar a configuração inicial pelo console:

```text
show ip interface brief
show interfaces status
show vtp status
show ip ssh
show crypto key mypubkey rsa
show vlan brief
show running-config | include ^hostname
copy running-config startup-config
```

Espere `SW-BOOT`, `Vlan99` up/up, VLAN 99 na porta de gerência, VTP transparente, SSHv2 e chave RSA pública rotulada `ML-HOST`. Se a SVI não subir, confirme que a VLAN existe e que ao menos uma porta nessa VLAN está ativa e em encaminhamento. Se alguma linha de SSH/chave for rejeitada, consulte a ajuda dessa versão, identifique a chave realmente usada pelo SSH e confira-a no console antes de abrir acesso. Preserve estados iniciais diferentes ao coletar o antes.

**Bash no nó APP.** Cole somente os dígitos hexadecimais públicos de **Key Data** de `ML-HOST`, obtidos pela console GNS3. A conversão abaixo espera chave RSA em DER SubjectPublicKeyInfo. Com outro formato, exporte a chave pública do console em OpenSSH e confira a impressão digital pelo canal de console. Cada pin pertence ao destino e à porta correspondentes.

```bash
export GNS3_PRIVATE="$HOME/.local/state/ml-gns3"
umask 077
install -d -m 700 "$GNS3_PRIVATE"
(
  set -euo pipefail
  temp_dir=$(mktemp -d "$GNS3_PRIVATE/pin.XXXXXXXX")
  read -r -p 'Cole Key Data como uma linha hexadecimal com ou sem espaços: ' key_hex
  printf '%s' "$key_hex" | python3 -c 'import sys; sys.stdout.buffer.write(bytes.fromhex(sys.stdin.read()))' > "$temp_dir/pub.der"
  openssl pkey -pubin -inform DER -in "$temp_dir/pub.der" -pubout -out "$temp_dir/pub.pem"
  ssh-keygen -i -m PKCS8 -f "$temp_dir/pub.pem" > "$temp_dir/key.pub"
  endpoint=$SWITCH_HOST
  if [[ "$SWITCH_PORT" != 22 ]]; then endpoint="[$SWITCH_HOST]:$SWITCH_PORT"; fi
  awk -v endpoint="$endpoint" 'NR==1 && $1=="ssh-rsa" && NF>=2 {print endpoint, $1, $2; ok=1} END {exit !ok}' "$temp_dir/key.pub" > "$temp_dir/pin"
  ssh-keygen -lf "$temp_dir/pin"
  if [ -e "$GNS3_PRIVATE/known_hosts" ]; then
    cmp "$GNS3_PRIVATE/known_hosts" "$temp_dir/pin"
  else
    ln "$temp_dir/pin" "$GNS3_PRIVATE/known_hosts"
  fi
)
```

Um erro na conversão ou no `cmp` pede nova conferência no console antes de prosseguir. Use TCP e SSH estrito para testar o caminho até o IOS:

```bash
ip route get "$SWITCH_HOST"
ping -c 2 -W 2 "$SWITCH_HOST"
ssh -p "$SWITCH_PORT" -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$GNS3_PRIVATE/known_hosts" "$SWITCH_USERNAME@$SWITCH_HOST"
```

Espere o prompt do switch e confira `show privilege` e `show version`. Saia com `exit`. Em caso de timeout confira `ip neigh show dev ens4`, SVI, VLAN de acesso e VTY. Em divergência de chave, compare a chave efetivamente selecionada pelo SSH com a do console.

## 4. Aceite do formulário Cisco

**Bash na raiz do clone, nó APP.** Com as ferramentas e dependências acessíveis à VM, execute:

```bash
python3 -m venv "$HOME/.local/share/ml-gns3-venv"
source "$HOME/.local/share/ml-gns3-venv/bin/activate"
python -m pip install -r requirements.txt
python -m pip check
: "${SWITCH_HOST:?Informe a gerência do switch}" "${SWITCH_PORT:?Informe a porta SSH}" "${FORM_PORT:?Escolha a porta do formulário}"
export SWITCH_KNOWN_HOSTS="$GNS3_PRIVATE/known_hosts"
read -rs -p 'Senha de mlops: ' SWITCH_PASSWORD && printf '\n'
export SWITCH_PASSWORD
unset SWITCH_SECRET
python -m flask --app app:create_app run --host 127.0.0.1 --port "$FORM_PORT" --no-reload
```

Com as portas de exemplo, abra `http://127.0.0.1:5188/` no navegador da APP ou no Windows com o túnel acima. Ao escolher outra porta na APP, use-a no destino do `-L` e na URL de diagnóstico da APP. Se a porta estiver ocupada somente no Windows, mude o primeiro número do `-L` e a URL no Windows. Espere o formulário do hostname e das três VLANs. Se o navegador falhar, teste `curl -fsS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:5188/` na APP (esperado 200). Se funcionar na APP, confira o destino do túnel e a porta do Windows.

- [ ] **Antes.** No console IOS registre `show running-config | include ^hostname`, `show vlan brief` e `show version` sanitizado. No navegador, confirme os defaults `SWITCH-AUTOMATIZADO`, `10 VLAN_DADOS`, `20 VLAN_VOZ` e `50 VLAN_SEGURANÇA`. Selecione **Somente validar**. O esperado é divergência em um nó recém-preparado.
- [ ] **Aplicação.** Clique **Aplicar e validar**. Guarde a tabela com anterior, esperado e observado; registre separadamente rejeição de comando, aplicação parcial ou comparações divergentes. Pela CLI confira o hostname e `show vlan id 10`, `show vlan id 20` e `show vlan id 50`. Transcreva o valor completo recebido para 50, inclusive `Ç`. Em erro, registre versão, comando, mensagem e texto lido. Uma divergência mantém o aceite pendente, mesmo quando o IOS tiver criado parte das VLANs. A substituição por `C` muda o critério de aceite.
- [ ] **Persistência.** Após validação positiva, confira `show startup-config | include ^hostname`, `show startup-config | section ^vlan` e `dir flash:`. Se startup omitir as VLANs, a presença de `vlan.dat` sozinha não prova os nomes. Com backup conferido e autorização para reiniciar o nó dedicado, use o mesmo disco/NVRAM e repita a leitura após boot. Registre o que foi comprovado.
- [ ] **Backup.** Use o bloco de conferência da seção **Backup e recuperação** do README, no Linux APP. Confira horário, hostname observado, modo 0600, nome do arquivo, existência do hostname na configuração e mapa das três VLANs. A configuração integral fica no diretório privado do operador. [Conferência e recuperação](../README.md#backup-e-recuperação).
- [ ] **Idempotência e alerta.** Reaplique a mesma solicitação. Espere delta vazio. Mude apenas o valor esperado de 20 para `VLAN_VOZ_TESTE`, escolha **Somente validar** e confronte com `show vlan id 20`. O alerta deve distinguir esperado `VLAN_VOZ_TESTE` e observado `VLAN_VOZ`. Restaure apenas o campo do formulário para `VLAN_VOZ` e consulte novamente. Esse teste só fecha com quatro itens relidos conformes.
- [ ] **Dados, após o aceite do formulário.** No console Cisco, em `configure terminal`, aplique individualmente em cada uma das duas interfaces de teste `switchport`, `switchport mode access`, `switchport access vlan 20` e `no shutdown`. Use `exit` entre interfaces e `end` ao final. Em VPCS A: `ip 10.253.78.2/28`; em B: `ip 10.253.78.3/28`. De A use `ping 10.253.78.3 -c 3`; em B, `ping 10.253.78.2 -c 3`. Confira `show vlan id 20`, `show mac address-table dynamic vlan 20` e `show spanning-tree vlan 20`. A entrega unicast após ARP deve associar as duas MACs às portas da VLAN 20. Verifique IP/máscara do host, PVID, STP e MAC aprendida na primeira porta em que a observação diferir.

## 5. Painel NETCONF opcional em outro alvo

O painel se conecta ao IP da gerência a partir do Linux APP e lê um manifesto local. O IOL-L2 documentado pela Cisco para CML 2.11 não oferece NETCONF/RESTCONF. A Cisco também documenta que uma interrupção do enlace pelo emulador pode suspender a passagem de quadros enquanto o IOL-L2 ainda informa UP. Registre separadamente o estado administrativo de `show interfaces`/`shutdown`, o estado operacional reportado por cada ponta e a passagem de tráfego medida. Em outra imagem, confirme suporte para a **versão efetiva**. O procedimento depende do subsistema SSH NETCONF habilitado no alvo e de uma conta com autenticação por chave e permissões de leitura/configuração previstas. [Limites do IOL-L2](https://developer.cisco.com/docs/modeling-labs/iol-l2/) · [Transporte SSH do NETCONF](https://www.rfc-editor.org/rfc/rfc6242.html).

**Exemplo Linux fora do Containerlab.** Use o alvo adicional `10.253.77.4:830` no segmento do diagrama. Pelo console confiável desse alvo, obtenha a chave de host OpenSSH completa que o subsistema apresenta, por exemplo o conteúdo da chave pública do servidor SSH que atende a porta 830. Para o host NETCONF, prefira `ecdsa-sha2-nistp256` (como o agente Linux deste laboratório) ou `ssh-ed25519` com suporte nas duas pontas. A seção 3 usa RSA no IOS para o formulário SSH/Netmiko e tem um arquivo de pin próprio. Guarde as duas colunas `tipo base64` em `$GNS3_PRIVATE/netconf-host.pub`. A chave privada **do cliente**, para a conta provisionada no alvo, deve estar em `$GNS3_PRIVATE/operador.key` com modo 0600. Guarde-a fora do Git. Em Bash na APP:

```bash
umask 077
export GNS3_PRIVATE="$HOME/.local/state/ml-gns3"
export NOC_MGMT_CIDR=10.253.77.0/28
export NOC_STATE_DIR="$GNS3_PRIVATE/noc"
export NOC_MANIFEST="$GNS3_PRIVATE/manifesto.json"
export NOC_PORT=5192
install -d -m 700 "$NOC_STATE_DIR"
chmod 600 "$GNS3_PRIVATE/operador.key"
read -r -p 'Serial lógico da instância conforme o inventário privado: ' NOC_DECLARED_SERIAL
export NOC_DECLARED_SERIAL
python3 - <<'PY'
import json, os
from pathlib import Path
pasta = Path(os.environ["GNS3_PRIVATE"])
tipo, dados, *_ = (pasta / "netconf-host.pub").read_text().split()
alvo = {"profile": "ml-linux-switch", "name": "SW-NETCONF-GNS3", "ip": "10.253.77.4", "port": 830,
        "username": "mlops", "key_path": str(pasta / "operador.key"),
        "hostkey": f"{tipo} {dados}", "serial": os.environ["NOC_DECLARED_SERIAL"]}
with Path(os.environ["NOC_MANIFEST"]).open("x", encoding="utf-8") as f:
    json.dump([alvo], f)
with (pasta / "netconf_known_hosts").open("x", encoding="utf-8") as f:
    print(f"[10.253.77.4]:830 {tipo} {dados}", file=f)
PY
ssh-keygen -lf "$GNS3_PRIVATE/netconf_known_hosts"
ssh -T -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$GNS3_PRIVATE/netconf_known_hosts" -p 830 -i "$GNS3_PRIVATE/operador.key" -s mlops@10.253.77.4 netconf
```

Registre o `<hello>` do servidor, os URIs de modelos e capacidades anunciados. Encerre essa sondagem pelo terminal. O número de série lógico de uma instância de software identifica o endpoint apenas no contexto do lab. Quando o equipamento não fornecer prova do serial de hardware, registre-o como não comprovado. Valide a identidade da instância e a chave de host por canais independentes.

**Bash no nó APP, raiz do clone.** Instale as dependências da extensão em ambiente próprio e use o mesmo manifesto:

```bash
python3 -m venv "$HOME/.local/share/ml-gns3-noc-venv"
source "$HOME/.local/share/ml-gns3-noc-venv/bin/activate"
python -m pip install -r noc/requirements.txt
python -m pip check
python -m noc.app
```

Na console gráfica da APP, abra `http://127.0.0.1:5192/`. No navegador Windows, com o túnel da seção 2, abra `http://127.0.0.1:5292/`. A porta local 5292 encaminha à 5192 da APP e permite preservar a demonstração WSL em 5192. Se 5292 já estiver ocupada, ajuste somente a porta local no comando e na URL do Windows. Selecione o alvo pelo nome e confira se o serial declarado coincide com o observado e se o perfil corresponde ao modelo. A base do exercício Cisco continua no formulário Netmiko da porta 5188. O serviço da porta 5190 no Windows é a demonstração com CLI simulada.

- **Agente Linux do laboratório.** O manifesto do exemplo usa o perfil `ml-linux-switch`. O alvo deve implementar o módulo `urn:ml:linux-switch`. Compare `get-config` com a telemetria de `get`. Para exercitar a escrita, confira `:startup` e `:candidate` ou o par `:writable-running` e `:rollback-on-error`. Edite a descrição de uma interface de teste, confira a prévia, confirme e releia running/startup. Restaure a descrição pelo mesmo ciclo.
- **PTX Junos compatível.** Em um projeto da banca com este alvo, atribua `"profile": "junos-ptx-lab"` à entrada privada, junto da chave, serial e IP/porta específicos daquele equipamento. Use o servidor NETCONF nativo do Junos. O adaptador consulta o hostname e os RPCs operacionais das interfaces. Ele permite editar o hostname em candidate, validar e verificar o commit. O ensaio conhecido foi realizado no PTX virtual do WSL. [Versão, capabilities e RPCs do ensaio](NETCONF-JUNOS.md)
- **Cisco que anuncia outro modelo.** Registre o hello e os modelos. O fato de aceitar NETCONF/SSH não torna um IOS compatível com os dois esquemas acima. Para comprovar os requisitos Cisco, siga a seção 4 com Netmiko, capture a CLI e o backup daquele IOS.

### Conferir as guias Backups e Validação

No painel NETCONF opcional (`python -m noc.app`), com a versão que oferece essas guias, a banca pode testar a coleta avulsa e a comparação em seu alvo compatível. Anote sempre equipamento, perfil, datastore, hora e resultado. Estas verificações complementam o backup local da seção 4.

1. Em **Backups**, escolha o alvo e capture **running**. Confirme o novo registro na lista, identidade do alvo, horário e datastore. O XML bruto do datastore fica no arquivo local privado. Na interface, confira os metadados e o SHA-256. Se a coleta falhar, confira a identidade/pin, o esquema do perfil e as permissões do diretório de estado. Use **startup** somente quando anunciado e suportado pelo perfil.
2. Em **Validação**, use a referência do **PDF**. No perfil Linux, procure hostname e as três VLANs exigidas pelo ID e nome integral. Separe itens ausentes, divergentes e extras. No PTX, confronte o hostname. VLAN fora da cobertura do perfil precisa aparecer identificada como tal.
3. Para comparar com um **backup**, escolha uma captura do mesmo alvo e datastore. Com o equipamento estável, confirme os valores observados em duas leituras. Se a comparação apontar diferenças, confira os campos específicos no equipamento e a data da referência. Um snapshot de startup só pode ser confrontado com startup.
4. Para comparar com uma **proposta**, descreva uma mudança dentro das operações suportadas. Por exemplo, compare uma expectativa de hostname diferente com o hostname lido e faça nova consulta com o valor original. A comparação não deve emitir `edit-config`, commit ou save. A aplicação de mudanças tem confirmação própria. Na banca, guarde uma captura por resultado, a identificação do perfil e a lista sanitizada dos RPCs. A execução destas etapas em GNS3 está pendente.

## 6. Topologia equivalente da Parte 2

Para executar o bônus, a banca pode criar outro projeto GNS3 com appliances FortiGate/PAN-OS legalmente disponíveis, duas VMs de host ou VPCS e uma rede de gerência separada. O projeto deve ficar isolado. O prefixo de túnel `169.255.1.0/30` foi imposto pelo desafio e fica restrito ao enlace lógico. [Plano completo de APIs, políticas, commit e diagnóstico](PLANO_VPN_IPSEC.md).

| Enlace | Primeira ponta | Segunda ponta |
|---|---|---|
| LAN A | Host A `10.10.10.10/24`, gateway `10.10.10.1` | Ligue A diretamente a `port2` do FortiGate, `10.10.10.1/24` |
| WAN isolada | `wan1` em `192.0.2.1/30` | Cabo direto para `ethernet1/1` em `192.0.2.2/30` |
| Overlay IPsec | Interface `ml-pa` em `169.255.1.1/32` com remote-IP `169.255.1.2/30` | `tunnel.10` em `169.255.1.2/30`, sem cabo adicional |
| LAN B | Ligue B diretamente a `ethernet1/2` do Palo Alto, `10.20.20.1/24` | Host B `10.20.20.10/24`, gateway `10.20.20.1` |

Em VM FortiGate cujo adaptador WAN apareça como `port1`, substitua `wan1` em todos os objetos que o referenciam e mantenha a interface de administração independente. Confira MAC/ordem dos adaptadores no template e no console, inclusive a MGT dedicada do PAN-OS. Na GUI GNS3, use os adaptadores validados de cada appliance. Deixe as redes WAN, LAN A e LAN B separadas de Cloud e NAT. Uma porta de administração isolada pode atender as APIs conforme o plano.

Nos VPCS, configure A com `ip 10.10.10.10/24 10.10.10.1` e B com `ip 10.20.20.10/24 10.20.20.1`. Siga as seções de proposta, seletores, políticas, NAT e aplicação no plano. Com a configuração ativa e o commit do PAN-OS concluído, registre as SAs e contadores nos dois firewalls. Em A rode `ping 10.20.20.10 -c 3`; em outra janela de coleta, em B rode `ping 10.10.10.10 -c 3`. Correlacione encapsulamento no transmissor com desencapsulamento no receptor e repita na volta. Se a WAN estiver sem alcance, comece por cabo/ARP. Com IKE ativo e sem Child SA após tráfego elegível, examine seletores e proposta ESP. Com SAs ativas e sem retorno, localize o primeiro contador/host que não avançou e confira a rota de volta. A validação no par de fabricantes exige esse ensaio no equipamento correspondente.

## Registro da banca

Nesta revisão, os sete blocos Bash deste guia e os quatro do guia ampliado passaram em `bash -n` no Ubuntu. Em diretório temporário, o exemplo de matrícula converteu uma chave RSA efêmera em pin para o endereço alternativo 10.82.90.65. A repetição conservou o mesmo resultado em arquivo 0600. Os perfis IOU e QEMU geraram bootstraps e passaram no preflight offline com outra sub-rede e nomes de interfaces remapeados. A importação dos appliances Cisco, o console, o SSH e o tráfego por IOS no GNS3 seguem pendentes.

| Entrega | Estado do procedimento GNS3 | Para marcar como executada |
|---|---|---|
| Parte 1, Cisco e SSH | Documentado. Aguardando execução em IOS pela banca. | Versão efetiva, print do antes/depois, CLI sanitizada do hostname e nomes das três VLANs, verificação da persistência e do backup, alerta read-only e repetição idempotente. |
| Extensão, NETCONF em Cisco | Procedimento condicional ao modelo, ao hello e às capacidades do IOS. Aguarda imagem autorizada. A demonstração principal já exercitou os dois agentes Linux em GNS3. [Aceite Linux](ACEITE-GNS3.md) | Identidade do alvo, host key conferida, hello/capacidades/modelos, RPCs, diff e releituras. Carimbar capturas com plataforma real ou emulada. |
| Parte 2, VPN | Cabeamento e testes documentados. Execução no par FortiGate/PAN-OS no GNS3 pendente. | Versões, SAs ativas, contadores antes/depois e resultado de tráfego originado em ambos os hosts. |

Mantenha as evidências brutas com o operador. Para o Git, selecione trechos sanitizados e prints revisados. A licença, a imagem, a PSK, as chaves privadas, o manifesto ativo e os backups integrais ficam fora do repositório.
