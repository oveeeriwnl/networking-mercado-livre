# Linux NETCONF no GNS3

O projeto liga duas bridges Linux por um trunk. A VM APP executa o Flask de `noc.app`, autentica os dois agentes por SSH e lê os datastores NETCONF. Os agentes aplicam VLANs às interfaces do kernel. O ping parte de A e chega a B pelos três enlaces de dados. Este cenário complementa a [trilha Cisco do desafio](GNS3-DESAFIO.md). O [campus Cisco com CORE, ACCESS e R1](GNS3.md) tem outro mapa e outro transporte.

## Mapa para o avaliador

~~~text
                         APP
                     eth0 .1/29
                           |
                          E0
                      [ MGMT ]
                    E1 /     \ E2
               mgmt0 .2      mgmt0 .3
                    S1        S2
 A eth0 ---- swp1 [br0] swp2 ===== swp2 [br0] swp1 ---- eth0 B
    .1/30                   trunk 802.1Q                  .2/30
~~~

| Cabo | Porta no GNS3 | Outra ponta | Uso |
|---|---|---|---|
| 1 | APP eth0 | MGMT Ethernet0 | Gerência, 198.18.68.1/29 |
| 2 | S1 eth0 | MGMT Ethernet1 | Dentro de S1 vira mgmt0, 198.18.68.2/29 |
| 3 | S2 eth0 | MGMT Ethernet2 | Dentro de S2 vira mgmt0, 198.18.68.3/29 |
| 4 | A eth0 | S1 eth1 → swp1 | A usa 198.18.69.1/30, acesso sem tag |
| 5 | S1 eth2 → swp2 | S2 eth2 → swp2 | Dados com tag |
| 6 | B eth0 | S2 eth1 → swp1 | B usa 198.18.69.2/30, acesso sem tag |

São quatro nós de dados, uma VM de operação e um concentrador Ethernet de gerência. A rede 198.18.68.0/29 termina dentro do projeto. A rede 198.18.69.0/30 também. O mapa fornecido dispensa rede host-only, Cloud, NAT, Docker e rota no computador do operador.

## Preparar o compute e abrir

1. **Máquina Linux x86-64 de preparação, Bash na raiz do clone.** Siga os pré-requisitos da [receita de mídia](../lab/gns3/linux/IMAGEM.md). O construtor usa um diretório de saída novo. Guarde o manifesto junto da mídia privada.

   ~~~bash
   python3 lab/gns3/linux/construir-imagem.py "$HOME/atlas-gns3-midia"
   ls -lh "$HOME/atlas-gns3-midia"
   ~~~

   A entrada é Alpine Linux livre. Os três arquivos do projeto são `atlas-vmlinuz`, `atlas-initrd.gz` e `atlas-state.qcow2`. O kernel e o initramfs são comuns às VMs. Cada nó recebe um clone individual do disco-base ext4 vazio. As chaves são criadas dentro dos convidados durante o primeiro boot. Falha de build deve ser resolvida antes de importar o mapa.

2. **Controlador e compute.** O arquivo `Atlas-Linux.gns3` usa formato 2.2, revisão 9. O alvo da receita é GNS3 Server 2.2.61 com QEMU x86-64 e uBridge no compute Linux. No caso mais simples, o Desktop se conecta ao servidor Linux como controlador principal. O compute `local` é então o próprio Linux. No Desktop Windows com uma GNS3 VM registrada, selecione o compute da VM. A palavra `local` nesse controlador geralmente designa o computador do Desktop.

   **Terminal da sua bancada.** Ajuste o endereço para o controlador autorizado. Confira os serviços antes de copiar as mídias. `curl` sem autenticação abaixo atende uma API local sem senha. Para uma API autenticada, use HTTPS ou túnel local. Acrescente `--user NOME` aos comandos curl e `--usuario NOME` ao verificador Python. Ambos pedem a senha no terminal.

   ~~~bash
   CONTROLADOR=http://127.0.0.1:3080
   curl -fsS "$CONTROLADOR/v2/version"
   curl -fsS "$CONTROLADOR/v2/computes" | python3 -c 'import json,sys;print([(c["compute_id"],c["name"]) for c in json.load(sys.stdin)])'
   COMPUTE=local
   curl -fsS "$CONTROLADOR/v2/computes/$COMPUTE/qemu/binaries"
   ~~~

   Na linha `COMPUTE=`, use o ID retornado para o Linux, por exemplo `vm` se esse ID estiver listado. No compute, coloque os três arquivos no diretório de imagens QEMU configurado para ele. Em um controlador Linux com a configuração padrão, o subdiretório costuma ser `images/QEMU` dentro do diretório de dados do GNS3. Em GNS3 VM remota, copie as mídias para **essa VM** pelo recurso de upload do GNS3 ou pelo acesso autorizado ao diretório de imagens. Use nomes idênticos, inclusive maiúsculas.

   ~~~bash
   curl -fsS "$CONTROLADOR/v2/computes/$COMPUTE/qemu/images" | python3 -c 'import json,sys; print([r["filename"] for r in json.load(sys.stdin) if r["filename"].startswith("atlas-")])'
   ~~~

   Espere os três arquivos. Uma lista vazia pede conferir o compute e a pasta de imagens. Em um servidor que devolve caminho para o QEMU, use o executável x86-64 retornado na próxima etapa.

3. **Raiz do clone.** Prepare uma cópia fora do Git. O GNS3 pode regravar o arquivo quando o projeto abre. A ferramenta preserva as identidades dos seis nós e das doze extremidades e exige um arquivo de destino novo.

   ~~~bash
   python3 lab/gns3/linux/preparar_projeto.py "$HOME/atlas-ensaio/Atlas-Linux.gns3" --compute "$COMPUTE" --qemu qemu-system-x86_64
   python3 lab/gns3/verificar_projeto.py --arquivo "$HOME/atlas-ensaio/Atlas-Linux.gns3"
   ~~~

   Em PowerShell use `python`, `"$HOME\atlas-ensaio\Atlas-Linux.gns3"` e o ID e executável do compute Linux. A opção `--qemu` também aceita o caminho completo **do compute**. Para esta versão do projeto não abra duas cópias com o mesmo UUID no mesmo controlador ao mesmo tempo.

4. **Importação ou abertura.** Para repetir a importação medida no GNS3 Server 2.2.61 com compute Linux `local`, use o `Atlas-Linux.gns3project` do ZIP. Ele contém apenas a topologia. No Bash da banca, com o controlador e as três mídias da etapa 2 já conferidos, execute na pasta extraída. A ferramenta `verificar_projeto.py` está no clone `atlas-campus`. O UUID novo isola esta importação de outros projetos.

   ~~~bash
   PROJETO=$(python3 -c 'import uuid; print(uuid.uuid4())')
   curl -fsS -o /dev/null -w 'import HTTP %{http_code}\n' -H 'Content-Type: application/octet-stream' --data-binary @Atlas-Linux.gns3project "$CONTROLADOR/v2/projects/$PROJETO/import"
   curl -fsS -o /dev/null -w 'open HTTP %{http_code}\n' -H 'Content-Type: application/json' -d '{}' "$CONTROLADOR/v2/projects/$PROJETO/open"
   python3 atlas-campus/lab/gns3/verificar_projeto.py --api "$CONTROLADOR" --projeto "$PROJETO"
   ~~~

   Nesta execução os dois POSTs retornaram HTTP 201. O verificador contou seis nós, seis enlaces e doze extremidades. Se a chamada falhar, consulte o projeto pelo UUID antes de tentar importar outra vez. Depois selecione esse projeto no cliente conectado ao mesmo controlador. Para outro compute, outro executável QEMU ou a variante de navegador, use a cópia da etapa 3 pelo caminho seguinte.

   **GNS3 Desktop.** Abra a cópia `.gns3` em **File → Open Project** no controlador escolhido. Confira APP, S1, S2, A, B e MGMT. Depois de abrir, confronte os cabos registrados na API com o arquivo entregue. Para o modelo fornecido o UUID é `82dec2b7-0176-4a13-b89d-7e4814c191cc`.

   ~~~bash
   python3 lab/gns3/verificar_projeto.py --api "$CONTROLADOR" --projeto 82dec2b7-0176-4a13-b89d-7e4814c191cc
   ~~~

   A verificação compara o projeto, os nós e as portas. Inicie os cinco convidados QEMU e abra os consoles seriais do projeto. Use aceleração disponível no compute ou TCG com o uso obrigatório de KVM desabilitado no servidor do ensaio. O boot por TCG pode demorar. Diagnóstico inicial: confirme o nome do kernel, initrd e disco, o executável QEMU e a disponibilidade do uBridge nos logs do próprio compute. Cada convidado tem 384 MiB configurados, total de 1.920 MiB mais o custo do compute. No primeiro ensaio, reduzir A e B a 256 MiB causou erro de descompactação do initramfs e deixou os hosts sem IP. Compatibilidade de importação e API em GNS3 3.x requer verificação separada.

## Matricular chaves e iniciar o Flask

O initramfs monta `/dev/vda`, rótulo ext4 `ATLAS_STATE`, em `/var/lib/atlas-gns3`. O boot chama `guest.py PAPEL` usando o papel passado pelo kernel. O script configura somente interfaces do convidado correspondente. Em S1 e S2, as três NICs entram em um namespace próprio. `mgmt0` fica fora da bridge de dados. O agente entra também em outro namespace UTS para que seu hostname seja independente. Em A e B basta o prompt após o bootstrap.

**Nos três consoles APP, S1 e S2**, comece em `cd /opt/atlas`. Confira `cat /proc/cmdline`, `mount` e a mensagem de bootstrap. No primeiro boot execute as operações abaixo uma única vez. Use os consoles do projeto para trocar somente as linhas de chave pública; cada comando `trust` lê uma linha por entrada padrão. Uma chave de host divergente interrompe a matrícula.

| Console | Comando | Resultado esperado |
|---|---|---|
| APP | `python3 lab/gns3/linux/guest.py APP public` | Chave pública RSA da APP |
| S1 | `python3 lab/gns3/linux/guest.py S1 trust APP` | Cole a linha pública da APP |
| S2 | `python3 lab/gns3/linux/guest.py S2 trust APP` | Cole a mesma linha pública da APP |
| S1 | `python3 lab/gns3/linux/guest.py S1 public` | Chave pública ECDSA de S1 |
| APP | `python3 lab/gns3/linux/guest.py APP trust S1` | Cole a linha pública de S1 |
| S2 | `python3 lab/gns3/linux/guest.py S2 public` | Chave pública ECDSA de S2, distinta da primeira |
| APP | `python3 lab/gns3/linux/guest.py APP trust S2` | Cole a linha de S2. O manifesto privado agora tem dois alvos |

**Console S1.** Inicie o agente em background para manter o console disponível. Em **S2** repita trocando o argumento por `S2`. Se precisar repetir, confira primeiro o listener com `ip netns exec mlnc-s1 ss -lnt` ou `mlnc-s2`. Uma linha LISTEN no endereço de gerência do switch e porta TCP 830 confirma o socket do agente.

~~~sh
cd /opt/atlas
umask 077
nohup python3 lab/gns3/linux/guest.py S1 start >/var/lib/atlas-gns3/agente.log 2>&1 </dev/null &
~~~

**Console APP.** O processo escuta em loopback do próprio convidado. Este endereço não aponta para o servidor da banca nem para o Windows.

~~~sh
cd /opt/atlas
umask 077
nohup python3 lab/gns3/linux/guest.py APP start >/var/lib/atlas-gns3/portal.log 2>&1 </dev/null &
python3 - <<'PY'
from time import sleep
from urllib.request import urlopen

for _ in range(45):
    try:
        with urlopen("http://127.0.0.1:5000/", timeout=2) as response:
            print("HTTP", response.status)
        break
    except OSError:
        sleep(1)
else:
    raise SystemExit("Sem resposta HTTP. Confira /var/lib/atlas-gns3/portal.log no console APP.")
PY
python3 lab/gns3/linux/aceitar.py
~~~

Espere HTTP 200 e leituras de ambos os switches via NETCONF. Os identificadores de laboratório são `ML-LNX-001` e `ML-LNX-002`. O agente anuncia no hello o modelo local `ml-linux-switch`, os datastores running/startup e a capacidade rollback-on-error. Para uma falha de SSH, confira primeiro `ping -c 1 198.18.68.2` e `.3` a partir da APP. No switch inspecione o listener no namespace e a chave pública registrada. Para HTTP recusado confira o log privado do portal e o manifesto da APP. Os arquivos de estado, logs e chaves privadas ficam nos discos individuais.

O initramfs fornecido tem console. O cliente HTTP incluído exercita o Flask no loopback da APP. Para usar um navegador fora dela, prepare a variante que acrescenta uma interface de acesso exclusiva à APP e encaminha uma porta no loopback do compute. O arquivo-base preserva os seis cabos do mapa. [Acesso opcional pelo navegador](GNS3-NAVEGADOR.md)

## Exportar a topologia para outra banca

O pacote neutro contém um único membro, `project.gns3`. Para reconstruí-lo depois dos testes, rode o bloco a seguir no **Bash de um clone auditado**. Ele lê o JSON versionado diretamente do Git. Os overlays das VMs, o diretório privado da APP e as mídias compiladas ficam no compute. Uma exportação da interface gráfica com discos ou `project-files` pode incluir o estado dos convidados e exige revisão própria.

~~~bash
python3 - "$HOME/atlas-entrega/Atlas-Linux.gns3project" <<'PY'
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZipInfo

arquivo = Path(sys.argv[1])
origem = "HEAD:lab/gns3/linux/Atlas-Linux.gns3"
topologia = subprocess.check_output(["git", "show", origem])
arquivo.parent.mkdir(parents=True, exist_ok=True)
with ZipFile(arquivo, "x") as pacote:
    pacote.writestr(ZipInfo("project.gns3", (2020, 1, 1, 0, 0, 0)), topologia)
with ZipFile(arquivo) as pacote:
    assert pacote.namelist() == ["project.gns3"]
    assert pacote.testzip() is None and pacote.read("project.gns3") == topologia
print(sha256(arquivo.read_bytes()).hexdigest(), arquivo.name)
PY
~~~

Nesta revisão, o SHA-256 do pacote é `273b4b2e159c29ac4a8d4d835bf6584e1851956f927ed394aa2e6c4ebdde4715` ao usar o Python no Linux. Se o arquivo de destino já existir, confira seu conteúdo ou escolha outro diretório. O pacote de entrega inclui também um recibo sanitizado com as contagens de tráfego e os hashes dos backups.

## Aplicação, dados e recuperação

**APP.** Para configurar os dois switches do projeto pelo Flask, confirme a operação com o argumento explícito abaixo. A verificação sem argumento faz a leitura. O teste usa operações tipadas, compara o observado, testa a persistência no datastore startup e mantém os backups privados no disco da APP.

~~~sh
cd /opt/atlas
python3 lab/gns3/linux/aceitar.py --aplicar
python3 lab/gns3/linux/aceitar.py
~~~

No primeiro boot, cada switch começa com VLAN 1. No estado de teste, ambos têm as VLANs 10, 20 e 50, `swp1` é acesso da 20 e `swp2` transporta 20. O nome `VLAN_SEGURANÇA` é representável no modelo do agente Linux. O que o Cisco IOS aceita continua sendo um aceite próprio.

| Console | Comando | O que observar |
|---|---|---|
| S1 | `ip netns exec mlnc-s1 bridge vlan show` | PVID/untagged 20 em swp1 e VLAN 20 no trunk |
| S2 | `ip netns exec mlnc-s2 bridge vlan show` | Associação correspondente do outro lado |
| A | `ping -c 3 198.18.69.2` | Ida e retorno via S1 e S2 |
| B | `ping -c 3 198.18.69.1` | Origem em B no caminho inverso |
| S1 | `ip -n mlnc-s1 -s link show swp2` | Contadores do kernel antes e depois |
| S2 | `ip netns exec mlnc-s2 bridge fdb show br br0` | MACs aprendidos após tráfego |

Se o hello e o get funcionarem, mas o ping falhar, confira o IP dos dois hosts e se as VLANs coincidem nas portas access. Depois confira as duas extremidades do trunk e os contadores. Os links entre VMs são emulados pelo GNS3 e as portas do convidado são NICs QEMU; o outro extremo não é um par veth do mesmo kernel. A prova de ligação vem das duas pontas no arquivo/API GNS3, das associações das portas e do tráfego.

**Persistência.** Em cada switch obtenha apenas `sha256sum /var/lib/atlas-gns3/s1/startup.json` ou o caminho `s2/startup.json`. Use o mesmo projeto, o mesmo nó e seu clone do disco ao reiniciar. Relance os serviços em seus respectivos consoles e repita a leitura e o ping. Um novo clone vazio exige nova matrícula. Guarde os overlays e os backups privados com o operador.

**Escopo da prova.** A conferência estática do arquivo usou o `TOPOLOGY_SCHEMA` da distribuição oficial GNS3 Server 2.2.61 e validou seis nós, seis enlaces e doze extremidades únicas. No ensaio em GNS3, a revisão com 384 MiB por VM abriu no controlador. APP, S1, S2, A e B chegaram ao console Alpine com os endereços previstos e o disco de estado montado. Os resultados das transações e do tráfego estão no [relatório de aceite](ACEITE-GNS3.md). [Esquema oficial 2.2.61](https://github.com/GNS3/gns3-server/blob/v2.2.61/gns3server/schemas/topology.py) · [API QEMU do GNS3](https://api.gns3.net/en/stable/api/v2/compute/qemu/projectsprojectidqemunodes.html)
