# Site Linux no Atlas Campus

O modo Linux do Atlas administra as instâncias S1 e S2 via NETCONF sobre SSH. O agente `ml-linux-switch` lê o kernel dos convidados por netlink e associa a cada VLAN uma interface `mlv<ID>` com o nome em `ifalias`. O identificador `ML-LNX-…` vem do modelo do agente e identifica a instância virtual. O perfil não informa PID ou versão de um chassi físico.

## Preparar a banca

1. Siga o [provisionamento do site Linux](GALPAO-GNS3.md) para esta revisão. O desenho dos convidados e dos seis enlaces está descrito no [guia GNS3 Linux](GNS3-LINUX.md). Para o caminho mínimo, confirme APP → S1, o listener NETCONF e a chave pública de host pelo console de S1. A bancada completa liga S1 a S2 por `swp2`. A gerência entra por `eth0` e o bootstrap a renomeia para `mgmt0`, fora da bridge de dados. A interface `swp1` liga um host de tráfego.
2. Matricule a chave pública do cliente no subsistema de cada switch e a chave pública de host de cada switch no backend. Os passos de console `public` e `trust` estão no mesmo guia. O nome da conta dedicada da banca vem do provisionamento privado do operador. O exemplo histórico usava `mlops`. A conta autentica exclusivamente por chave pública. O subsistema atende RPCs do laboratório, sem oferecer shell. Os consoles seriais reais ficam no GNS3.
3. Mantenha o manifesto e a chave privada em uma pasta **0700** do usuário que executa Flask, no filesystem Linux e fora de qualquer repositório. Os dois arquivos exigem modo **0600** e a chave deve ficar ao lado do manifesto. Cada entrada declara `name` (S1 ou S2), `profile` (`ml-linux-switch`), `ip`, `port`, `username`, `serial`, `hostkey` (tipo e chave pública conferida) e `key_path` (caminho absoluto no backend). O bootstrap GNS3 produz esse formato. O portal rejeita identidades, pins ou endpoints repetidos.
4. Use um backend com conectividade explícita ao segmento de gerência. No convidado APP o segmento fornecido é `198.18.68.0/29` e os destinos são `198.18.68.2:830` e `.3:830`. Para um backend no Ubuntu com encaminhamentos dedicados, cadastre no manifesto os dois endpoints efetivamente alcançáveis e fixe as mesmas chaves de host lidas nos consoles. O transporte SSH permanece de ponta a ponta. Ajuste `NOC_MGMT_CIDR` ao enlace selecionado. O portal exige um prefixo de laboratório entre /24 e /32 e uma entrada privada para cada destino; os switches deste guia usam /29.
5. No **Bash do backend**, use o clone do Atlas e as dependências da raiz e de `noc/requirements.txt`. A mídia APP histórica contém o painel `noc.app`. Nesta revisão o Atlas Campus roda pelo módulo `campus.banca` no backend com um caminho de gerência até os convidados. O exemplo abaixo pressupõe dois encaminhamentos exclusivos, já preparados, da rede de loopback local para S1 e S2. O manifesto deve apontar para os sockets reais desse backend e para sua chave de automação matriculada. Ajuste os caminhos locais antes do primeiro uso e reutilize-os após reiniciar. Se o backend estiver conectado diretamente à gerência, use seu prefixo (no desenho fornecido, `198.18.68.0/29`) e os IPs dos convidados no manifesto.

```bash
export CAMPUS_LINUX_MANIFEST="$HOME/.local/share/atlas-galpao-banca/backend/targets.json"
export NOC_MGMT_CIDR=127.0.0.0/29
export CAMPUS_STATE_DIR="$HOME/.local/state/atlas-galpao"
export CAMPUS_LINUX_RUNTIME=gns3
python -m campus.banca --linux --porta 5241
```

O valor `gns3` identifica o runtime declarado pelo operador. Confirme o boot pelo controlador e o acesso ao console do convidado. O programa escuta exclusivamente em 127.0.0.1. Para a execução com Chrome no Windows e convidados GNS3, use o caminho de lançamento local preparado para o backend no WSL. A credencial SSH permanece no backend. O atalho de entrada ou o login do Atlas estabelece a sessão do navegador. A banca passa de coleta para backup e aplicação na mesma sessão.

## Ler, aplicar e conferir

| Ação no Atlas | Evidência e primeiro diagnóstico |
|---|---|
| Selecionar **Site**, **Galpão de laboratório**, S1 e **Ler equipamento** | `get-config running` fornece hostname, VLANs, admin e membros de porta. `get` fornece identificador virtual, estado operacional e contadores. O hello precisa anunciar `urn:ml:linux-switch`. Em falha, confira a inicialização do convidado, o endpoint, o pin e a chave matriculados. |
| Editar as três VLANs e gerar prévia | O patch enumera somente os caminhos YANG diferentes; a tabela informa o esperado e o observado, inclusive `VLAN_SEGURANÇA`. VLAN 1 fica protegida. A proposta não muda a associação das portas nem remove VLANs extras. |
| Aplicar o lote | O backend bloqueia os datastores, relê a identidade e a revisão e envia um único `edit-config` com o delta. Usa `candidate/validate/commit` quando anunciados e aceita escrita em running com `rollback-on-error` no agente fornecido. `get-config` e `get` independentes confirmam o resultado. Uma prévia obsoleta ou uma série divergente interrompe a operação. |
| Solicitar salvar | O backend compara startup com running e recusa persistir desvio alheio. Só após confirmar o running envia `copy-config running → startup` se houver diferença. Outra leitura confere a startup. Repetir a mesma proposta com startup já conforme gera zero edição e zero cópia. |
| Criar backup diretamente na aba **Backups** | O Atlas usa `get` para a identidade e `get-config` para o datastore escolhido. A resposta contém ID, horário UTC, fonte, bytes, identificador de sessão NETCONF e SHA-256. Nenhum XML é devolvido nesta ação. A leitura integral, quando solicitada em Operações, requer sessão autorizada. |
| Reabrir histórico após reiniciar o portal | Reuse o mesmo estado privado e cadastro. O Atlas identifica a caixa outra vez, lê o XML privado, recalcula o hash e só então lista a cópia. Compare o ID e SHA-256. **Comparar com a caixa** confronta hostname, VLANs e configuração de portas projetados do mesmo datastore; o estado da portadora e os contadores são telemetria em separado. |

## Correlacionar a tela e o console

Anote o instante UTC, o identificador da instância e o `netconf_session_id` da resposta da operação. Ele corresponde ao `session_id` do log saneado do próprio switch. O log registra autenticação por chave pública no subsistema NETCONF, nomes de RPCs, fonte/destino e resultado. A chave, a configuração XML e os conteúdos de credencial ficam fora dessa trilha.

No **console serial de S1**, os seguintes comandos leem apenas dados de laboratório. Em S2 use `mlnc-s2`. O ID da VLAN no `br0` demonstra presença no switch; as portas `swp1` e `swp2` demonstram a associação efetiva ao tráfego.

```sh
date -u
ip netns exec mlnc-s1 bridge vlan show
ip -n mlnc-s1 -d -j link show type vlan | python3 -c 'import json,sys; print([(r["ifname"],r["linkinfo"]["info_data"]["id"],r.get("ifalias")) for r in json.load(sys.stdin) if r["ifname"].startswith("mlv")])'
```

No **Bash do backend**, o caminho relativo à raiz privada segue `backups/<identidade>/<id>/<hostname>_<UTC>_<fonte>.xml`. O campo identidade deriva do endpoint, do perfil, do pin e da série observada. Para conferir uma cópia específica pelos metadados do operador, substitua os marcadores pelos valores da cópia e rode `sha256sum "$CAMPUS_STATE_DIR/backups/<identidade>/<id>/<arquivo>.xml"`. Guarde somente o recibo saneado na evidência. O XML, o cadastro, as chaves e os discos dos convidados permanecem privados.
