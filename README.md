# Networking Mercado Livre · Laboratório no WSL

Aplicação Flask para configurar hostname e VLANs em um switch Cisco L2 por SSH com Netmiko. A tela mostra o estado anterior e compara o valor solicitado com o valor relido. A Parte 2 planeja a automação de uma VPN IPsec entre FortiGate e Palo Alto.

**Estado da entrega.** O Flask rodou no WSL 2 do Windows de teste. O navegador abriu o formulário e o ciclo de aplicação, reaplicação e divergência foi demonstrado com CLI simulada. O WSL `JuniperLab` tinha Docker e Containerlab, mas o preflight encontrou a imagem Cisco L2 ausente e encerrou antes do deploy. Aceitação pelo IOS, persistência nele e releitura real de `Ç` aguardam mídia autorizada. [Inventário e montagem](docs/LAB.md) · [Testes e capturas](docs/EVIDENCIAS.md) · [Plano VPN](docs/PLANO_VPN_IPSEC.md) · [Roteiro de entrevista](docs/ENTREVISTA.md).

## Acesso à entrega e à extensão

| Objetivo | Entrada | Situação |
|---|---|---|
| Desafio Cisco e frontend original | `app.py` via SSH/Netmiko, localhost:5188; demonstração `python -m tests.demo_fixture` na porta 5190 | Frontend com fixture demonstrado; aceite operacional no IOS aguarda imagem Cisco L2 autorizada para o runtime. |
| Reproduzir o desafio pela banca | [Matriz de aceite por página](docs/MATRIZ-ACEITE.md) e [guia GNS3](docs/GNS3.md) | Procedimento GNS3 documentado. Execução no GNS3 pendente. |
| Console NETCONF com chassi virtual interativo | [Inicialização, operação e primeiro diagnóstico](docs/PAINEL-NETCONF.md), localhost:5192 | Dois endpoints Linux no WSL com tráfego de dados real; terceiro alvo com [NETCONF nativo Junos PTX](docs/NETCONF-JUNOS.md), candidate e commit confirmado pelo painel. [Resposta de cada RPC](docs/ENSAIO-HTTP.md). |
| VPN FortiGate ↔ Palo Alto | [Plano exigido](docs/PLANO_VPN_IPSEC.md) e [evidência da integração livre](docs/EVIDENCIA-VPN.md) | Plano por fabricante no Git. Validação operacional adicional de IKEv2/ESP entre strongSwan e Libreswan, incluindo retirada e retorno da rota. |

O diretório `noc/` contém a extensão web. `lab/netconf/` contém os agentes Linux, o modelo YANG e a topologia isolada. `lab/vpn/` contém os dois serviços IPsec e o ensaio. O código, os testes e a documentação do desafio original também estão disponíveis no commit inicial de entrega `5feb36f`.

![Formulário do Flask servido pelo WSL e aberto no navegador Windows](docs/formulario.jpg)

## Desenho e decisões

```text
Navegador Windows → localhost:5188 → Flask no JuniperLab (WSL 2)
                                     └─ Netmiko/SSH com chave fixada
                                        → 172.31.249.10:22 · SW-BOOT · Ethernet0/0
voz-a:eth1 ── Ethernet0/1 [switch Cisco IOL L2] Ethernet0/2 ── eth1:voz-b
Estado do lab   → ~/.local/state/ml-candidato/
Backups do app  → ~/.local/state/networking-mercado-livre/backups/
```

O navegador usa o encaminhamento de localhost do WSL. Só o processo Python abre SSH. O destino, a chave de host e as credenciais ficam no servidor. O bootstrap prepara `SW-BOOT` e deixa para o formulário a criação das três VLANs. O hostname desejado `SWITCH-AUTOMATIZADO` usa letras e hífen. O exemplo `SWITCH_AUTOMATIZADO` da p. 2 contém sublinhado. A confirmação do nome na imagem escolhida virá da releitura do IOS. As VLANs padrão são `10 VLAN_DADOS`, `20 VLAN_VOZ` e `50 VLAN_SEGURANÇA`. A comparação é exata e distingue caixa, `Ç` e `C`.

O PDF admite switch Cisco real ou simulado na p. 2. Na p. 6, cita Packet Tracer ou GNS3 como ambiente esperado para a Parte 1. Adotamos o método WSL solicitado pelo candidato e encontrado no laboratório Juniper. Para a banca, apresentar runtime, versão efetiva do IOS e evidências SSH e CLI, explicitando a diferença de emulador. Segundo a p. 6, a execução da VPN é bônus.

## Começar por um clone limpo

**PowerShell do Windows.** Para usar a cópia entregue neste computador:

```powershell
Set-Location (Join-Path $env:USERPROFILE 'networking-mercado-livre-publicavel')
git status --short --branch
git log --oneline
```

Para restaurar em outra pasta, execute onde estiver o ZIP de entrega. Use destinos livres:

```powershell
Expand-Archive -LiteralPath .\Entrega-Networking-NETCONF.zip -DestinationPath .\pacote-ml
git clone --branch main .\pacote-ml\networking-mercado-livre.bundle .\lab-restaurado
Set-Location .\lab-restaurado
git fsck --full
```

O clone deve conter os fontes e commits da branch `main`. Se o Git informar revisão desconhecida, confira `git bundle list-heads ..\pacote-ml\networking-mercado-livre.bundle`. Após a publicação, a banca também poderá clonar a URL pública.

**PowerShell, na raiz do repositório.** Use o bloco de inventário e abra o Bash da mesma pasta:

```powershell
& .\lab\inventario.ps1
wsl.exe -d JuniperLab --cd "$($PWD.Path)"
```

Espere Ubuntu 24.04.x na distro `JuniperLab` e acesso ao socket Docker local. Se a distribuição estiver ausente, confira `wsl --list --verbose`. Em outra estação, identifique a distribuição com o Docker do lab antes de adaptar o nome. [Inventário e dependências](docs/LAB.md).

**Bash WSL, na raiz do clone.** Use Python 3.11 ou posterior. A venv da entrega já está no filesystem Linux do JuniperLab. O bloco também cria a venv em um ambiente novo. O zipapp oficial do pip atende a instalações com `venv` e sem `ensurepip`, como a desta distro.

```bash
export LAB_VENV="$HOME/.local/share/networking-mercado-livre/venv"
if [ ! -x "$LAB_VENV/bin/python" ]; then
  (umask 077 && python3 -m venv --without-pip "$LAB_VENV") || exit 1
fi
if ! "$LAB_VENV/bin/python" -m pip --version >/dev/null 2>&1; then
  curl -fsSL https://bootstrap.pypa.io/pip/pip.pyz -o "$LAB_VENV/pip.pyz" &&
    "$LAB_VENV/bin/python" "$LAB_VENV/pip.pyz" install pip || exit 1
fi
source "$LAB_VENV/bin/activate"
python -m pip install -r requirements.txt &&
  python -m pip check &&
  python -B -m unittest discover -s tests -v
```

Espere `No broken requirements found` e `OK`. Para falhas de importação, confira `which python`, `python --version` e `python -m pip show Flask Netmiko`. Os testes dispensam SSH, credenciais e Docker. [Instalação do pip](https://pip.pypa.io/en/stable/installation/).

**Ensaio de interface disponível sem a imagem Cisco.** Com a venv ativa, execute `python -m tests.demo_fixture` no Bash WSL. Abra `http://127.0.0.1:5190/` no navegador Windows. A faixa no topo identifica a CLI simulada. A instância mantém o estado em memória e usa arquivos temporários. Ctrl+C encerra. Em caso de conflito, identifique o listener com `ss -ltnp 'sport = :5190'`.

## Montar e demonstrar com IOS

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
   source "$HOME/.local/share/networking-mercado-livre/venv/bin/activate"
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
| p. 6 · ambiente e URL pública | `docs/LAB.md` e comandos abaixo | Método WSL verificado, imagem L2 pendente. Repositório local pronto para publicação posterior |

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
  formulario.jpg · aplicacao-fixture.jpg · alerta-fixture.jpg
tools/auditar_publicacao.py   conferência de arquivos e histórico
.gitattributes · .gitignore
```

## Publicação posterior no GitHub

**Bash WSL, versão final.** Rode `python3 tools/auditar_publicacao.py` e `git fsck --full`. Confira `git status --short` vazio. Revise os arquivos e as imagens em cada revisão adicionada depois desta entrega. O script procura tipos de arquivo e padrões sensíveis em cada commit alcançável. O ZIP transporta o bundle da branch entregue.

**PowerShell, na raiz do repositório.** Quando decidir publicar, use a conta dona da futura URL. O exemplo usa um remoto separado chamado `github`, inclusive para clones feitos do bundle. Confirme a conta e a disponibilidade do nome. Na máquina inventariada, `gh` não apareceu no PATH do processo. [GitHub CLI](https://cli.github.com/) · [gh repo create](https://cli.github.com/manual/gh_repo_create).

```powershell
gh auth status --hostname github.com
$owner = gh api user --jq .login
if ($LASTEXITCODE -ne 0 -or -not $owner) { throw 'Conecte e confirme a conta GitHub autorizada.' }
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
