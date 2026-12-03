# Operar o painel NETCONF

No Windows de demonstração, abra **http://127.0.0.1:5192/**. O painel escuta no loopback do WSL e usa a gestão isolada para abrir SSH. O formulário original do desafio e o simulador continuam nos seus endereços próprios, conforme o [README](../README.md). A aplicação recebe uma operação tipada e um ID do inventário. Somente o operador local pode autorizar as conexões no manifesto privado.

![Dois switches Linux no inventário e VLAN 20 no chassi de s1](noc-vlan20.jpg)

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

Espere s1 em `198.18.68.2:830` e s2 em `198.18.68.3:830`. Se o preflight apontar colisão, examine `ip -br addr`, `ip route show table all` e `ip netns list`. Investigue o conflito antes de executar o bootstrap. Para iniciar o painel:

```bash
"$NOC_VENV/bin/python" -B -m noc.app
```

**PowerShell, outra janela.** O comando deve mostrar HTTP 200 e o segundo deve listar os equipamentos cadastrados. Se o Windows recusar a conexão, confira no WSL `ss -ltnp 'sport = :5192'` e `curl -f http://127.0.0.1:5192/`. Se o HTML abrir e o inventário falhar, confira os arquivos em `~/.local/state/ml-netconf`, a integridade das chaves e as rotas da gerência.

```powershell
(Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:5192/').StatusCode
(Invoke-RestMethod 'http://127.0.0.1:5192/api/inventory').targets
```

O painel é local, de usuário único. Se 5192 estiver ocupada por outro serviço, use `NOC_PORT=5193 "$NOC_VENV/bin/python" -B -m noc.app` após conferir 5193 livre. O processo em primeiro plano termina com Ctrl+C. Para desmontar os dois switches Linux, encerre primeiro o relay do Junos de prova com `python3 lab/junos/instancia.py encerrar` se ele estiver ativo. Depois, encerre as sessões de diagnóstico e execute `"$NOC_VENV/bin/python" -B lab/netconf/lab.py down`. As chaves e o startup ficam no diretório privado do usuário. O equipamento Junos de teste tem ciclo de vida próprio.

## Seleção e mudança

1. **Selecionar.** Escolha s1 ou s2. Confira nome, IP, perfil e serial declarado/coletado. Os identificadores ML-LNX pertencem às instâncias virtuais. O painel identifica a natureza de cada chassi. Portas sem informação aparecem com estado desconhecido.
2. **Inspecionar.** Clique numa porta, arraste para orbitar, ajuste zoom ou restaure a vista. A vista 2D e o seletor de portas aceitam teclado. O filtro restringe a apresentação à VLAN escolhida. Em `swp2`, o outro lado aparece quando duas leituras NETCONF confirmam índices de interface e namespaces recíprocos. A identificação de s1/s2 no manifesto e o estado observado são informações distintas.
3. **Fazer a prévia.** No modelo Linux, selecione VLAN, descrição, estado administrativo, access, trunk ou hostname. Somente `swp1` e `swp2` são portas de dados editáveis. Confira caminho, valor anterior e proposto. A prévia expira em cinco minutos e fica vinculada à sessão, à identidade do alvo e à revisão lida.
4. **Aplicar.** A confirmação consome a prévia. O cliente relê o estado sob lock antes de escrever, segue as capacidades anunciadas, compara o resultado e registra as RPCs. Uma configuração obsoleta exige nova prévia. A conferência de persistência segue o modelo de cada plataforma.
5. **Reverter.** Anote o valor anterior, faça nova prévia para esse valor e confirme a releitura. Aplique novamente o mesmo estado e confira a ausência de edição quando o delta ficar vazio. Se houver divergência no serial declarado, releia a identificação e o cadastro por fonte independente antes de corrigir.

## Alvo Junos nativo

O perfil `junos-ptx-lab` corresponde ao PTX virtual 25.2R1.8-EVO testado. A operação liberada no painel é hostname. A interface mostra o serial virtual, os nomes e o estado que o NOS devolveu. As interfaces internas fazem parte da lista; portas e conectividade física não são deduzidas desse total. A topologia do ensaio de tráfego VLAN 20 utiliza os dois Linux. A instância Junos tem uma rede privada separada e um encaminhamento TCP restrito a um destino fixo.

No Windows foi possível observar 29 interfaces do Junos. No Chrome, o hostname passou de `ML-JUNOS-PROVA` para `ML-JUNOS-NOC` e retornou ao valor inicial. As duas confirmações verificaram a configuração e o nome operacional. Para montar a instância com mídia local autorizada, siga o [bootstrap e a prova de rollback](NETCONF-JUNOS.md). [Ensaio do navegador](EVIDENCIAS-PAINEL.md) · [Tráfego e isolamento de VLAN no Linux](../lab/netconf/EVIDENCIAS.md).

## Fronteira de gestão

`NOC_MANIFEST` aponta para o caminho absoluto de um arquivo JSON 0600. O padrão é `~/.local/state/ml-netconf/targets.json`. O manifesto adicional para o Junos pode ser configurado por `NOC_EXTRA_MANIFEST`, ou lido do arquivo irmão `junos-targets.json` quando presente. Cada entrada tem nome, endereço IPv4 literal, porta, usuário, caminho absoluto da chave privada, chave pública SSH do servidor fixada por canal independente, serial declarado e perfil quando aplicável. A sub-rede padrão é `198.18.68.0/29`; `NOC_MGMT_CIDR` permite configurar uma rede dedicada de até 256 endereços. A UI só pode selecionar os IPs previamente autorizados. `NOC_STATE_DIR` define onde ficam o SQLite de cadastro e as prévias. As chaves, cadastros e capturas de tráfego brutas permanecem fora do Git.

O cliente usa o subsistema NETCONF de SSH. No perfil Linux, o servidor do projeto controla o kernel por iproute2; o namespace YANG é `urn:ml:linux-switch`. O laboratório implementa `writable-running`, `startup` e `rollback-on-error`. O servidor anuncia apenas a base 1.0 e as extensões que implementa. As RPCs de configuração e telemetria são chamadas separadas. [NETCONF, RFC 6241](https://www.rfc-editor.org/rfc/rfc6241) · [Transporte SSH, RFC 6242](https://www.rfc-editor.org/rfc/rfc6242) · [ncclient](https://pypi.org/project/ncclient/).

[Prova de aplicação, restauração e idempotência pelo Windows](ENSAIO-HTTP.md) · [Matriz de aceite do desafio](MATRIZ-ACEITE.md) · [Reprodução do Cisco no GNS3](GNS3.md) · [Ensaio IPsec](EVIDENCIA-VPN.md).
