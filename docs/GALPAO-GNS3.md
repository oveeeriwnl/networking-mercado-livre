# Preparar o site Linux do Atlas no GNS3

A API GNS3 2.2.61 importa o projeto no compute Linux `local`. São cinco VMs Linux (APP, S1, S2, A e B), um switch Ethernet de gerência e o nó Cloud **MGMT-ATLAS**. Os seis enlaces originais continuam na [tabela de portas](GNS3-LINUX.md). O sétimo conecta a porta UDP 0 de MGMT-ATLAS à Ethernet3 de MGMT. O Atlas Campus roda no backend Linux ao lado do navegador Windows. A VM APP continua disponível para o ensaio histórico do painel NOC.

O caminho do SSH do Atlas até S1 é `127.0.0.2:18830 → socket Unix privado → 198.18.68.2:830`. Para S2, use `127.0.0.3:18830 → socket distinto → 198.18.68.3:830`. O segundo trecho sai por uma TAP criada **dentro** do namespace do controlador. Um enlace UDP em loopback desse namespace entrega os quadros ao switch de gerência GNS3. O backend confere as chaves de host dos próprios convidados. O modelo e os datastores seguem no tráfego SSH ponta a ponta.

O clone também contém a [topologia aberta neste ensaio](../lab/gns3/linux/Atlas-Galpao.gns3). Com as três mídias já preparadas, ela serve para abrir uma cópia no servidor da banca. O gerador do passo 1 cria UUIDs novos para projetos simultâneos. O caminho mínimo da apresentação é selecionar apenas S1, apresentar `get-config/get`, aplicar as três VLANs e conferir no console desse nó. S2, os hosts A/B e o trunk permitem os testes ampliados. Para o aceite original de um único switch Cisco, use [o bootstrap de gerência e o roteiro Netmiko](GNS3-DESAFIO.md).

### 1. Mídia, ferramentas e diretórios

**Bash no compute Linux/WSL, como usuário da banca**, na raiz do clone. Use QEMU x86-64 com TCG, uBridge configurado para GNS3, iproute2, util-linux, curl, Python 3.12 com Paramiko e GNS3 Server 2.2.61. Python 3.12 inclui o cliente de console serial usado nesta receita. Prepare separadamente a venv do Atlas com `requirements.txt` e `noc/requirements.txt`. O projeto consome 384 MiB de RAM por VM, além da memória dos processos do compute.

~~~bash
export REPO="$PWD"
export LAB="$HOME/.local/share/atlas-galpao-banca"
export MIDIA="$HOME/atlas-gns3-midia"
export GNSSERVER="$(command -v gns3server)"
export UBRIDGE="$(command -v ubridge)"
export GNSPY="$(dirname "$GNSSERVER")/python"
test -x "$GNSSERVER" && test -x "$UBRIDGE" && "$GNSPY" -c 'import paramiko,telnetlib'
umask 077
test ! -e "$LAB" || { echo 'Escolha uma pasta nova para esta instalação.'; exit 1; }
install -d -m 700 "$LAB"/{images/QEMU,projects,logs,sockets,gnshome/tmp,backend}
~~~

Por padrão, a pasta `MIDIA` contém o kernel Alpine, o initramfs e a base qcow2 vazia da [receita de mídia](../lab/gns3/linux/IMAGEM.md). A preparação a seguir acrescenta ao initramfs o agente desta revisão. O qcow2 base precisa estar vazio, como na construção original. Use a mesma mídia derivada em todas as VMs deste projeto.

~~~bash
python3 lab/gns3/linux/preparar_galpao.py "$MIDIA" "$LAB/midia-galpao"
cp "$LAB"/midia-galpao/atlas-{vmlinuz,galpao-cfg.gz,state.qcow2} "$LAB/images/QEMU/"
(cd "$LAB/images/QEMU" && sha256sum atlas-vmlinuz atlas-galpao-cfg.gz atlas-state.qcow2)
cat >"$LAB/server.conf" <<EOF
[Server]
host = 127.0.0.1
port = 3080
auth = false
images_path = $LAB/images
projects_path = $LAB/projects
ubridge_path = $UBRIDGE
EOF
~~~

### 2. Controlador, importação e boot

**Terminal 1, Bash do compute.** O comando precisa de privilégio local para criar um namespace e sua TAP. O servidor GNS3 roda com o UID do usuário. A API sem senha só existe no loopback do namespace privado. O computador e os demais projetos mantêm suas interfaces e rotas.

~~~bash
sudo unshare --net bash -s -- "$LAB" "$GNSSERVER" "$UBRIDGE" "$(id -u)" "$(id -g)" <<'SH'
set -eu
lab=$1; server=$2; ubridge=$3; uid=$4; gid=$5
ip link set lo up
ip tuntap add dev atlas-mgmt mode tap user "$uid"
ip addr add 198.18.68.4/29 dev atlas-mgmt
ip link set atlas-mgmt up
echo "$$" > "$lab/ns.pid"
chmod 600 "$lab/ns.pid"
chown "$uid:$gid" "$lab/ns.pid"
exec setpriv --reuid "$uid" --regid "$gid" --init-groups env \
  HOME="$lab/gnshome" XDG_CONFIG_HOME="$lab/gnshome/.config" XDG_CACHE_HOME="$lab/gnshome/.cache" \
  XDG_DATA_HOME="$lab/gnshome/.local/share" TMPDIR="$lab/gnshome/tmp" \
  PATH="$(dirname "$ubridge"):$(dirname "$server"):/usr/bin:/bin" \
  "$server" --local --host 127.0.0.1 --port 3080 --config "$lab/server.conf" --log "$lab/logs/controller.log" --quiet
SH
~~~

**Terminal 2, Bash do compute, na raiz do clone.** Repita os exports de caminhos do passo 1. Guarde o UUID do projeto. A função executa cada comando dentro do namespace e devolve a execução ao usuário da banca.

~~~bash
comando_compute() {
  sudo nsenter --net="/proc/$(cat "$LAB/ns.pid")/ns/net" \
    setpriv --reuid "$(id -u)" --regid "$(id -g)" --init-groups "$@"
}
API=http://127.0.0.1:3080/v2
comando_compute curl -fsS "$API/version"
PROJETO=$(python3 -c 'import uuid; print(uuid.uuid4())')
printf '%s\n' "$PROJETO" >"$LAB/id"
comando_compute curl -fsS -o /dev/null -w 'import HTTP %{http_code}\n' -H 'Content-Type: application/octet-stream' \
  --data-binary "@$LAB/midia-galpao/Atlas-Galpao.gns3project" "$API/projects/$PROJETO/import"
comando_compute curl -fsS -o /dev/null -w 'open HTTP %{http_code}\n' -H 'Content-Type: application/json' -d '{}' "$API/projects/$PROJETO/open"
comando_compute curl -fsS -o /dev/null -w 'start HTTP %{http_code}\n' -H 'Content-Type: application/json' -d '{}' "$API/projects/$PROJETO/nodes/start"
comando_compute curl -fsS "$API/projects/$PROJETO/nodes" | python3 -c 'import json,sys; print([(n["name"],n["status"]) for n in json.load(sys.stdin)])'
~~~

No ensaio, importação e abertura retornaram HTTP 201 e o start retornou 204. O controlador listou os sete nós como `started`. Aguarde a inicialização do sistema convidado antes de matricular. Uma resposta 404 na abertura pede verificar o UUID, a mídia, os IDs dos nós e o log **desse** controlador.

### 3. Matrícula e transporte do backend

**Terminal 2, mesmo usuário/clone.** Os dois relés aceitam somente os destinos fixos desta topologia. Mantenha os três processos enquanto usar a bancada.

~~~bash
comando_compute python3 lab/gns3/linux/enlace_udp.py >"$LAB/logs/enlace.log" 2>&1 &
comando_compute python3 lab/gns3/linux/gestao_local.py compute --diretorio "$LAB/sockets" >"$LAB/logs/compute.log" 2>&1 &
python3 lab/gns3/linux/gestao_local.py portal --diretorio "$LAB/sockets" >"$LAB/logs/portal.log" 2>&1 &
comando_compute "$GNSPY" lab/gns3/linux/console_galpao.py --projeto "$PROJETO" --backend "$LAB/backend" matricular
~~~

A matrícula usa os consoles independentes do S1 e S2, fixa a chave de host de cada um e instala só a chave pública do cliente no subsistema NETCONF. A conta dedicada gerada fica na pasta privada. O agente aceita a chave dessa conta para seu subsistema. O manifesto, a chave privada e os discos vinculados dos convidados ficam fora do pacote. Se o agente recusar uma nova matrícula, confira a identidade no console antes de repetir.

**Bash do backend, venv do Atlas ativa, na raiz do clone.** Use o mesmo diretório privado ao reiniciar.

~~~bash
export CAMPUS_LINUX_MANIFEST="$LAB/backend/targets.json"
export NOC_MGMT_CIDR=127.0.0.0/29
export CAMPUS_STATE_DIR="$HOME/.local/state/atlas-galpao-banca"
export CAMPUS_LINUX_RUNTIME=gns3
install -d -m 700 "$CAMPUS_STATE_DIR"
python -m campus.banca --linux --porta 5241
~~~

Do Windows, instale o [atalho de entrada](SESSAO-BANCA.md) uma vez, usando a porta escolhida e o mesmo estado, e abra o [roteiro da banca](BANCA.md). Os atalhos de [console S1 e S2](CONSOLES-GALPAO.md) usam a API do próprio namespace. Para a montagem manual, também é possível abrir um console de cada vez no Terminal 2 com `comando_compute "$GNSPY" lab/gns3/linux/console_galpao.py --projeto "$PROJETO" S1` ou `S2`. Os consoles permitem conferir o estado do kernel. O log de autenticação e os RPCs são particulares a cada nó.

Para encerrar o projeto dedicado, feche os consoles, termine o portal e os três relés iniciados neste preparo pelos respectivos jobs ou PIDs. Na API do mesmo controlador, envie POST a `/v2/projects/<uuid-guardado>/close`, verifique o projeto fechado e termine o controlador desse Terminal 1. Preserve a pasta do projeto, seus discos e o estado privado para o próximo boot.
