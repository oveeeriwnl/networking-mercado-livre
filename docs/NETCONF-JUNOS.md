# NETCONF nativo em Junos OS Evolved

Em 3 de dezembro de 2026, o backend ncclient abriu uma sessão SSH com o servidor NETCONF da VM Juniper. O equipamento identificou o modelo `ptx10001-36mr`, o release `25.2R1.8-EVO`, o chassi virtual `JN…AJD` e o hostname inicial `ML-JUNOS-PROVA`. O ensaio fez um commit temporário e restaurou o hostname com o histórico de configuração do próprio Junos.

## Caminho de gerência

```text
Painel no WSL → 198.18.68.1:1830 na bridge privada mlnc-m
             → relay TCP → namespace privado de ml-netconf-junos-proof
             → prova 192.0.2.2/30 ↔ eth0 ─ br-ext ─ tap0 ↔ re0:mgmt-0 192.0.2.1:830
                                                       Junos OS Evolved / NETCONF
```

O navegador acessa o painel HTTP local no Windows. É o backend do painel que autentica a sessão SSH até o servidor do Junos. O relay escuta somente no endereço privado da bridge, aceita origens do prefixo `198.18.68.0/29` e tem o destino TCP fixo. Abre a escuta antes de entrar no namespace da VM e descarta os privilégios para UID 65534. A chave de acesso, o pin SSH e o manifesto adicional ficam no filesystem Linux privado do WSL.

A imagem Docker local `cjunosevolved:25.2R1.8-EVO` usa QEMU/KVM. A instância nova ficou com `NetworkMode=none`, `Privileged=false`, zero montagens e zero portas Docker publicadas. Seu namespace contém um par veth e uma interface dummy para o arranque do plano de dados. O bootstrap fornece somente os dispositivos KVM e TUN, acrescenta `NET_ADMIN` para a rede privada e limita o container a quatro CPUs e 10 GiB de RAM. A VM recebe quatro vCPUs e 8192 MiB. O host observado foi o WSL 2 JuniperLab, Docker Engine 29.8.0, 16 CPUs visíveis, cerca de 20,4 GiB de RAM disponível no preflight e `/dev/kvm` presente. A console da nova VM informou aceleração KVM habilitada.

A Juniper especifica virtualização assistida, quatro núcleos, 8 GB de RAM e 20 GB de disco por instância, com crescimento até 40 GB. O guia inclui Ubuntu 22.04/24.04. WSL 2 é o ambiente observado neste ensaio. O fabricante oferece imagens para testes de laboratório fora de produção mediante aceite da licença. Cada operador obtém sua cópia pelos canais oficiais. O repositório contém apenas o bootstrap e os clientes. [Requisitos de hardware e software](https://www.juniper.net/documentation/us/en/software/cjunos-evolved/cjunos-evolved-docker/topics/cjunos-evolved-hw-sw-requirements.html) · [Downloads de laboratório e termos da Juniper](https://www.juniper.net/us/en/dm/vjunos-labs.html)

## Repetir no mesmo ambiente

Comece pelo procedimento da topologia Linux no README. Ele prepara a bridge `mlnc-m`, o painel e a venv com ncclient em `~/.local/share/ml-netconf/venv`. O script seguinte requer Python 3.12 no WSL, Docker local, acesso ao KVM/TUN, `ip`, `nsenter` e as ferramentas cliente OpenSSH. Execute com a mesma conta Linux do painel, com permissões para entrar no namespace da VM. No host ensaiado essa conta foi root. Se o container de prova já existir, `iniciar` confere o rótulo de propriedade e o isolamento antes de reutilizá-lo.

No PowerShell, abra o WSL na raiz do clone:

```powershell
wsl.exe -d JuniperLab -u root --cd "$($PWD.Path)"
```

No Bash do WSL:

```bash
docker image inspect cjunosevolved:25.2R1.8-EVO --format '{{.Id}}'
test -c /dev/kvm && test -c /dev/net/tun
ip -br address show mlnc-m
python3 lab/junos/instancia.py iniciar
python3 lab/junos/instancia.py status
```

Espere o boot da VM. Se o SSH ainda estiver indisponível, consulte somente o log do novo container com `docker logs --tail 12 ml-netconf-junos-proof`. Na primeira inicialização o instalador do Junos prepara o disco e reinicializa a VM. Depois, no mesmo Bash:

```bash
python3 lab/junos/instancia.py registrar
~/.local/share/ml-netconf/venv/bin/python lab/junos/prova.py identidade
```

O registro compara a chave Ed25519 servida em duas interfaces da única VM neste namespace privado. No primeiro uso esse é o procedimento de confiança inicial do laboratório. Nas execuções seguintes, uma mudança de chave interrompe o registro. O comando abre o relay, autentica com o pin e lê o serial do chassi antes de instalar o arquivo `~/.local/state/ml-netconf/junos-targets.json`, modo 0600. O arquivo principal `targets.json` permanece sob controle do bootstrap Linux. O perfil `junos-ptx-lab` usa o esquema XML nativo Juniper. Durante o teste, repetir o registro preservou byte a byte o manifesto dos dois switches e o registro do PTX. Uma segunda chave Ed25519, gerada apenas para o teste negativo, causou `SSHUnknownHostError` antes da autenticação.

Para repetir o teste de escrita, reserve a instância e finalize outras operações de configuração nela. Ele exige o hostname inicial da prova e candidato limpo. No Bash:

```bash
~/.local/share/ml-netconf/venv/bin/python lab/junos/prova.py transacao
```

### O que foi observado

| Operação | Retorno lido da instância |
| --- | --- |
| `<hello>` sobre SSH | Capabilities `candidate:1.0`, `validate:1.0` e `confirmed-commit:1.0`. |
| `get-software-information` e `get-chassis-inventory` | PTX10001-36MR virtual, 25.2R1.8-EVO, chassi JN…AJD no ensaio. O script coleta o serial de cada nova instância. |
| `get` padrão com filtro `configuration/system/host-name` no namespace `http://xml.juniper.net/xnm/1.1/xnm` | A consulta retornou hostname e metadados da base. O filtro não retornou `oper-status`. O perfil usa o RPC operacional abaixo para consultar links. |
| `get-interface-information` com `terse` | 29 entradas `physical-interface` na resposta. Entre elas, `et-0/0/0` até `et-0/0/11` e `re0:mgmt-0` indicaram `up/up`. Esses nomes vieram do equipamento. Interfaces internas também aparecem nessa coleção. |
| `lock(candidate)` e `edit-config(candidate)` | A releitura de candidate mostrou `ML-JUNOS-CANDIDATO`. Running continuou `ML-JUNOS-PROVA`. |
| `validate(candidate)` e `commit confirmed` | Validação aceita. O contador de confirmação foi configurado para 180 s. A releitura de running mostrou `ML-JUNOS-CANDIDATO`. |
| RPC Juniper `load-configuration rollback="1"` | Candidate voltou a `ML-JUNOS-PROVA`. O teste validou o candidato, aplicou o commit final e releu `ML-JUNOS-PROVA` em running e candidate. |
| Histórico nativo | A revisão após a restauração foi `re0-1796300592-3`. O histórico anterior registrou `commit confirmed, rollback in 3mins`. Revisões e horários variam por execução. |

O cliente publicado repetiu a transação através do relay e encerrou com código 0. Outra sessão autenticada confirmou o hostname final. [Saída sanitizada do cliente](../lab/junos/evidencia.txt)

Este ensaio confirma a capacidade transacional do plano de controle Juniper e a leitura das interfaces do PTX. O aceite do exercício Cisco ainda requer o switch IOS e seu registro da CLI. A topologia desta prova não tem enlaces de tráfego entre o PTX e os switches Linux.

## Diagnóstico e encerramento

| Sintoma | Primeiro ponto de verificação |
| --- | --- |
| Imagem ausente ou boot sem KVM | Confira o tag local, a aceleração em `/dev/kvm` e os recursos livres antes de iniciar. |
| Falha em `registrar` logo após o boot | Confira o estado da VM e aguarde SSH/NETCONF. O registro compara as chaves nas interfaces internas antes de abrir o relay. |
| Falha ao escutar TCP/1830 | Confira `ip -br addr show mlnc-m` e `ss -ltn 'sport = :1830'`. A bridge precisa ter 198.18.68.1/29. O log privado fica em `~/.local/state/ml-netconf/junos/relay.log`. |
| Pin divergente | Confira a identidade da VM e sua recriação pela console da instância. Preserve o pin registrado durante a investigação. |
| Falha entre edição e confirmação | Inspecione o hostname de running e candidate e o histórico de commits. O commit confirmado expira em 180 s se permanecer pendente. Volte a ler o hostname depois da expiração. |

No Bash, para desativar somente o alvo Junos de prova, execute `python3 lab/junos/instancia.py encerrar`. O script fecha seu relay, retira o manifesto Junos e solicita o desligamento limpo da VM. O disco na camada do container, a chave e o pin privados ficam disponíveis para um próximo `iniciar` e `registrar`.
