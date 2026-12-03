# Atlas Campus · Laboratório Networking Mercado Livre

A demonstração principal usa **dois switches Linux**. O painel Flask lê e configura as bridges pelo subsistema NETCONF sobre SSH. Dois hosts nas extremidades permitem verificar a VLAN 20 nos quadros que atravessam o tronco. O roteiro da banca começa na console de um projeto GNS3 isolado e usa endereços internos aos convidados. A matrícula usa as chaves públicas lidas nos consoles de cada nó. [Montagem da demonstração Linux](docs/GNS3-LINUX.md) · [Relatório de aceite GNS3](docs/ACEITE-GNS3.md)

| Trilha | O que a banca pode verificar |
|---|---|
| **Principal · Linux funcional** | Em GNS3 Server 2.2.61, o painel `noc.app` configurou S1 e S2 por NETCONF/SSH. A e B tiveram 2/2 respostas em cada sentido. No tronco, os 32 quadros capturados tinham a tag 20. Dois ARPs com tag 4093 chegaram ao acesso e zero ao tronco. O ensaio anterior em namespaces Linux tem registro próprio. [Captura e contadores no WSL](lab/netconf/EVIDENCIAS.md) · [Aceite GNS3](docs/ACEITE-GNS3.md) |
| **Parte 1 do PDF · switch Cisco** | O formulário original em `app.py` usa Netmiko/SSH e compara VLANs e hostname relidos do IOS. Um único switch L2 autorizado e a máquina APP bastam para o formulário. O roteiro acrescenta dois hosts para testar a VLAN 20. A prova no IOS aguarda imagem autorizada para o compute da banca. [Roteiro mínimo Cisco](docs/GNS3-DESAFIO.md) |
| **Campus Cisco ampliado** | CORE-01, ACCESS-01, ACCESS-02 e R1, com gerência separada e teste da Loopback0. O Atlas mostra configuração, inventário, topologia e histórico privado por caixa. Sua demonstração com CLI sintética permite ensaiar a interface. Os resultados de IOS têm critérios próprios. [Montagem dos quatro nós](docs/GNS3.md) · [Recibo da demonstração sintética](docs/ENSAIO-CAMPUS.md) |

O PDF admite switch Cisco real ou simulado na página 2 e cita GNS3 ou Packet Tracer na página 6. A demonstração Linux tem evidência de rede própria. O aceite Cisco exige a sessão SSH, a CLI e a persistência do NOS escolhido. [Checklist por requisito](docs/CHECKLIST-PDF.md) · [Matriz e evidências](docs/MATRIZ-ACEITE.md)

O plano obrigatório de VPN cobre FortiGate e Palo Alto. O ensaio funcional adicional usou strongSwan e Libreswan. [Plano VPN](docs/PLANO_VPN_IPSEC.md) · [Medições do ensaio IPsec](docs/EVIDENCIA-VPN.md) · [Roteiro de entrevista](docs/ENTREVISTA.md)

## Desenho do desafio clássico

Exemplo histórico de endereçamento do ensaio WSL. Para o GNS3, use o plano de gerência definido na máquina APP do projeto.

```text
Navegador Windows → localhost:5188 → Flask no JuniperLab (WSL 2)
                                     └─ Netmiko/SSH com chave fixada
                                        → 172.31.249.10:22 · SW-BOOT · Ethernet0/0
voz-a:eth1 ── Ethernet0/1 [switch Cisco IOL L2] Ethernet0/2 ── eth1:voz-b
Estado do lab   → ~/.local/state/ml-candidato/
Backups do app  → ~/.local/state/networking-mercado-livre/backups/
```

O navegador usa o encaminhamento de localhost do WSL. Só o processo Python abre SSH. O destino, a chave de host e as credenciais ficam no servidor. O bootstrap prepara `SW-BOOT` e deixa para o formulário a criação das três VLANs. O hostname desejado `SWITCH-AUTOMATIZADO` usa letras e hífen. O exemplo `SWITCH_AUTOMATIZADO` da p. 2 contém sublinhado. A confirmação do nome na imagem escolhida virá da releitura do IOS. As VLANs padrão são `10 VLAN_DADOS`, `20 VLAN_VOZ` e `50 VLAN_SEGURANÇA`. A comparação é exata e distingue caixa, `Ç` e `C`.

O PDF admite switch Cisco real ou simulado na p. 2. Na p. 6, cita Packet Tracer ou GNS3 como ambiente esperado para a Parte 1. O método da primeira entrega usou WSL. A demonstração principal atual usa o projeto Linux no GNS3. Para a banca, apresentar runtime, versão efetiva do IOS e evidências SSH e CLI, explicitando a diferença de emulador. Segundo a p. 6, a execução da VPN é bônus.

## Começar por um clone limpo

Descompacte `Atlas-GNS3-portabilidade.zip` num diretório novo. No terminal da banca, dentro da pasta extraída, use Git para recuperar o histórico. Os comandos abaixo servem tanto para Bash quanto para PowerShell.

```text
git clone --branch main ./atlas-campus.bundle atlas-campus
cd atlas-campus
git rev-parse HEAD
git fsck --full
git status --short
```

Compare o SHA com `REVISAO.txt` da entrega. O último comando deve terminar sem listar mudanças. Se o bundle estiver em outra pasta, passe seu caminho a `git clone`. Para a demonstração principal, siga a criação da mídia e a importação do projeto no [guia Linux](docs/GNS3-LINUX.md). A [variante para navegador](docs/GNS3-NAVEGADOR.md) abre o mesmo Flask em uma porta de loopback escolhida pela banca, inclusive via túnel SSH para um compute remoto. Para o formulário da Parte 1, siga o [guia de SSH e bootstrap do Cisco](docs/GNS3-DESAFIO.md).

**Testes locais do formulário original, sem equipamento.** Em um Linux com Python 3.11 ou posterior, suporte a venv e pip, execute da raiz do clone:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -B -m unittest discover -s tests -v
```

Espere `No broken requirements found` e `OK`. Para diagnosticar importações, confira `which python`, `python --version` e `python -m pip show Flask Netmiko`. Se a árvore estiver em mídia somente leitura, forneça a `venv` um caminho gravável e use-o no comando `source`.

Em uma console Linux local com essa venv ativa, `python -m tests.demo_fixture` inicia o formulário clássico com CLI simulada. O terminal informa a URL. `python -B -m campus.demo` inicia a simulação separada do Atlas. O campus operacional abre com `python -B -m campus.app` depois de preparar e matricular as caixas pelo console. Nas simulações, os dados de equipamentos são sintéticos. [Operação do campus e backups](docs/CAMPUS.md)

## Montar o cenário clássico com IOS

O passo a passo abaixo é o caminho alternativo em WSL/Containerlab. Para executar o mesmo formulário no compute GNS3 da banca, use o [roteiro de um switch](docs/GNS3-DESAFIO.md).

1. **Bash WSL.** Disponibilize no daemon do JuniperLab a imagem IOL L2 com autorização para esse uso. O guia mostra importação com SHA-256, bootstrap e console. Para a etiqueta de exemplo:

   ```bash
   export ML_IOL_IMAGE=vrnetlab/cisco_iol:L2-17.12.01
   python3 lab/labctl.py preflight && python3 lab/labctl.py up && python3 lab/labctl.py status
   ```

   Espere três nós do desafio. Se a imagem faltar, confira `docker image ls` nesse daemon e a tag recebida pelo canal autorizado. Em caso de conflito de rota ou porta, consulte o inventário. [Guia de montagem](docs/LAB.md).

2. **CLI Cisco pelo console do nó.** Registre `show version`, `show running-config | include ^hostname` e `show vlan brief`. Espere `SW-BOOT` na primeira inicialização e guarde a saída real antes da alteração. Confira `show ip ssh` e leia a chave pública `ML-HOST` pelo console. O guia detalha `docker attach` e o formato de entrada de `lab/pin.py`. Se o prompt não responder, confira `labctl.py status` e o bootstrap no nó dedicado.

3. **Bash WSL, após fixar a chave conforme o guia.** Use o mesmo usuário que iniciou o lab. O bootstrap gera o segredo privadamente. Mantenha o app em um único processo:

   ```bash
   export SWITCH_HOST=172.31.249.10 SWITCH_PORT=22 SWITCH_USERNAME=mlops SWITCH_MGMT_VLAN=1
   export SWITCH_KNOWN_HOSTS="$HOME/.local/state/ml-candidato/known_hosts"
   export SWITCH_PASSWORD="$(< "$HOME/.local/state/ml-candidato/password")"
   unset SWITCH_SECRET
   source .venv/bin/activate
   python app.py
   ```

   Espere o listener `127.0.0.1:5188`. Se o navegador Windows falhar, rode `curl -fsS http://127.0.0.1:5188/ | head` no WSL e `Test-NetConnection 127.0.0.1 -Port 5188` no PowerShell. Para falha de SSH, confira rota ao alvo, impressão digital no console, usuário/privilégio e VTY. O backend aceita `SWITCH_SECRET` quando o equipamento exige `enable`.

4. **Navegador Windows.** Abra `http://127.0.0.1:5188/`. Confira os campos e escolha **Aplicar e validar**. Registre a tabela antes/esperado/observado. O app identifica Cisco IOS, exige VTP transparent/off para alteração de VLAN, protege IDs reservados, a VLAN de gerência e SVIs existentes. Durante o ensaio, mantenha apenas este operador alterando o switch. Em caso de recusa ou falha parcial, releia o estado antes de repetir.

5. **CLI Cisco no mesmo nó.** Compare com a tela:

   ```text
   show running-config | include ^hostname
   show vlan brief
   show vlan id 20
   show vlan id 50
   show startup-config | include ^hostname
   show startup-config | section ^vlan
   dir flash:
   ```

   Compare ID e nome completo. Registre `VLAN_SEGURANÇA` como efetivamente lido e a versão do NOS. Se houver diferença, anote solicitado, observado e eventual erro. Uma hipótese sobre Unicode exige confirmação nessa imagem. As leituras de running e da tabela confirmam aceitação ativa. O ACK de save e a releitura da startup confirmam as entradas ali representadas. Quando o IOS mantém nomes em `vlan.dat` e a startup os omite, o app informa a limitação. A presença do arquivo comprova somente sua existência. Após backup, confirme os nomes em um novo boot controlado do mesmo nó e armazenamento. Até essa releitura, mantenha o estado de persistência limitada.

6. **Navegador e CLI.** Reaplique os mesmos valores. Espere delta vazio. Se o estado durável conferível coincidir, o app pula o save e cria outro backup validado. Troque somente o esperado da VLAN 20 para `VLAN_VOZ_TESTE`. Clique **Somente validar**. Espere o alerta com `VLAN_VOZ` como observado. Confirme pela CLI com `show vlan id 20`. Restaure `VLAN_VOZ` somente no campo e repita **Somente validar**. Espere os quatro itens conformes. A consulta dispensa configuração, save e backup. Registre separadamente divergências em outros itens.

7. **Bash WSL e CLI Cisco.** Para a demonstração de aprendizado MAC e quadros, siga a seção de tráfego da VLAN 20 do guia. Ao terminar, Ctrl+C encerra o Flask. Use `python3 lab/labctl.py down` e `python3 lab/labctl.py status` somente para este lab. O guia detalha preservação do estado e retomada. [Portas, ARP e ciclo de vida](docs/LAB.md).

## Backup e recuperação

O diretório `~/.local/state/networking-mercado-livre/backups` fica no WSL com modo 0700. Cada JSON, modo 0600, traz hostname observado, horário UTC, estágio, configuração corrente e mapa completo de VLANs. Uma mudança gera `_antes.json` antes do primeiro comando. Depois da validação e da verificação de save, o app grava e relê `_validado.json`. O backup anterior permanece disponível se uma aplicação falhar. Configurações brutas podem conter material de autenticação.

**Bash WSL.** Após a operação, compare os campos com a tela sem imprimir a configuração completa:

```bash
python - <<'PY'
import json, stat
from pathlib import Path
folder = Path.home() / ".local/state/networking-mercado-livre/backups"
files = sorted(folder.glob("*_validado.json"), key=lambda p: p.stat().st_mtime_ns)
if not files:
    raise SystemExit("Nenhum backup validado nesta conta e distribuição.")
p = files[-1]
data = json.loads(p.read_bytes())
print(p, oct(stat.S_IMODE(p.stat().st_mode)), data["utc"], data["stage"])
print("Hostname:", data["hostname"], "consta da configuração:", f"hostname {data['hostname']}" in data["running_config"].splitlines())
print({vid: data["vlans"].get(vid) for vid in ("10", "20", "50")})
PY
```

Para recuperar uma execução parcial, identifique o `_antes.json` pelo horário e pelo hostname anterior. Entre pelo console e compare configuração e mapa de VLANs com o estado atual. Restaure o hostname e os nomes modificados pelo delta. Se um ID estava ausente no backup, confirme que nenhuma porta ou SVI passou a depender dele antes de remover exclusivamente esse ID no nó dedicado. Confira a gerência, rode **Somente validar** com os valores anteriores, confira a CLI e só então salve. O JSON orienta a reconstrução. A recuperação integral pode exigir NVRAM, base VLAN e chaves próprias do equipamento.

| Situação na tela | Primeira verificação |
|---|---|
| Falha de ambiente ou conexão | Rota, VTY, fingerprint no console, variáveis e credencial no servidor |
| Comando rejeitado ou leitura incompleta | Privilégio, modo VTP e suporte na versão. Consulte a CLI pelo console |
| Aplicação parcial | Releia hostname e tabela, compare com o backup anterior e calcule o delta restante |
| Divergência | Compare o valor relido com o esperado, inclusive acento, caixa e comprimento |
| Save falhou ou persistência limitada | Releia startup e localização da base VLAN. Confira o resultado de uma gravação incerta antes de repeti-la |
| Backup falhou | Confira usuário Linux, modo 0700 e espaço. Após corrigir, reaplique e valide para concluir o backup |

## Matriz do desafio

| PDF | Implementação | Evidência e situação |
|---|---|---|
| p. 2 · Git e frontend editável | `app.py`, `templates/index.html`, `static/lab.css` | Git local e formulário verificados. [Captura real](docs/formulario.jpg). URL pública após publicação pelo candidato |
| pp. 2–3 · hostname e VLANs | `switch_ops.py`, `lab/` | Antes/depois e idempotência com fixture. CLI e SSH no IOS pendentes. [Valores observados](docs/EVIDENCIAS.md) |
| p. 3 · NVRAM, backup e alerta | `switch_ops.py` e suíte em `tests/` | Save e suas falhas exercitados com fixture, backup temporário relido e [alerta demonstrado](docs/alerta-fixture.jpg). Aceite e backup do NOS pendentes |
| p. 3 · instruções, evidências e commits | README, `docs/LAB.md`, `docs/EVIDENCIAS.md`, `git log` | Roteiros e capturas do navegador entregues. Acrescentar CLI sanitizada quando houver mídia |
| pp. 4–5 · parâmetros, APIs, VPN e diagnóstico | `docs/PLANO_VPN_IPSEC.md` | Plano FortiOS 7.6.5 / PAN-OS 11.2 entregue. Simulação em firewall e scripts de VPN são bônus |
| p. 6 · ambiente e URL pública | `docs/LAB.md` e comandos abaixo | Linux em GNS3 Server 2.2.61 com tráfego medido. Para a Parte 1 falta rodar o formulário sobre IOS autorizado. Publicação posterior |

## Árvore do projeto

```text
README.md                    execução, aceite, recuperação e publicação
app.py · switch_ops.py       formulário Flask e operações IOS por Netmiko
requirements.txt             versões de Flask e Netmiko
templates/index.html         campos, ações e tabela
static/lab.css               apresentação
lab/
  inventario.ps1             inventário PowerShell/WSL
  topology.clab.yml          switch e dois hosts de dados
  bootstrap.cfg.in           gerência inicial
  labctl.py · pin.py         preflight, ciclo de vida e chave SSH
tests/
  __init__.py · demo_fixture.py
  test_switch.py · test_web.py
docs/
  LAB.md · EVIDENCIAS.md · ENTREVISTA.md · PLANO_VPN_IPSEC.md
  PAINEL-NETCONF.md · MATRIZ-ACEITE.md · GNS3.md
campus/                      Atlas Cisco, Netmiko, área privada, demonstração e testes
lab/campus/                  cenário, gerador, preflight, bootstrap e matrícula Cisco
docs/CAMPUS.md               operação, recuperação e diagnóstico da Loopback0
noc/                         painel da demonstração Linux, com perfis NETCONF e cópias de datastores
lab/netconf/ · lab/junos/    switches Linux e PTX de prova
lab/gns3/ · lab/vpn/         bootstrap para a banca e integração IPsec livre
tools/auditar_publicacao.py   conferência de arquivos e histórico
.gitattributes · .gitignore
```

## Publicação posterior no GitHub

**Bash WSL, versão final.** Rode `python3 tools/auditar_publicacao.py` e `git fsck --full`. Confira `git status --short` vazio. Revise os arquivos e as imagens em cada revisão adicionada depois desta entrega. O script procura tipos de arquivo e padrões sensíveis em cada commit alcançável. O ZIP transporta o bundle da branch entregue.

**PowerShell, na raiz do repositório.** Quando decidir publicar, use a conta dona da futura URL. O exemplo usa um remoto separado chamado `github`, inclusive para clones feitos do bundle. Confirme a conta e a disponibilidade do nome. A autenticação para publicação deve ser conferida separadamente. [GitHub CLI](https://cli.github.com/) · [gh repo create](https://cli.github.com/manual/gh_repo_create).

```powershell
gh auth status --hostname github.com
$owner = gh api user --jq .login
if ($LASTEXITCODE -ne 0 -or $owner -cne 'oveeeriwnl') { throw 'Conecte a conta autorizada oveeeriwnl antes de prosseguir.' }
$confirmado = Read-Host "Conta para publicação é $owner. Digite esse login para confirmar"
if ($confirmado -cne $owner) { throw 'Conta divergente.' }
if ((git branch --show-current) -ne 'main' -or (git status --porcelain)) { throw 'Confira a branch e a árvore de entrega.' }
$name = 'networking-mercado-livre'
gh repo create "$owner/$name" --public
if ($LASTEXITCODE -ne 0) { throw 'Confira a conta e a disponibilidade do nome antes de prosseguir.' }
$url = "https://github.com/$owner/$name"
git remote add github "$url.git"
if ($LASTEXITCODE -ne 0) { throw 'Confira os remotos locais.' }
git -c push.followTags=false push github refs/heads/main:refs/heads/main
if ($LASTEXITCODE -ne 0) { throw 'Confira o remoto, autenticação e revisão antes de tentar novamente.' }
$url
```

**PowerShell, teste público sem login.** Consulte a API pública em requisições novas, sem token, e compare o SHA de `main` ao commit local. Abra também a URL em janela anônima.

```powershell
$public = Invoke-RestMethod "https://api.github.com/repos/$owner/$name"
$branch = Invoke-RestMethod "https://api.github.com/repos/$owner/$name/branches/main"
$head = git rev-parse HEAD
if ($public.private -or $public.full_name -ne "$owner/$name" -or $branch.commit.sha -ne $head) {
  throw 'Visibilidade, destino ou revisão pública divergente.'
}
"Conferido sem login: $($public.html_url) · $($branch.commit.sha)"
```

Em caso de 404, confira proprietário e visibilidade. Em caso de 403, confira o limite anônimo de requisições. Entregue à banca a URL que passar nessas verificações.

Em um Bash WSL com acesso ao GitHub, use um diretório temporário para conferir o transporte Git sem credenciais. O SHA esperado é o que acompanhou o ZIP auditado.

```bash
(
  set -eu
  tmp="$(mktemp -d)"
  cd "$tmp"
  anon_git() { env -i PATH="$PATH" GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0 git -c credential.helper= "$@"; }
  url=https://github.com/oveeeriwnl/networking-mercado-livre.git
  anon_git ls-remote --heads "$url" refs/heads/main
  anon_git clone --single-branch --no-tags --branch main "$url" leitura
  git -C leitura rev-parse HEAD
  test -s leitura/README.md
)
```
