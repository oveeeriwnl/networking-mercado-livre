# Atlas Campus · Laboratório Networking Mercado Livre

**Responsável:** Vinicius Almeida ([oveeeriwnl](https://github.com/oveeeriwnl)).

**Nesta entrega:** [Challenge 1 · Automação Cisco](#challenge-1--desafio-1) · [Challenge 2 · VPN IPsec FortiGate ↔ Palo Alto](#challenge-2--desafio-2) · [Apresentação para a banca (10 min)](docs/ENTREVISTA.md).

## Challenge 1 — Desafio 1

**Objetivo:** aplicar e validar hostname e VLANs do desafio em um switch Cisco pelo navegador, salvar e coletar backup. **Arquitetura:** navegador → Flask/Atlas na APP → SSH/Netmiko → Cisco IOS; backups e credenciais ficam na APP. O [formulário clássico](app.py) é a entrega original; o [Atlas Campus](docs/CAMPUS.md) acrescenta inventário, prévia, consulta e download.

**Status:** 28/28 funcionais no CML; 26/28 na leitura estrita do PDF. A VLAN 50 funcionou com a grafia ASCII observada no IOL, e hostname e VLANs foram comprovados em coletas separadas do mesmo switch. A variante Cisco em GNS3/Packet Tracer ainda não foi executada. [Score e ressalvas](docs/CHECKLIST-PDF.md#resultado-da-parte-1).

### Comece pela trilha da banca

Para repetir a Parte 1 no IOS, comece com **um IOL L2 autorizado e uma APP no CML**, fixe a chave SSH e abra o formulário no Firefox da APP. O Atlas Campus permite repetir a operação no mesmo tipo de lab com prévia e backup baixável. Para ensaiar a navegação sem a reserva, use a bancada Windows no modo fixture. [Reprodução desde o clone](docs/GUIA-BANCA-CML.md) · [Pasta de evidências: prints e logs](docs/evidencias/README.md) · [Configurações do laboratório](docs/evidencias/cml/logs/README.md#configurações-coletadas-no-ios) · [Caderno do IOS](docs/EVIDENCIA-ATLAS-CML.md) · [Checklist do PDF](docs/CHECKLIST-PDF.md)

### Reproduzir a Parte 1, do lab à evidência

**Ambiente de referência:** Cisco DevNet/CML 2.7.2, Cisco IOL L2 com IOS XE 17.15.1 e APP Alpine com Firefox. O formulário Flask aplica a configuração por SSH/Netmiko. O Atlas Campus demonstra o mesmo fluxo com prévia, consulta remota e download. Use um switch novo ou um estado inicial conhecido para cada trilha; se as VLANs já existirem, a prévia pode estar vazia.

1. **Bash do WSL | baixar e conferir.** Siga o [clone limpo](#começar-por-um-clone-limpo) e registre o SHA. Na raiz do clone, execute `python3 -B lab/campus/campus.py check`, que faz uma checagem estática, não um teste IOS. O [guia CML](docs/GUIA-BANCA-CML.md#1-clone-limpo-e-preparação-no-windows) identifica a revisão ensaiada dos scripts da bancada.
2. **Workbench e console IOS | montar a gerência.** Use APP, switch de gerência isolado e um IOL L2 autorizado. Siga a [topologia, o day-0 e a matrícula SSH](docs/GUIA-BANCA-CML.md#2-topologia-isolada-no-workbench). O bootstrap prepara só a gerência; não crie as VLANs do desafio pelo console. Se a leitura falhar, confira `show ip interface brief`, `show ip ssh` e a chave do host antes de mudar o portal.
3. **Terminal e Firefox da APP | abrir o portal.** Siga a [partida do formulário clássico ou do Atlas](docs/GUIA-BANCA-CML.md#4-partida-do-atlas-e-formulário-clássico). As portas padrão são `5188` (formulário original) e `5241` (Atlas Campus), em loopback da APP. Se não abrir, confira o terminal do processo e se está usando o Firefox da própria APP. O modo fixture no Windows não serve como prova de IOS.
4. **Console e navegador | coletar o antes e aplicar.** No mesmo switch, guarde `show version`, `show running-config` e `show vlan brief` antes da operação. No formulário, informe `SWITCH-AUTOMATIZADO`, VLAN 10 `VLAN_DADOS`, VLAN 20 `VLAN_VOZ` e VLAN 50 `VLAN_SEGURANÇA`. Use **Aplicar e validar**. No Atlas, confira o delta em **Gerar prévia** e use **Aplicar prévia**. A imagem de referência devolveu `VLAN_SEGURANCA`; registre a diferença e aceite a grafia observada explicitamente antes de prosseguir. Não altere a VLAN de gerência.
5. **Console | provar o depois e o save.** No Atlas, depois de validar, use **Salvar configuração (NVRAM)**; no clássico, confira a confirmação de salvamento após validação positiva. No console da mesma caixa, salve a saída completa de `show running-config`, `show startup-config` e `show vlan brief` e capture o hostname novo com as três VLANs. Confirme também os nomes completos com `show vlan id 20` e `show vlan id 50`. A gravação e a releitura não provam persistência após um reinício frio.
6. **Portal e console | testar sem escrita.** Mude só a expectativa da VLAN 20 para `VLAN_VOZ_TESTE`. Clique **Somente validar**, capture esperado × observado e confirme no console que `show vlan id 20` ainda devolve `VLAN_VOZ`. Restaure só o formulário. Ao repetir a aplicação com os valores conformes, o delta esperado é vazio.
7. **APP | verificar o backup baixado.** No Atlas, use **Backups → Criar backup → Baixar backup**, fonte `running-config`. No terminal da APP, defina `arquivo` com o caminho do download e rode `wc -c < "$arquivo"` e `sha256sum "$arquivo"`. Compare os dois resultados com o recibo. Guarde os originais em privado; para compartilhar, crie cópias sem segredos e nunca publique as credenciais de acesso. O [índice de logs](docs/evidencias/cml/logs/README.md) explica quais saídas estão no Git.

**Outra plataforma:** siga o [roteiro Cisco no GNS3](docs/GNS3-DESAFIO.md) com uma imagem autorizada para GNS3. A comprovação Cisco publicada é do CML; as coletas de GNS3 no repositório são de convidados Linux.

| Critério da Parte 1 | Onde verificar |
| --- | --- |
| Funcionalidade e eficiência da automação com frontend | [Operação SSH](switch_ops.py) · [Testes da automação](tests/test_switch.py) |
| Organização e clareza do backend e do frontend | [Rotas Flask](app.py) · [Formulário](templates/index.html) |
| Usabilidade do frontend | [Fluxo guiado](docs/GUIA-BANCA-CML.md#5-operação-e-aceite) · [Captura do formulário](docs/formulario.jpg) |
| VLANs e hostname pelo frontend | [Aplicação e releitura no IOS](docs/evidencias/cml/README.md#01--aplicação-da-configuração) |
| Salvamento e backup | [NVRAM e download verificado](docs/evidencias/cml/README.md#03--salvamento-remoto) |
| Validação e alertas | [VLAN 20 sem escrita](docs/evidencias/cml/README.md#validação-somente-leitura) · [Teste do formulário](tests/test_web.py) |
| Git e commits significativos | `git log --oneline --reverse` mostra os marcos em um clone |
| Qualidade do README | [Instalação](#começar-por-um-clone-limpo) · [Passos Cisco e falhas](docs/GUIA-BANCA-CML.md) |


No Windows, ative o **perfil de bancada local** uma vez para abrir `http://127.0.0.1:5241/#bancada` diretamente no navegador desta conta. O Atlas usa a identidade do processo Windows para abrir a sessão, inclusive no Chrome anônimo. A chave de automação e a chave de host conferida ficam no backend. O perfil por convite continua disponível para instalações que o utilizam. [Bancada local Windows](docs/BANCA-WINDOWS.md) · [Entrada por convite](docs/SESSAO-BANCA.md) · [Roteiro da bancada Linux](docs/BANCA.md)

Use **Site** para alternar entre o **Site Demo Cisco**, com CORE-01, ACCESS-01, ACCESS-02, R1 e três enlaces declarados, e o **Galpão de laboratório**, nome do site Linux com S1 e S2 no GNS3. No perfil sem matrícula, os quatro Cisco aparecem como **Não provisionado** e **Imagem não verificada**. A execução do cenário Cisco completo requer mídia autorizada, boot e matrícula SSH. O inventário, o mapa, as operações em lote e os backups seguem a seleção. [Aceite do Site Demo](docs/ACEITE-SITE-CISCO.md)

Use **+ Novo site** para criar um site vazio e **Editar** na ficha para atualizar o equipamento selecionado. [Operação da bancada](docs/BANCA.md)

![Bancada do Atlas Campus com o inventário de quatro equipamentos, o chassi 3D do CORE-01 e os detalhes da interface selecionada.](docs/imagens/atlas-campus-demo.png)

*Captura da demonstração local do Atlas Campus, com CLI simulada e endereços de documentação. O ensaio do formulário clássico em Cisco IOS está registrado separadamente.*

| Trilha | O que a banca pode verificar |
|---|---|
| **Ensaio operacional — Atlas Campus com Linux** | Coleta, prévia, aplicação e releitura pelo modelo `ml-linux-switch` via NETCONF/SSH. O console do S1 permite conferir o que chegou ao kernel. Em **Backups**, crie a cópia e clique em **Baixar backup** junto ao recibo. Cada linha do histórico baixa o arquivo daquela execução. [Operação e evidência](docs/BANCA.md) · [Montagem NETCONF no WSL](lab/netconf/README.md) |
| **Ensaio anterior — painel NOC com Linux** | O cliente HTTP na VM APP exercitou a prévia e a aplicação pelo Flask `noc.app` em S1/S2 no GNS3 Server 2.2.61. Uma verificação independente releu as quatro cópias após a interrupção do primeiro coletor. A e B responderam 2/2 em cada sentido. O tronco transportou 32 quadros com tag 20. Dois ARPs com tag 4093 chegaram ao acesso e zero ao tronco. [Aceite GNS3](docs/ACEITE-GNS3.md) · [Ensaio em namespaces](lab/netconf/EVIDENCIAS.md) |
| **Parte 1 do PDF · switch Cisco** | O formulário original em `app.py` usa Netmiko/SSH e compara VLANs e hostname relidos do IOS. Um único switch L2 autorizado e a máquina APP bastam para o formulário. O roteiro acrescenta dois hosts para testar a VLAN 20. O formulário já operou em IOL L2 no CML. A variante GNS3 com IOS e a grafia exata da VLAN 50 seguem pendentes. [Ensaio real no CML](docs/EVIDENCIA-CML.md) [Roteiro mínimo Cisco](docs/GNS3-DESAFIO.md) |
| **Campus Cisco ampliado** | CORE-01, ACCESS-01, ACCESS-02 e R1, com gerência separada e teste da Loopback0. O Atlas mostra configuração, inventário, topologia e histórico privado por caixa. Sua demonstração com CLI sintética permite ensaiar a interface. Os resultados de IOS têm critérios próprios. [Site Demo Cisco e critérios de aceite](docs/SITE-DEMO-CISCO.md) · [Montagem GNS3](docs/GNS3.md) · [Demonstração sintética](docs/ENSAIO-CAMPUS.md) |

**Atlas Campus em Cisco IOS.** O ensaio com os switches ACCESS-02 e ACCESS-01 no CML registrou prévia, aplicação e releitura de VLANs, salvamento e conferência independente dos backups baixados na APP. No ACCESS-01, a consulta após o alerta deliberado confirmou a VLAN 20 inalterada, e o console confirmou o novo hostname na running e na startup. [Evidências dos dois switches](docs/EVIDENCIA-ATLAS-CML.md)

O PDF admite switch Cisco real ou simulado na página 2 e cita GNS3 ou Packet Tracer na página 6. A demonstração Linux tem evidência de rede própria. O aceite Cisco exige a sessão SSH, a CLI e a persistência do NOS escolhido. [Checklist por requisito](docs/CHECKLIST-PDF.md) · [Matriz e evidências](docs/MATRIZ-ACEITE.md)


### Desenho do desafio clássico

Exemplo histórico de endereçamento do ensaio WSL. Para o GNS3, use o plano de gerência definido na máquina APP do projeto.

```text
Navegador Windows → localhost:5188 → Flask no JuniperLab (WSL 2)
                                     └─ Netmiko/SSH com chave fixada
                                        → 172.31.249.10:22 · SW-BOOT · Ethernet0/0
voz-a:eth1 ── Ethernet0/1 [switch Cisco IOL L2] Ethernet0/2 ── eth1:voz-b
Estado do lab   → ~/.local/state/ml-candidato/
Backups do app  → ~/.local/state/networking-mercado-livre/backups/
```

O navegador usa o encaminhamento de localhost do WSL. Só o processo Python abre SSH. O destino, a chave de host e as credenciais ficam no servidor. O bootstrap prepara `SW-BOOT` e deixa para o formulário a criação das três VLANs. O hostname desejado `SWITCH-AUTOMATIZADO` usa letras e hífen. O exemplo `SWITCH_AUTOMATIZADO` da p. 2 contém sublinhado. No CML, a releitura do IOS confirmou o hostname com hífen. As VLANs padrão são `10 VLAN_DADOS`, `20 VLAN_VOZ` e `50 VLAN_SEGURANÇA`. A comparação é exata e distingue caixa, `Ç` e `C`.

O PDF admite switch Cisco real ou simulado na p. 2. Na p. 6, cita Packet Tracer ou GNS3 como ambiente esperado para a Parte 1. O método da primeira entrega usou WSL. A prova Linux no GNS3 tem reprodução própria. Para a banca, apresentar runtime, versão efetiva do IOS e evidências SSH e CLI, explicitando a diferença de emulador.

### Começar por um clone limpo

**Clone público.** Na pasta de trabalho da banca, use Bash ou PowerShell.

```text
git clone --single-branch --branch main https://github.com/oveeeriwnl/networking-mercado-livre.git atlas-campus
cd atlas-campus
git rev-parse HEAD
git status --short
```

O último comando deve retornar vazio. Para conferir a revisão publicada, siga o [teste de acesso público](#verificar-a-entrega-pública).

**Bundle offline.** Descompacte o ZIP da entrega num diretório novo. Use `atlas-campus.bundle` e `REVISAO.txt` do pacote de versão. A montagem do projeto GNS3 neutro segue no guia próprio abaixo. No terminal da banca, dentro da pasta extraída, use Git para recuperar o histórico. Os comandos abaixo servem tanto para Bash quanto para PowerShell.

```text
git clone --branch main ./atlas-campus.bundle atlas-campus
cd atlas-campus
git rev-parse HEAD
git fsck --full
git status --short
```

Compare o SHA com `REVISAO.txt` da entrega. O último comando deve terminar sem listar mudanças. Se o bundle estiver em outra pasta, passe seu caminho a `git clone`. Para o Atlas Campus no site Linux, siga o [roteiro da banca](docs/BANCA.md). O [guia da montagem GNS3](docs/GNS3-LINUX.md) explica a mídia e a topologia Linux. O [ensaio de navegador do painel NOC](docs/GNS3-NAVEGADOR.md) documenta a aplicação anterior. O [guia Cisco](docs/GNS3-DESAFIO.md) cobre o formulário da Parte 1 e seu bootstrap SSH.

**Testes locais do formulário original, sem equipamento.** Em um Linux com Python 3.11 ou posterior, suporte a venv e pip, execute da raiz do clone:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -B -m unittest discover -s tests -v
```

Espere `No broken requirements found` e `OK`. Para diagnosticar importações, confira `which python`, `python --version` e `python -m pip show Flask Netmiko`. Se a árvore estiver em mídia somente leitura, forneça a `venv` um caminho gravável e use-o no comando `source`.

Em uma console Linux local com essa venv ativa, `python -m tests.demo_fixture` inicia o formulário clássico com CLI simulada. O terminal informa a URL. `python -B -m campus.demo` inicia a simulação separada do Atlas. O campus com perfil IOS abre com `python -B -m campus.app` depois de preparar e matricular as caixas pelo console. Nas simulações, os dados de equipamentos são sintéticos. [Operação e sessão local do Atlas](docs/CAMPUS.md) · [Credenciais da automação](docs/CREDENCIAIS-LAB.md) · [Catálogo de consulta](docs/CATALOGO.md) · [Ensaio de sessão, catálogo e chassi](docs/ENSAIO-SESSAO-CATALOGO.md)

### Montar o cenário clássico com IOS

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

   Compare ID e nome completo. Registre o texto que a CLI devolver para a VLAN 50 e a versão do NOS. No CML, a proposta `VLAN_SEGURANÇA` divergiu e o operador escolheu `VLAN_SEGURANCA` na segunda operação. Se houver diferença, anote solicitado, observado e eventual erro. Uma hipótese sobre Unicode exige confirmação nessa imagem. As leituras de running e da tabela confirmam aceitação ativa. O ACK de save e a releitura da startup confirmam as entradas ali representadas. Quando o IOS mantém nomes em `vlan.dat` e a startup os omite, o app informa a limitação. A presença do arquivo comprova somente sua existência. Após backup, confirme os nomes em um novo boot controlado do mesmo nó e armazenamento. Até essa releitura, mantenha o estado de persistência limitada.

6. **Navegador e CLI.** Reaplique os mesmos valores. Espere delta vazio. Se o estado durável conferível coincidir, o app pula o save e cria outro backup validado. Troque somente o esperado da VLAN 20 para `VLAN_VOZ_TESTE`. Clique **Somente validar**. Espere o alerta com `VLAN_VOZ` como observado. Confirme pela CLI com `show vlan id 20`. Restaure `VLAN_VOZ` somente no campo e repita **Somente validar**. Espere os quatro itens conformes. A consulta dispensa configuração, save e backup. Registre separadamente divergências em outros itens.

7. **Bash WSL e CLI Cisco.** Para a demonstração de aprendizado MAC e quadros, siga a seção de tráfego da VLAN 20 do guia. Ao terminar, Ctrl+C encerra o Flask. Use `python3 lab/labctl.py down` e `python3 lab/labctl.py status` somente para este lab. O guia detalha preservação do estado e retomada. [Portas, ARP e ciclo de vida](docs/LAB.md).

### Backup e recuperação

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

### Matriz do desafio

| PDF | Implementação | Evidência e situação |
|---|---|---|
| p. 2 · Git e frontend editável | `app.py`, `templates/index.html`, `static/lab.css` | Repositório e formulário verificados. [Captura real](docs/formulario.jpg) · [GitHub público](https://github.com/oveeeriwnl/networking-mercado-livre) |
| pp. 2–3 · hostname e VLANs | `switch_ops.py`, `lab/` | CML com Netmiko/SSH confirmou as três VLANs e a mudança de hostname. A VLAN 50 convergiu como `VLAN_SEGURANCA`. [Coletas do mesmo switch em etapas diferentes](docs/evidencias/cml/logs/antes-e-depois.md) |
| p. 3 · NVRAM, backup e alerta | `switch_ops.py` e suíte em `tests/` | No CML, o formulário bloqueou o save na divergência da VLAN 50. Após a escolha explícita de grafia sem Ç, confirmou startup e criação da cópia privada. A conferência independente do arquivo, o Stop/Start e o alerta deliberado da VLAN 20 seguem como passos de reprodução no formulário clássico. O Atlas comprovou o alerta deliberado e a conferência dos downloads no IOS. [Formulário clássico no CML](docs/EVIDENCIA-CML.md) · [Atlas no CML](docs/EVIDENCIA-ATLAS-CML.md) |
| p. 3 · instruções, evidências e commits | README, `docs/LAB.md`, `docs/EVIDENCIAS.md`, `git log` | Roteiros e capturas do navegador entregues. Falta a captura de CLI com hostname e nomes completos das três VLANs no mesmo switch. [Ensaio Cisco CML](docs/EVIDENCIA-CML.md) |
| p. 6 · ambiente e URL pública | `docs/LAB.md` e comandos abaixo | Linux em GNS3 Server 2.2.61 com tráfego medido. O formulário clássico operou em IOS no CML. Falta o ensaio Cisco em um dos emuladores citados na p. 6. [Verificação da entrega pública](#verificar-a-entrega-pública) |

## Challenge 2 — Desafio 2

**Objetivo:** planejar e documentar a automação de uma VPN IPsec site-to-site entre FortiGate e Palo Alto no mesmo Git. O PDF pede o **planejamento**. Executar a VPN e entregar scripts de exemplo são bônus.

| Área | Onde verificar |
| --- | --- |
| Arquitetura | VPN baseada em rotas entre `10.10.10.0/24` e `10.20.20.0/24`, WAN isolada `192.0.2.0/30` e rede de túnel obrigatória `169.255.1.0/30`. IKEv2/PSK, AES-256-CBC/SHA-256, DH/PFS grupo 20 e seletores LAN espelhados. [Topologia e propostas](docs/PLANO_VPN_IPSEC.md#topologia-e-endereçamento). |
| Automação planejada | FortiGate: REST CMDB por VDOM e verificação por CLI. Palo Alto: XML API, candidate, validação, commit e acompanhamento do job. O plano cobre pré-leitura, delta, rotas, políticas, NAT, ativação, verificação e rollback. [Ordem e exemplos](docs/PLANO_VPN_IPSEC.md#ferramentas-e-ordem-de-execução). Os exemplos de API são parciais, não um executor comercial. |
| Implementação e evidências do bônus | [Executor](lab/vpn/ensaio.py) e [Dockerfile](lab/vpn/Dockerfile) montam dois hosts e dois peers Linux isolados no WSL2. O [log](lab/vpn/evidencia.txt) registra ping 3/3 nos dois sentidos, ESP, falha de retorno 0/2, recuperação 2/2 e rekey com ping 1/1. [Caderno de evidências](docs/EVIDENCIA-VPN.md). |
| Atendimento ao PDF | **7/7 requisitos obrigatórios distintos no escopo documental**. Exemplos multivendor são parciais; o teste de conectividade e a simulação são do ambiente livre. FortiGate e Palo Alto não foram executados. [Score por requisito e próximos passos](docs/ACEITE-CHALLENGE-2.md). |

### Executar e validar

- **Ensaio Linux já demonstrado:** em um **WSL2 de laboratório** com Docker local e kernel com VTI/ESP, siga as [dependências, comandos e critérios de saída](docs/EVIDENCIA-VPN.md#repetição). O executor cria e remove somente os nós do ensaio. A prova demonstra IKEv2 e tráfego protegido no par **strongSwan/Libreswan**, não o comportamento das APIs dos fabricantes.
- **Ensaio FortiGate ↔ Palo Alto, ainda pendente:** em appliances autorizados e isolados, siga a [pré-validação, ordem de ativação e rollback](docs/PLANO_VPN_IPSEC.md#ferramentas-e-ordem-de-execução). Colete configuração ativa, job de commit do PAN-OS, IKE SA, Child SA, políticas, NAT, rotas e contadores dos dois lados. Sem essas coletas, não declare validação do par comercial.

## Referências do repositório

### Árvore do projeto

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
  ACEITE-CHALLENGE-2.md · EVIDENCIA-VPN.md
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

### Verificar a entrega pública

Em 3 de dezembro de 2026, às 22h55min46s UTC, a API do GitHub, a página do repositório e o README responderam HTTP 200 sem login. O Git anunciou apenas a branch `main`. O clone integral confirmou 52 commits, a revisão `ab33808d5a45529eb9cd4c5681a204449e443099` e a integridade do histórico por `git fsck --full`. Esse SHA registra a primeira verificação pública. Os comandos abaixo consultam a revisão pública atual. [Repositório](https://github.com/oveeeriwnl/networking-mercado-livre)

A banca pode repetir os dois testes de acesso sem login ao final desta seção. O procedimento histórico usado para preparar repositórios novos permanece disponível a seguir.

<details>
<summary>Preparo histórico e criação de uma cópia em outro repositório</summary>



**Bash WSL, versão final.** Rode `python3 tools/auditar_publicacao.py` e `git fsck --full`. Confira `git status --short` vazio. Revise os arquivos e as imagens em cada revisão adicionada depois desta entrega. O script procura tipos de arquivo e padrões sensíveis em cada commit alcançável. O ZIP transporta o bundle da branch entregue.

**PowerShell, na raiz do repositório.** Para publicar uma cópia própria, escolha uma nova URL sob a conta autorizada. O exemplo usa um remoto separado chamado `github`, inclusive para clones feitos do bundle. Confirme a conta e a disponibilidade do nome. A autenticação para publicação deve ser conferida separadamente. [GitHub CLI](https://cli.github.com/) · [gh repo create](https://cli.github.com/manual/gh_repo_create).

```powershell
gh auth status --hostname github.com
$owner = gh api user --jq .login
if ($LASTEXITCODE -ne 0 -or -not $owner) { throw 'Conecte sua conta antes de criar a cópia.' }
$confirmado = Read-Host "Conta para publicação é $owner. Digite esse login para confirmar"
if ($confirmado -cne $owner) { throw 'Conta divergente.' }
if ((git branch --show-current) -ne 'main' -or (git status --porcelain)) { throw 'Confira a branch e a árvore de entrega.' }
$name = Read-Host 'Nome do novo repositório para sua cópia'
if ($name -notmatch '^[A-Za-z0-9._-]+$' -or "$owner/$name" -ieq 'oveeeriwnl/networking-mercado-livre') { throw 'Escolha um nome válido para outra cópia.' }
gh repo create "$owner/$name" --public
if ($LASTEXITCODE -ne 0) { throw 'Confira a conta e a disponibilidade do nome antes de prosseguir.' }
$url = "https://github.com/$owner/$name"
git remote add github "$url.git"
if ($LASTEXITCODE -ne 0) { throw 'Confira os remotos locais.' }
git -c push.followTags=false push github refs/heads/main:refs/heads/main
if ($LASTEXITCODE -ne 0) { throw 'Confira o remoto, autenticação e revisão antes de tentar novamente.' }
$url
```

</details>

**PowerShell, teste público sem login.** Consulte a API pública em requisições novas, sem token, e compare o SHA de `main` ao commit local. Abra também a URL em janela anônima.

```powershell
$owner = 'oveeeriwnl'
$name = 'networking-mercado-livre'
$public = Invoke-RestMethod "https://api.github.com/repos/$owner/$name"
$branch = Invoke-RestMethod "https://api.github.com/repos/$owner/$name/branches/main"
$head = git rev-parse HEAD
if ($public.private -or $public.full_name -ne "$owner/$name" -or $branch.commit.sha -ne $head) {
  throw 'Visibilidade, destino ou revisão pública divergente.'
}
"Conferido sem login: $($public.html_url) · $($branch.commit.sha)"
```

Em caso de 404, confira proprietário e visibilidade. Em caso de 403, confira o limite anônimo de requisições. Entregue à banca a URL que passar nessas verificações.

Em um Bash WSL com acesso ao GitHub, use um diretório temporário para conferir o transporte Git sem credenciais. Confira o SHA anunciado por `main` com o do clone. Ao validar uma entrega em ZIP, confira também o SHA de `REVISAO.txt` no clone do bundle correspondente.

```bash
(
  set -eu
  tmp="$(mktemp -d)"
  cd "$tmp"
  anon_git() { env -i HOME="$tmp" PATH="$PATH" GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0 git -c credential.helper= "$@"; }
  url=https://github.com/oveeeriwnl/networking-mercado-livre.git
  anon_git ls-remote --refs "$url"
  sha=$(anon_git ls-remote --exit-code --heads "$url" refs/heads/main | cut -f1)
  anon_git clone --single-branch --no-tags --branch main "$url" leitura
  test "$(anon_git -C leitura rev-parse HEAD)" = "$sha"
  test -s leitura/README.md
  test -s leitura/app.py && test -s leitura/templates/index.html
  test -s leitura/docs/PLANO_VPN_IPSEC.md
  anon_git -C leitura fsck --full
  printf '%s\n' "$sha"
)
```
