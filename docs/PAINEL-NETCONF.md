# Operar a extensão histórica NETCONF

O endereço principal do Windows, 5192, pertence ao [campus Cisco](CAMPUS.md). A extensão NETCONF desta página pode ser iniciada manualmente em uma porta local livre. Os exemplos usam 5293. O painel usa o loopback do WSL e a gestão isolada dos alvos NETCONF. O formulário clássico permanece em sua própria porta. [Entradas do laboratório](../README.md)

A [captura da versão anterior](noc-vlan20.jpg) registra o inventário e a VLAN 20 antes da revisão da interface.

## Preparação a partir do clone

**PowerShell, na raiz do clone.** Identifique a distribuição que tem o laboratório e o Docker local. No computador testado, a distribuição é `JuniperLab`.

```powershell
wsl.exe --list --verbose
wsl.exe -d JuniperLab -u root --cd "$($PWD.Path)"
```

**Bash WSL, na raiz do clone.** O bootstrap de namespaces requer root no Linux, `ip`, `bridge`, `unshare`, `ss`, `ssh-keygen` e uma versão de Python com venv. Use uma venv dedicada no filesystem Linux. O segundo ramo da instalação atende às distros com `venv` disponível mas sem `ensurepip`.

```bash
export NOC_VENV="$HOME/.local/share/ml-netconf/venv"
if [ ! -x "$NOC_VENV/bin/python" ]; then
  (umask 077 && python3 -m venv --without-pip "$NOC_VENV") || exit 1
fi
if ! "$NOC_VENV/bin/python" -m pip --version >/dev/null 2>&1; then
  curl -fsSL https://bootstrap.pypa.io/pip/pip.pyz -o "$NOC_VENV/pip.pyz" &&
    "$NOC_VENV/bin/python" "$NOC_VENV/pip.pyz" install pip || exit 1
fi
"$NOC_VENV/bin/python" -m pip install -r noc/requirements.txt &&
  "$NOC_VENV/bin/python" -m pip check &&
  "$NOC_VENV/bin/python" -B -m unittest discover -s noc -v
"$NOC_VENV/bin/python" -B lab/netconf/lab.py status
```

Se o status listar os dois listeners, avance para o painel. Em instalação nova, use:

```bash
"$NOC_VENV/bin/python" -B lab/netconf/lab.py preflight &&
  "$NOC_VENV/bin/python" -B lab/netconf/lab.py up &&
  "$NOC_VENV/bin/python" -B lab/netconf/lab.py status
```

Espere s1 em `198.18.68.2:830` e s2 em `198.18.68.3:830`. Se o preflight apontar colisão, examine `ip -br addr`, `ip route show table all` e `ip netns list`. Investigue o conflito antes de executar o bootstrap. Confira se 5293 está livre com `ss -ltnp 'sport = :5293'`. Para iniciar esta extensão, use o Bash WSL.

```bash
NOC_PORT=5293 "$NOC_VENV/bin/python" -B -m noc.app
```

**PowerShell, outra janela.** O comando deve mostrar HTTP 200 e o segundo deve listar os equipamentos cadastrados. Se o Windows recusar a conexão, confira no WSL `ss -ltnp 'sport = :5293'` e `curl -f http://127.0.0.1:5293/`. Se o HTML abrir e o inventário falhar, confira os arquivos em `~/.local/state/ml-netconf`, a integridade das chaves e as rotas da gerência.

```powershell
(Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:5293/').StatusCode
(Invoke-RestMethod 'http://127.0.0.1:5293/api/inventory').targets
```

O painel é local, de usuário único. Se 5293 estiver ocupada, escolha outra porta livre em `NOC_PORT` e use-a também nas consultas do Windows. O processo em primeiro plano termina com Ctrl+C. Para desmontar os dois switches Linux, encerre primeiro o relay do Junos de prova com `python3 lab/junos/instancia.py encerrar` se ele estiver ativo. Depois, encerre as sessões de diagnóstico e execute `"$NOC_VENV/bin/python" -B lab/netconf/lab.py down`. As chaves e o startup ficam no diretório privado do usuário. O equipamento Junos de teste tem ciclo de vida próprio.

## Seleção e mudança

1. **Selecionar.** Escolha s1 ou s2. Confira nome, IP, perfil e serial declarado/coletado. Os identificadores ML-LNX pertencem às instâncias virtuais. O painel identifica a natureza de cada chassi. Portas sem informação aparecem com estado desconhecido.
2. **Inspecionar.** Clique numa porta, arraste para orbitar, ajuste zoom ou restaure a vista. A vista 2D e o seletor de portas aceitam teclado. O filtro restringe a apresentação à VLAN escolhida. Em `swp2`, o outro lado aparece quando duas leituras NETCONF confirmam índices de interface e namespaces recíprocos. A identificação de s1/s2 no manifesto e o estado observado são informações distintas.
3. **Fazer a prévia.** No modelo Linux, selecione VLAN, descrição, estado administrativo, access, trunk ou hostname. Somente `swp1` e `swp2` são portas de dados editáveis. Confira caminho, valor anterior e proposto. A prévia expira em cinco minutos e fica vinculada à sessão, à identidade do alvo e à revisão lida.
4. **Aplicar.** A confirmação consome a prévia. O cliente relê o estado sob lock antes de escrever, segue as capacidades anunciadas, compara o resultado e registra as RPCs. Uma configuração obsoleta exige nova prévia. A conferência de persistência segue o modelo de cada plataforma.
5. **Reverter.** Anote o valor anterior, faça nova prévia para esse valor e confirme a releitura. Aplique novamente o mesmo estado e confira a ausência de edição quando o delta ficar vazio. Se houver divergência no serial declarado, releia a identificação e o cadastro por fonte independente antes de corrigir.

## Backup avulso por equipamento

1. No inventário, selecione a caixa e confira o hostname, o perfil e a série observada. Em **Backups**, escolha **running** para a configuração ativa. Se a plataforma anunciar um datastore **startup** separado, você também pode escolher essa fonte.
2. Solicite a cópia. O portal abre uma sessão NETCONF/SSH com a chave do servidor fixada e solicita o datastore escolhido via `get-config`. A confirmação identifica o horário UTC, a fonte e o SHA-256. O arquivo contém apenas a configuração visível ao usuário NETCONF nessa leitura. Mídia de boot, imagens do NOS e arquivos externos ao datastore exigem mecanismos próprios da plataforma.
3. Guarde o identificador da cópia. O histórico apresenta os metadados do equipamento selecionado e mantém o XML em arquivo privado no WSL. Contas com leitura sobre esses arquivos podem acessar configuração sensível. Por padrão, o local é `~/.local/state/ml-netconf/backups/`. Cada cópia tem um diretório privado com XML identificado por hostname observado, horário UTC e fonte, acompanhado de `metadata.json`. Os diretórios usam modo 0700 e os arquivos, 0600. Para verificar o SHA-256 no Bash do WSL, vá à pasta da cópia escolhida e rode `sha256sum -- *.xml`. Compare o resultado com o valor da guia Backups.
4. Se a cópia falhar, confira o alcance de gestão, os privilégios de leitura do usuário e a capacidade anunciada para a fonte. Uma cópia de `running` e uma cópia de `startup` medem estados distintos. O resultado identifica o datastore efetivamente consultado.

Se o equipamento omitir o número de série em uma resposta de identidade válida, o painel registra a limitação do identificador e restringe a referência histórica. O pin SSH continua vinculando a leitura ao endpoint cadastrado. A comparação com um backup anterior exige uma série observada coincidente. Um serial observado que diverge do cadastro exige verificar a identidade no console antes de prosseguir.

## O que está faltando na caixa

Em **Validação**, selecione a referência e solicite a comparação. A consulta abre uma sessão independente da leitura que gerou o backup. A tela identifica a origem e mostra esperado e observado por item.

| Referência | O que o operador consegue concluir |
|---|---|
| Perfil do desafio | Verifica as VLANs 10, 20 e 50 pelos seus nomes literais e o hostname escolhido pelo projeto, `SWITCH-AUTOMATIZADO`. Outras VLANs observadas podem estar atendendo a serviços de gestão ou de dados. |
| Configuração proposta | Mostra o efeito desejado da operação tipada escolhida frente à configuração lida. Para alterar a caixa, use o fluxo próprio de prévia e confirmação. |
| Backup anterior | Compara com a cópia do mesmo equipamento e datastore. O hash valida os bytes arquivados. O resultado por item considera os campos que o perfil consegue interpretar nos dois lados. |

**Faltando** identifica um item esperado ausente em uma parte observável do modelo. **Divergente** mostra que o equipamento retornou outro valor. **Extra** identifica um item observado fora da referência. **Não suportado** indica uma limitação de observação do perfil. Nenhuma dessas classificações remove configuração. No PTX de prova, a comparação com backup cobre hostname e atributos declarados das interfaces, como descrição e estado administrativo explícito. A operação proposta disponível é o hostname. As VLANs e os modos L2 ficam fora da cobertura deste perfil. A lista de interfaces operacionais é obtida por RPC independente. No Linux, o modelo do laboratório expõe a configuração das VLANs e das interfaces que administra.

## Alvo Junos nativo

O perfil `junos-ptx-lab` corresponde ao PTX virtual 25.2R1.8-EVO testado. A operação liberada no painel é hostname. A interface mostra o serial virtual, os nomes e o estado que o NOS devolveu. As interfaces internas fazem parte da lista; portas e conectividade física não são deduzidas desse total. A topologia do ensaio de tráfego VLAN 20 utiliza os dois Linux. A instância Junos tem uma rede privada separada e um encaminhamento TCP restrito a um destino fixo.

No Windows foi possível observar 29 interfaces do Junos. No Chrome, o hostname passou de `ML-JUNOS-PROVA` para `ML-JUNOS-NOC` e retornou ao valor inicial. As duas confirmações verificaram a configuração e o nome operacional. Para montar a instância com mídia local autorizada, siga o [bootstrap e a prova de rollback](NETCONF-JUNOS.md). [Ensaio do navegador](EVIDENCIAS-PAINEL.md) · [Tráfego e isolamento de VLAN no Linux](../lab/netconf/EVIDENCIAS.md).

## Fronteira de gestão

`NOC_MANIFEST` aponta para o caminho absoluto de um arquivo JSON 0600. O padrão é `~/.local/state/ml-netconf/targets.json`. O manifesto adicional para o Junos pode ser configurado por `NOC_EXTRA_MANIFEST`, ou lido do arquivo irmão `junos-targets.json` quando presente. Cada entrada tem nome, endereço IPv4 literal, porta, usuário, caminho absoluto da chave privada, chave pública SSH do servidor fixada por canal independente, serial declarado e perfil quando aplicável. A sub-rede padrão é `198.18.68.0/29`; `NOC_MGMT_CIDR` permite configurar uma rede dedicada de até 256 endereços. A UI só pode selecionar os IPs previamente autorizados. `NOC_STATE_DIR` define onde ficam o SQLite de cadastro e as prévias. As chaves, cadastros e capturas de tráfego brutas permanecem fora do Git.

O cliente usa o subsistema NETCONF de SSH. No perfil Linux, o servidor do projeto controla o kernel por iproute2; o namespace YANG é `urn:ml:linux-switch`. O laboratório implementa `writable-running`, `startup` e `rollback-on-error`. O servidor anuncia apenas a base 1.0 e as extensões que implementa. As RPCs de configuração e telemetria são chamadas separadas. [NETCONF, RFC 6241](https://www.rfc-editor.org/rfc/rfc6241) · [Transporte SSH, RFC 6242](https://www.rfc-editor.org/rfc/rfc6242) · [ncclient](https://pypi.org/project/ncclient/).

[Backup e comparação no portal revisado](PORTAL-VALIDACAO.md) · [Prova de aplicação, restauração e idempotência pelo Windows](ENSAIO-HTTP.md) · [Matriz de aceite do desafio](MATRIZ-ACEITE.md) · [Reprodução do Cisco no GNS3](GNS3.md) · [Ensaio IPsec](EVIDENCIA-VPN.md).
