# Plano de automação — VPN IPsec FortiGate ↔ Palo Alto


O ensaio adicional em WSL2 ligou strongSwan a Libreswan com os endereços e seletores deste plano. Verificou o tráfego nos dois sentidos, a renovação da Child SA e a falha causada pela falta da rota de retorno. A execução com os appliances FortiGate e PAN-OS continua pendente. [Resultados, limites e reprodução](EVIDENCIA-VPN.md).

Parte 2 do desafio, pp. 4–5. Referências de configuração e CLI: **FortiOS 7.6.5** e **PAN-OS 11.2**, em firewalls independentes. A topologia, as configurações e os resultados abaixo são planejados. A execução depende de dois firewalls com acesso de gerenciamento e dois hosts de teste. A versão efetiva e o modelo de cada firewall devem constar nas evidências coletadas no laboratório.

## Topologia e endereçamento

```mermaid
flowchart LR
    A["Host A · 10.10.10.10"] --- F["FortiGate"]
    F ---|"WAN · 192.0.2.0/30"| P["Palo Alto"]
    F -.-|"IPsec · 169.255.1.0/30"| P
    P --- B["Host B · 10.20.20.10"]
```

As WANs compartilham um segmento L2 isolado. Reserve `169.255.1.0/30` ao laboratório isolado, conforme o enunciado. O gerenciamento SSH/HTTPS usa uma rede separada.

| Item | FortiGate | Palo Alto |
| --- | --- | --- |
| WAN local e contexto | `wan1` · `192.0.2.1/30` · VDOM `root`, VRF `0` | `ethernet1/1` IPv4 L3 · `192.0.2.2/30` · zona `WAN-ML`, `VR-ML`, `vsys1` |
| Peer IKE / destino externo do IPsec | `192.0.2.2`, via `wan1` | `192.0.2.1`, via `ethernet1/1` |
| LAN protegida e gateway do host | `10.10.10.0/24`, gateway `10.10.10.1` na interface `port2` | `10.20.20.0/24`, gateway `10.20.20.1` em `ethernet1/2` IPv4 L3, zona `LAN-ML`, `VR-ML` |
| Host de teste | A · `10.10.10.10/24` | B · `10.20.20.10/24` |
| Interface interna do túnel | `ml-pa` · `169.255.1.1`, IP local `/32` e Remote IP/Netmask `169.255.1.2/30` | `tunnel.10` · `169.255.1.2/30` · zona `VPN-ML`, `VR-ML`, `vsys1` |
| Rota estática pelo túnel | `10.20.20.0/24` via `ml-pa`, sem gateway explícito | `10.10.10.0/24` via `tunnel.10`, opção `Next Hop: None` em `VR-ML` |
| Tráfego de teste | `port2` ↔ `ml-pa` | `LAN-ML` ↔ `VPN-ML` |

O FortiGate usa a representação de interface ponto a ponto com IP local e `remote-ip`. O `/30` é a rede do enlace lógico. Os IPs desse enlace ficam fora dos seletores LAN ↔ LAN. O teste principal parte dos hosts e o plano opera sem Tunnel Monitoring no PAN-OS. A rota escolhe a interface de túnel, a política autoriza a sessão e o seletor determina qual Child SA protege os endereços internos.

## Propostas e seletores

| Fase e parâmetro | FortiOS 7.6.5 | PAN-OS 11.2 |
| --- | --- | --- |
| IKE, versão e modo | `phase1-interface` `ml-pa`, gateway estático, `ike-version 2` | IKE Gateway `ML-FGT`, `IKEv2 only mode`, peer estático, IPv4 |
| Autenticação | `authmethod psk`, `psksecret` obtida em tempo de execução | `Authentication: Pre-Shared Key`, mesmo valor injetado via API |
| Identidades IKE, tipo IPv4 | Local `192.0.2.1` com `localid-type address` e `localid` correspondente. Peer esperado `192.0.2.2`, conferido na negociação com o gateway estático | `Local Identification: 192.0.2.2` e `Peer Identification: 192.0.2.1`, ambos do tipo IP address |
| IKE, criptografia e integridade | `proposal aes256-sha256` | IKE Crypto `ML-IKE`: Encryption `aes-256-cbc`, Authentication `sha256` |
| IKE, PRF | `PRF_HMAC_SHA2_256`, associado a SHA-256 nessa proposta CBC | `PRF_HMAC_SHA2_256`, associado a `sha256` nessa proposta CBC |
| IKE, DH e lifetime | `dhgrp 20` (ECDH P-384), `keylife 28800` s | IKE Crypto `group20`, Key Lifetime `8 hours` |
| IKE, detecção de falha e transporte | DPD `on-idle`, NAT Traversal habilitado | IKEv2 Liveness Check e NAT Traversal habilitados |
| Child SA, protocolo e modo | `phase2-interface` `ml-pa-lans` vinculada a `ml-pa`, ESP em modo túnel | Auto Key IPsec Tunnel `ML-FGT-IPSEC`, modo Tunnel, associado a `ML-FGT` e `tunnel.10` |
| Child SA, criptografia e integridade | `proposal aes256-sha256` | IPsec Crypto `ML-ESP`: ESP `aes-256-cbc` + `sha256` |
| Child SA, PFS e lifetime | `pfs enable`, `dhgrp 20`, limite por tempo `3600` s | IPsec Crypto `group20`, Lifetime `1 hour`, Lifesize desabilitado |
| Child SA, seletor local | `src-subnet 10.10.10.0 255.255.255.0` | Proxy ID `ML-LANS`, Local `10.20.20.0/24` |
| Child SA, seletor remoto | `dst-subnet 10.20.20.0 255.255.255.0` | Proxy ID `ML-LANS`, Remote `10.10.10.0/24` |
| Child SA, protocolo interno | Qualquer (`protocol 0`) | Proxy ID Protocol `any` |

`src-subnet` e `dst-subnet` são locais ao ponto de vista do FortiGate. O PAN-OS configura o par espelhado em Proxy IDs, usado como Traffic Selectors em IKEv2. Se o FortiGate iniciar, `TSi` será `10.10.10.0/24` e `TSr` será `10.20.20.0/24`. Na direção contrária, os papéis de iniciador e respondedor se invertem. A política limita o laboratório a ICMP entre os hosts de teste mesmo com seletor de protocolo `any`.

Armazene a PSK em `vault://lab/mercado-livre/ipsec#psk` ou equivalente. Passe o segredo em memória com sessão de SSH sem gravação de comandos sensíveis ou requisição HTTPS sem log de corpo. A primeira Child SA pode usar o material de chave do `IKE_AUTH`. Confira também o rekey da Child SA, quando `CREATE_CHILD_SA` permite observar a troca DH de PFS. Os lifetimes comandam a renovação local das SAs em cada peer.

## Ferramentas e ordem de execução

| Firewall | Mecanismo principal e operações | Alternativas |
| --- | --- | --- |
| FortiGate | REST CMDB sobre HTTPS com token restrito ao VDOM para a configuração. SSH com Netmiko (`fortinet`) e chave do host validada para consultar SAs, encaminhamento e contadores. Exporte backup pela interface ou via `execute backup config` para destino SFTP protegido. | A CLI pelos mesmos objetos permite executar o plano quando o perfil de API da build não expõe um campo. FortiManager atende inventário e instalação em frota. |
| Palo Alto | XML API sobre HTTPS com certificado validado e chave em `X-PAN-KEY`. Usar `type=config` com `get` para candidate e `show` para running. Usar `set`, `edit` e `delete` no XPath do objeto. Usar `type=export`, `category=configuration` para backup e `type=op` para estado operacional. | SDK `pan-os-python` ou automação centralizada por Panorama. REST para endpoints suportados, mantendo a XML API para o commit. |

1. **Pré-validar.** Registre versões, interfaces, VDOM/VRF, VSYS/virtual router, nomes, rotas, políticas, NAT e SAs existentes. Configure WAN/LAN e gateways dos hosts pelo console no laboratório novo. Confirme conectividade dos peers pelo segmento WAN antes de montar a VPN. Preveja UDP/500, UDP/4500 e ESP (protocolo IP 50) no caminho WAN. Sem NAT entre os gateways, espera-se ESP nativo no data plane. Compare candidate com running no PAN-OS. Se a candidate contiver alterações de terceiros, preserve-as e só prossiga com uma operação de commit de escopo confirmado.
2. **Salvar e calcular diferenças.** Exporte a configuração inicial de cada firewall para armazenamento restrito e confira o artefato. Grave um manifesto dos objetos exclusivos do desafio, o estado anterior e a ordem das regras. Identifique colisões de nomes, rotas e IDs antes da primeira escrita. No PAN-OS, confirme os XPaths pelo API Browser do dispositivo e trate `status="error"` no XML como falha, mesmo com resposta HTTP 200. Após cada operação, releia o objeto e registre o delta. A segunda execução deve reaproveitar objetos equivalentes. Grave metadados e versões do segredo, com PSK, tokens e backups brutos fora do Git.
3. **Preparar a candidate no Palo Alto.** Crie os objetos de endereço das LANs e dos hosts, os perfis `ML-IKE` e `ML-ESP`, a zona `VPN-ML` e a interface `tunnel.10` no `VR-ML`. Crie o IKE Gateway `ML-FGT`, o IPsec Tunnel `ML-FGT-IPSEC` e o Proxy ID `ML-LANS`. Adicione a rota de retorno e duas políticas, `LAN-ML → VPN-ML` para B → A e `VPN-ML → LAN-ML` para A → B, com aplicação `ping`, serviço `application-default` e log ao final. Revise o NAT pelo primeiro casamento. Se uma regra de NAT mais ampla atingir esses fluxos, inclua acima dela uma exceção específica para os endereços e zonas afetados, com tradução de origem e destino `None`. Confira se as regras de segurança e NAT do desafio precedem regras conflitantes. Valide a candidate e confira o diff antes do commit.
4. **Preparar o FortiGate.** Crie os objetos de endereço e `phase1-interface` em `wan1`, depois numere a interface lógica gerada. Crie `phase2-interface` com os seletores e mantenha as rotas explícitas do plano, sem adição automática de rota pelo seletor. Prepare a rota via `ml-pa` e as duas políticas `port2 → ml-pa` e `ml-pa → port2`, com endereços dos hosts, serviço `PING`, registro de tráfego e SNAT desabilitado. O plano usa NAT por política. Se Central NAT já estiver ativo, preserve o modo e revise a tabela central para que esses pares de origem e destino atravessem sem tradução. Mantenha as duas políticas próprias desabilitadas durante a preparação e confira a ordem das regras existentes. As alterações aceitas pelo FortiOS entram na configuração ativa conforme os blocos são gravados. Confirme `cfg-save automatic` na pré-validação para o fluxo de persistência descrito.
5. **Ativar e confirmar.** Envie `type=commit` com `cmd=<commit></commit>` no PAN-OS para uma candidate exclusiva da mudança. Com outras mudanças pendentes, use `action=partial` e `cmd=<commit><partial><admin><member>ADMIN</member></admin></partial></commit>` somente se o diff confirmar que a conta `ADMIN` contém toda a mudança do desafio e que as dependências do commit estão nesse mesmo escopo ou já estão ativas. A resposta de enfileiramento fornece um `jobid`. Consulte `type=op` com `cmd=<show><jobs><id>JOB_ID</id></jobs></show>` até obter `status=FIN` e `result=OK`, ou use `show jobs id <id>`. Revise avisos e releia a configuração ativa. Se a API indicar ausência de alterações, compare running ao estado desejado. Depois habilite as duas políticas FortiGate, releia o estado e gere tráfego de teste. Trate timeout de consulta como estado incerto e continue conferindo o mesmo job antes de reenviar qualquer commit.
6. **Aceitar ou compensar.** Guarde o diff final, o ID e o resultado do commit, as SAs e os deltas dos contadores, com data/hora UTC e endereços do teste. Aceite quando houver rota WAN e LAN correta, Child SA com o par espelhado, tráfego bidirecional entre os hosts e contadores de envio/recepção coerentes. Se for possível manter o laboratório ativo durante o lifetime, valide continuidade durante o primeiro rekey da Child SA e registre o novo SPI.

### Falha parcial e rollback

- **FortiGate preparado e commit PAN-OS falhou.** Preserve erros e avisos do job e mantenha as políticas FortiGate do teste desabilitadas. Releia candidate e running. Corrija e retome a partir do primeiro delta pendente ou reverta as edições identificadas na candidate e no FortiGate. Confirme o estado do job antes de decidir.
- **PAN-OS ativo e a ativação FortiGate falhou.** Preserve o commit e releia o FortiGate. Se o estado parcial puder ser corrigido na mesma janela, retome somente as operações ainda pendentes. Se a janela se encerrar ou a aceitação falhar, desabilite as políticas próprias já habilitadas e aplique o diff inverso nos dois lados. O rollback do running no PAN-OS exige novo commit confirmado.
- **Ordem do diff inverso.** Remova ou restaure políticas, exceções de NAT e rotas próprias. Depois solte o vínculo de túnel, seletores/Phase 2, perfis ou gateway IKE e recupere objetos ou interfaces pertencentes à mudança. Compare o estado atual com o manifesto antes de cada inversão para detectar edições concorrentes. Preserve objetos compartilhados. Use a restauração integral do backup como contingência autorizada com acesso por console. Confirme ao final as rotas, regras, conectividade prévia e ausência das SAs exclusivas do teste.

## Como materializar o plano pelas APIs

Use o console das VMs apenas para o bootstrap da gerência separada. Na estação de automação, inventarie o IP de gerência e o certificado de cada firewall antes da primeira chamada. As WANs do desenho servem para os peers IKE. No hypervisor, ligue as duas WANs ao mesmo segmento privado sem uplink, cada LAN ao seu host e a gerência a um quarto segmento. Desative a redistribuição de rotas nesses contextos. Em particular, mantenha `169.255.1.0/30` no enlace do exercício. O espaço IPv4 link-local padronizado é `169.254.0.0/16`. Com os seletores do plano, sondas entre os dois IPs do túnel ficam fora da Child SA.

Os nomes `wan1`, `port2`, `ethernet1/1` e `ethernet1/2` pressupõem portas dedicadas, livres e com o cabeamento indicado. Se o modelo FortiGate-VM enumerar a WAN como `port1`, substitua `wan1` por essa porta em todas as operações do inventário, da configuração e dos testes. O PAN-OS usa o mecanismo de roteamento clássico, um VSYS e o virtual router `VR-ML`. Antes de mover uma porta de zona, switch de hardware ou roteador existente, identifique os consumidores e escolha portas livres de laboratório. Não execute esta sequência em interfaces de gerência.

### FortiGate • REST CMDB no VDOM root

O cliente usa HTTPS com a CA da gerência, cabeçalhos `Authorization: Bearer <token em memória>` e `Content-Type: application/json`. Use uma conta REST com origem de gerência limitada e permissões para esses recursos do VDOM. O prefixo das linhas abaixo é `/api/v2/cmdb/`. Acrescente `?vdom=root` a cada URI e codifique a chave de caminho. O cadastro usa `POST` na coleção, a leitura usa `GET` e a atualização usa `PUT` na entrada identificada pela chave. `DELETE` na entrada só se aplica à compensação de objetos criados nesta execução. Os exemplos descrevem os campos do modelo de dados; confirme suas representações no esquema da build ou na referência REST do FNDN. O guia público da versão remete ao FNDN para esse catálogo. [Conta REST no FortiOS 7.6.5](https://docs.fortinet.com/document/fortigate/7.6.5/administration-guide/399023/rest-api-administrator) · [Métodos HTTP da Fortinet](https://community.fortinet.com/fortigate-3/technical-tip-about-rest-api-97302)

| Ordem | Coleção ou entrada CMDB | Campos que formam o delta |
| --- | --- | --- |
| 1 | `system/interface/wan1` e `system/interface/port2` | `GET` das portas. Na VM nova, `PUT` com modo estático e `ip` respectivamente `192.0.2.1 255.255.255.252` e `10.10.10.1 255.255.255.0`. Conserve os atributos de acesso administrativo da gerência. |
| 2 | `firewall/address`, chave `name` | Quatro objetos `ipmask`. `ML-LANA` e `ML-LANB` para as redes /24 da tabela, `ML-HOSTA` e `ML-HOSTB` para os IPs dos hosts com máscara `255.255.255.255`. |
| 3 | `vpn.ipsec/phase1-interface`, chave `ml-pa` | `type=static`, `interface=wan1`, `local-gw=192.0.2.1`, `remote-gw=192.0.2.2`, `ike-version=2`, `authmethod=psk`, `psksecret` injetado, `localid-type=address`, `localid=192.0.2.1`, `proposal=aes256-sha256`, `dhgrp=20`, `keylife=28800`, `dpd=on-idle`, `nattraversal=enable`, `add-route=disable`. Compare candidatos com a mesma identidade de peer e registre os IDs observados no IKE_AUTH. |
| 4 | `system/interface/ml-pa` | `GET` da interface gerada pela Phase 1, depois `PUT` de `ip="169.255.1.1 255.255.255.255"` e `remote-ip="169.255.1.2 255.255.255.252"`. Releia ambos os campos. |
| 5 | `vpn.ipsec/phase2-interface`, chave `ml-pa-lans` | `phase1name=ml-pa`, `encapsulation=tunnel-mode`, `proposal=aes256-sha256`, `pfs=enable`, `dhgrp=20`, `keylife-type=seconds`, `keylifeseconds=3600`, `src-subnet="10.10.10.0 255.255.255.0"`, `dst-subnet="10.20.20.0 255.255.255.0"`, `protocol=0`. |
| 6 | `router/static`, chave numérica `seq-num` | Reserve uma sequência livre no manifesto. `dst="10.20.20.0 255.255.255.0"`, `device=ml-pa`, sem próximo salto explícito. Procure a rota por prefixo e interface antes de criá-la. |
| 7 | `firewall/policy`, chave numérica `policyid` | Reserve dois IDs livres. `ML-A-B` usa interfaces `port2` para `ml-pa`, objetos `ML-HOSTA` para `ML-HOSTB`. `ML-B-A` inverte os dois pares. Use `action=accept`, `schedule=always`, `service=PING`, `nat=disable`, `logtraffic=all` e inicialmente `status=disable`. Interfaces, endereços e serviços são listas de objetos com chave `name`. |

Exemplo de criação do objeto A, se a leitura prévia comprovar ausência. Uma entrada idêntica dispensa escrita. Uma colisão de nome com uso alheio exige escolher outro nome e atualizar as referências do plano.

```http
POST /api/v2/cmdb/firewall/address?vdom=root
Content-Type: application/json

{"name":"ML-HOSTA","type":"ipmask","subnet":"10.10.10.10 255.255.255.255"}
```

O cliente deve verificar HTTP, `status` e `http_status` quando presentes, o VDOM e o `mkey` devolvido. Um timeout depois do envio exige `GET` da chave antes de tentar criar novamente. Registre apenas chave, revisão, código e campos não sensíveis comparados. Confira o modo de gravação efetivo na CLI com `show full-configuration system global` no contexto global, campo `cfg-save`. O modo `automatic` é a premissa deste fluxo. Em modo manual, acorde o escopo de gravação antes de usar `execute cfg save`, pois ele inclui outras mudanças pendentes. Confira a disposição das regras por ordem de avaliação. Em um laboratório com NAT central, confira também `firewall/central-snat-map` antes de liberar tráfego. Depois do commit PAN-OS confirmado, `PUT` de `{"status":"enable"}` em cada uma das duas políticas próprias, com releitura individual.

### Palo Alto • XML API da candidate no firewall

Envie as requisições com HTTPS, CA validada e `X-PAN-KEY`. O transporte é `POST /api/` com campos de formulário codificados por uma biblioteca HTTP. Em `type=config`, `get` lê a candidate, `show` lê a configuração ativa e `set` acrescenta o elemento no XPath pai. Para atualizar um valor já presente, faça `edit` no XPath exato da folha enviando o elemento completo dessa folha. Um `edit` de um ramo inteiro substitui seu conteúdo. Use uma biblioteca XML para serializar valores, inclusive a PSK. Conserve a ordem anterior das regras no manifesto. [Operações de configuração da XML API](https://docs.paloaltonetworks.com/ngfw/api/pan-os-xml-api-request-types-and-actions/configuration-api)

Nas tabelas, expanda `D` para `/config/devices/entry[@name='localhost.localdomain']`, `N` para `D/network` e `V` para `D/vsys/entry[@name='vsys1']`. Confira o nome de dispositivo no API Browser local antes de expandir. A operação sobre cada coleção abaixo é `action=set`, com um `element=<entry name="…">…</entry>` por objeto ausente. Uma folha `member` representa um item da lista. No inventário, associe a porta física ao VSYS e ao roteador corretos.

| Ordem | XPath pai | Elementos e referências |
| --- | --- | --- |
| 1 | `N/interface/ethernet` e `N/interface/tunnel/units` | Na porta dedicada `ethernet1/1`, use `layer3/ip/entry[@name='192.0.2.2/30']`; em `ethernet1/2`, `10.20.20.1/24`. Crie `tunnel.10` com `ip/entry[@name='169.255.1.2/30']`. |
| 2 | `V/import/network/interface`, `N/virtual-router` e `V/zone` | Importe cada interface como `<member>nome</member>` onde a configuração do VSYS exigir. Associe as três ao `VR-ML` em `interface/member`. Cada zona recebe sua interface em `network/layer3/member`. Use os pares WAN-ML e ethernet1/1, LAN-ML e ethernet1/2, VPN-ML e tunnel.10. |
| 3 | `V/address` | Objetos `ML-LANA`, `ML-LANB`, `ML-HOSTA`, `ML-HOSTB` com folha `ip-netmask`, respectivamente `10.10.10.0/24`, `10.20.20.0/24`, `10.10.10.10/32`, `10.20.20.10/32`. |
| 4 | `N/ike/crypto-profiles/ike-crypto-profiles` | Entrada `ML-IKE`. Folhas `encryption/member=aes-256-cbc`, `hash/member=sha256`, `dh-group/member=group20`, `lifetime/hours=8`. |
| 5 | `N/ike/crypto-profiles/ipsec-crypto-profiles` | Entrada `ML-ESP`. `esp/encryption/member=aes-256-cbc`, `esp/authentication/member=sha256`, `dh-group=group20`, `lifetime/hours=1`. |
| 6 | `N/ike/gateway` | Entrada `ML-FGT`. `local-address/interface=ethernet1/1` (único IPv4), `peer-address/ip=192.0.2.1`. Em `local-id` e `peer-id` use folhas `type=ipaddr` e `id` com IPs `192.0.2.2` e `192.0.2.1`, respectivamente. `authentication/pre-shared-key/key` recebe a PSK em memória. `protocol/version=ikev2`, `protocol/ikev2/ike-crypto-profile=ML-IKE`, `protocol/ikev2/dpd/enable=yes`, `protocol-common/nat-traversal/enable=yes`. |
| 7 | `N/tunnel/ipsec` | Entrada `ML-FGT-IPSEC`. Use o elemento XML abaixo. A interface numerada permite o roteamento e o Proxy ID delimita os IPs internos da Child SA. |
| 8 | `N/virtual-router/entry[@name='VR-ML']/routing-table/ip/static-route` | Entrada `ML-ROTA-A`. `destination=10.10.10.0/24`, `interface=tunnel.10`. Deixe sem próximo salto explícito. |
| 9 | `V/rulebase/security/rules` | `ML-A-B` usa `from/member=VPN-ML`, `to/member=LAN-ML`, `source/member=ML-HOSTA`, `destination/member=ML-HOSTB`. `ML-B-A` inverte zonas e objetos. Em ambas, `application/member=ping`, `service/member=application-default`, `action=allow` e `log-end=yes`. |
| 10 | `V/rulebase/nat/rules` | Somente quando uma tradução mais ampla atingir o fluxo, crie antes dela uma regra de isenção para o sentido afetado. Defina `from/member`, `to/member`, `source/member` e `destination/member` como no sentido testado, `service=any`; deixe ausentes `source-translation` e `destination-translation`. Valide a ordem das regras com `action=get`. Para reposicionar uma entrada própria use `action=move`, `where=before`, `dst=<nome da regra conflitante>` e XPath da entrada própria. |

Elemento de `set` para o túnel IPsec, já com o par de seletores do ponto de vista do PAN-OS.

```xml
<entry name="ML-FGT-IPSEC">
  <tunnel-interface>tunnel.10</tunnel-interface>
  <auto-key>
    <ike-gateway><entry name="ML-FGT"/></ike-gateway>
    <ipsec-crypto-profile>ML-ESP</ipsec-crypto-profile>
    <proxy-id>
      <entry name="ML-LANS">
        <local>10.20.20.0/24</local>
        <remote>10.10.10.0/24</remote>
        <protocol><any/></protocol>
      </entry>
    </proxy-id>
  </auto-key>
</entry>
```

Para testar a montagem de um XPath, a leitura ativa de um único host usa os campos `type=config`, `action=show` e `xpath=/config/devices/entry[@name='localhost.localdomain']/vsys/entry[@name='vsys1']/address/entry[@name='ML-HOSTA']`. Na CLI PAN-OS, inspecione `show config diff` no modo operacional. Entre em `configure`, valide com `validate full` e acompanhe o job devolvido. A validação e o commit têm IDs próprios. Confirme o diff exclusivo e aguarde `FIN/OK` na validação antes de disparar o commit da etapa 5. No retorno XML do commit, recolha `/response/result/job`; no acompanhamento operacional, compare `/response/result/job/status` e `/response/result/job/result` e registre `details`/avisos sanitizados. [Hierarquia PAN-OS 11.2](https://docs.paloaltonetworks.com/ngfw/pan-os-cli-quick-start/cli-command-hierarchy/pan-os-11-2-configure-cli-command-hierarchy) · [Validação pela CLI](https://knowledgebase.paloaltonetworks.com/KCSArticleDetail?id=kA10g000000CljcCAC) · [Commit e consulta do job](https://docs.paloaltonetworks.com/ngfw/api/pan-os-xml-api-request-types-and-actions/commit)

## Validação operacional planejada

Execute as consultas no contexto correto. Primeiro salve contadores e logs, depois gere um lote curto de pings A → B e outro B → A. O segundo confirma que a política permite iniciação na outra direção. As respostas de cada ping usam a sessão stateful. Alguns diagnósticos de IKE/IPsec exibem material de chave. Retenha os originais em acesso restrito e publique somente os campos sanitizados necessários.

| Verificação | FortiGate | Palo Alto | Expectativa e ação se divergir |
| --- | --- | --- | --- |
| Configuração ativa e versão | `get system status`, `show vpn ipsec phase1-interface`, `show vpn ipsec phase2-interface`, `show system interface` e `show router static` | `show system info` e XML API `type=config&action=show` nos XPaths dos perfis, interface, gateway, túnel, rota e regras | Compare campos efetivos com as tabelas. Ache o primeiro objeto incompleto ou o commit pendente antes de testar negociação. |
| Underlay / alcance do peer | `get router info routing-table details 192.0.2.2`. Faça o ping de diagnóstico com `execute ping-options source 192.0.2.1` e `execute ping 192.0.2.2`, seguido de `execute ping-options reset` | `show routing route` e ping de diagnóstico com `ping source 192.0.2.2 host 192.0.2.1` | Rota WAN conectada. Valide ICMP se habilitado nas interfaces de destino. Se ICMP estiver filtrado, comprove ida e volta do IKE com captura WAN limitada a `192.0.2.1` ↔ `192.0.2.2` e UDP/500 ou 4500. Se faltar ida ou volta, verifique L2, máscara, filtros WAN e origem usada. |
| IKE SA | `diagnose vpn ike gateway list name ml-pa` | `show vpn ike-sa gateway ML-FGT` | IKEv2 estabelecido com IPs WAN esperados e proposta prevista. Sem SA, correlacione alcance, proposta/DH, ID e erro de autenticação nos logs VPN/sistema. |
| Child SA e seletores | `diagnose vpn tunnel list name ml-pa`, campos `proxyid`, `src`/`dst` e SPI de ida e volta | `show vpn ipsec-sa`, `show vpn flow name ML-FGT-IPSEC` e consulta do Proxy ID ativo via XML API | Child SA ativa com seletores LAN espelhados e SPIs de entrada e saída. Com IKE ativo e Child SA ausente após tráfego elegível, compare seletores, proposta ESP e PFS. |
| Rota protegida e encaminhamento | `get router info routing-table details 10.20.20.10`. Consulte `diagnose ip route list` se precisar conferir a tabela do kernel | `show routing route` e `show routing fib virtual-router VR-ML` | LAN remota via túnel, LAN própria via porta LAN. Com rota divergente, confira destino, preferência, interface e contexto antes de alterar políticas. |
| Política e NAT | `show firewall policy` e Forward Traffic com sessão, ID da regra, IPs e eventual tradução. Em Central NAT, confira as regras ativas da tabela central | `show running nat-policy` e os testes de regra abaixo. Monitor → Traffic com regra, zonas, ação e campos de NAT | Regra esperada e endereços internos preservados. Ao ver deny ou tradução, confira ordem, zona, prefixo e campos de tradução na regra correspondente. O teste de regra é previsão. O registro de tráfego confirma a sessão observada. |
| Encapsulamento e desencapsulamento | `diagnose vpn tunnel list name ml-pa`, deltas `enc:pkts` e `dec:pkts` do seletor | `show vpn flow name ML-FGT-IPSEC`, deltas de encapsulamento e desencapsulamento | Os quatro contadores devem subir durante a janela do teste. Compare direção e SPI. Se o transmissor encapsular e o receptor não desencapsular, verifique trânsito ESP/NAT-T, SPI e erros de recepção. |

No PAN-OS, verifique o casamento de regras para A → B e repita invertendo zonas e IPs para B → A.

```text
test security-policy-match from VPN-ML to LAN-ML source 10.10.10.10 destination 10.20.20.10 protocol 1 application ping
test nat-policy-match from VPN-ML to LAN-ML source 10.10.10.10 destination 10.20.20.10 protocol 1
```

Os comandos `show`, `get` e `diagnose` listados são consultas. Os pings são sondas ativas e `execute ping-options` ajusta os parâmetros do diagnóstico. Se for necessária captura, limite por endpoints, protocolo e duração. Registre os contadores antes da coleta e considere que o offload por hardware pode reduzir a visibilidade de um debug de fluxo por software no FortiGate.

## Packet walk e alertas

1. **Ida na LAN A.** `10.10.10.10` envia ICMP Echo Request a `10.20.20.10` pela porta LAN do FortiGate. O FortiGate usa `ml-pa` pela rota remota, permite a sessão pela regra `port2 → ml-pa`, preserva os IPs internos e casa o pacote ao seletor LAN A ↔ LAN B.
2. **Ida na WAN e LAN B.** O FortiGate cifra com o SPI de saída da Child SA, encapsula com origem `192.0.2.1` e destino `192.0.2.2` e incrementa encapsulamento. O Palo Alto reconhece o SPI, autentica e desencapsula. O pacote interno ingressa logicamente em `VPN-ML`, casa com a política `VPN-ML → LAN-ML` e sai em `ethernet1/2` para B.
3. **Volta.** B usa `10.20.20.1` como gateway e responde pela sessão estabelecida. O Palo Alto usa a rota de `10.10.10.0/24` via `tunnel.10`, com outro SPI na direção oposta. O FortiGate desencapsula e entrega o Echo Reply a A pela LAN. Compare o aumento de `enc` no emissor com o de `dec` no receptor, em cada sentido.

| Equipamento e fase | Esperado | Observado no exemplo hipotético | Ação do alerta |
| --- | --- | --- | --- |
| FortiGate e Palo Alto · Child SA | IKEv2 ativa e Child SA com LANs espelhadas após a sonda elegível | IKE estabelecida, nenhuma Child SA para o par de LANs | Emitir `vpn.child_sa_ausente` com peers WAN, seletores esperados e SA observada. Conferir Proxy ID/Phase 2, proposta ESP e log de negociação. |
| FortiGate e Palo Alto · retorno LAN B → LAN A | Com `enc_FGT` e `dec_PAN` em alta na ida, `enc_PAN` e `dec_FGT` também sobem | Ambas as SAs ativas, `enc_FGT +5` e `dec_PAN +5`, `enc_PAN 0` e `dec_FGT 0` na janela | Emitir `vpn.sem_retorno` com direção, deltas e horário. Conferir regra/log no Palo Alto, entrega a B, resposta de B e rota/encaminhamento de volta. Se `enc_PAN` subir com `dec_FGT` parado, concentrar a coleta na WAN e no recebimento IPsec do FortiGate. |

O alerta deve identificar a execução, os equipamentos, o túnel, a etapa, o horário UTC, o esperado, o observado e a referência à evidência sanitizada. Registre falha de coleta como estado indeterminado. Para fechar a pendência do laboratório, aplique a sequência com FortiOS 7.6.5 e PAN-OS 11.2 acessíveis, execute as sondas pelos hosts e guarde essas evidências junto aos diffs e ao resultado do commit.

### Localizar a primeira perda com três sondas

Registre data/hora UTC, IPs, VR/VDOM, SPI e contadores **antes e depois**. Em um host Linux A execute `ping -n -c 3 -W 1 10.20.20.10`. Em B execute `ping -n -c 3 -W 1 10.10.10.10` em uma segunda janela de coleta, depois que a primeira terminar. Em um host Windows use `ping -n 3 -w 1000 <IP remoto>`. Use as interfaces LAN como origem dos hosts. Para isolar o retorno de uma única solicitação, siga a mesma combinação de IPs e o par ICMP identificador/sequência na LAN A e na LAN B. Exemplo privado na interface dedicada do host B Linux com `sudo tcpdump -n -c 6 -i <interface-LAN-B> 'icmp and host 10.10.10.10 and host 10.20.20.10'`, com interrupção manual ao fim da janela se o lote não completar.

| Sintoma | Consulta e campo observado | Resultado esperado | Primeiro diagnóstico e ação |
| --- | --- | --- | --- |
| WAN sem alcance | FortiGate `get system arp`, `get router info routing-table details 192.0.2.2`; PAN `show arp all`, `test routing fib-lookup ip 192.0.2.1 virtual-router VR-ML`. Compare MAC do peer, prefixo conectado e interface de saída. | Resolução ARP nos dois peers, saída por `wan1` e `ethernet1/1`. Durante IKE, requisição e resposta na WAN. | Sem ARP, confira interligação L2, VLAN do hypervisor, máscara e link. Com ARP e IKE sem resposta, examine as WANs para identificar onde para UDP/500 ou UDP/4500; verifique filtros locais e IP de escuta do gateway. ICMP pode depender do perfil de gerenciamento. |
| IKE estabelecida sem Child SA | FortiGate `diagnose vpn ike gateway list name ml-pa` e `diagnose vpn tunnel list name ml-pa`; PAN `show vpn ike-sa gateway ML-FGT`, `show vpn ipsec-sa tunnel ML-FGT-IPSEC`. Compare versão, estado IKE, número de Child SAs, TSi/TSr, ESP/PFS e SPI. Confira no PAN-OS a candidate com `get` e o objeto ativo com `show` em `N/tunnel/ipsec/entry[@name='ML-FGT-IPSEC']`. | Após ping elegível e política habilitada, IKEv2 estabelecida e SPIs de entrada e saída válidos. Seletores locais em um peer são remotos no outro. | Confirme que o pacote do host alcança a rota e a regra de saída. Em rejeição `TS_UNACCEPTABLE`, confronte máscaras e sentido; em rejeição de proposta compare algoritmos, integridade, grupo de PFS no rekey e tipo de encapsulamento. Corrija apenas o campo divergente, confirme o commit quando aplicável e repita a negociação. |
| SAs ativas, ida chega ao PAN e a volta não é encapsulada | Durante A → B, compare `enc:pkts` no FGT, encaps/decaps em `show vpn flow name ML-FGT-IPSEC` no PAN e `dec:pkts` no FGT. No PAN confira Monitor → Traffic por origem, destino, regra, ação, IP traduzido, bytes em ambos os sentidos e interfaces. Observe Echo Request/Reply na LAN B. | FGT encapsula, PAN desencapsula, B recebe e responde, PAN encapsula e FGT desencapsula. Endereços internos preservados. | Com requisição ausente em B, verifique regra VPN-ML → LAN-ML, FIB para B e ARP de B. Com requisição presente e sem reply no host, verifique filtro ICMP local e gateway `10.20.20.1`. Se o reply chega ao firewall mas o PAN não encapsula, confira a sessão, o endereço de retorno após NAT e a FIB para `10.10.10.10` por `tunnel.10`. |
| SAs ativas, PAN encapsula a volta, FGT não a entrega | Compare o incremento de encaps no PAN com decaps no FGT e correlacione SPI de saída PAN com SPI de entrada FGT. Consulte a regra/sessão no FGT, ARP de A e captura curta junto à LAN A. | O retorno cruza a WAN por ESP ou UDP/4500 conforme a negociação e chega como Echo Reply a A. | Sem decaps no FGT, localize o pacote externo nas duas WANs e examine recepção ESP, SPI e erros de autenticação/replay. Com decaps e sem chegada a A, concentre a coleta na entrega interna do FGT, vizinhança LAN e firewall do host A. |

Registre em evidência pública somente os campos indispensáveis ao diagnóstico. O backup, o XML completo do gateway e os diagnósticos brutos de SAs ficam no armazenamento privado. O critério de aceitação é observar cada teste iniciado nos dois hosts e o percurso correspondente. Os comandos, resultados esperados e deltas hipotéticos deste documento ainda precisam ser medidos no par de firewalls.

## Referências oficiais

- Fortinet · FortiOS 7.6.5 — [VPN site-to-site com PSK e verificação](https://docs.fortinet.com/document/fortigate/7.6.5/administration-guide/913287/basic-site-to-site-vpn-with-pre-shared-key), [CLI `phase1-interface`](https://docs.fortinet.com/document/fortigate/7.6.5/cli-reference/305883427/config-vpn-ipsec-phase1-interface) e [backup](https://docs.fortinet.com/document/fortigate/7.6.5/administration-guide/702257).
- Fortinet — [endereço local e remoto da interface IPsec](https://community.fortinet.com/fortigate-3/technical-tip-configure-an-ip-address-on-an-ipsec-tunnel-interface-95348), [grupos DH no FortiOS 7.6.5](https://community.fortinet.com/fortigate-3/understanding-ipsec-dh-group-compatibility-and-default-changes-in-fortios-7-6-5-231082), [consultas de rota](https://community.fortinet.com/fortigate-3/technical-tip-fortigate-routing-debug-commands-177121) e [limites da coleta de fluxo](https://docs.fortinet.com/document/fortigate/7.6.5/administration-guide/54688/debugging-the-packet-flow).
- Palo Alto Networks · PAN-OS 11.2 — [IKE Gateway](https://docs.paloaltonetworks.com/ngfw/help/11-2/network/network-network-profiles/network-network-profiles-ike-gateways/ike-gateway-general-tab), [IKE Crypto](https://docs.paloaltonetworks.com/ngfw/help/11-2/network/network-network-profiles/network-network-profiles-ike-crypto), [IPsec Crypto](https://docs.paloaltonetworks.com/ngfw/help/11-2/network/network-network-profiles/network-network-profiles-ipsec-crypto) e [NAT Policy Match](https://docs.paloaltonetworks.com/ngfw/help/11-2/device/device-troubleshooting/nat-policy-match).
- Palo Alto Networks — [VPN com rota estática](https://docs.paloaltonetworks.com/network-security/ipsec-vpn/administration/site-to-site-vpn-quick-configs/site-to-site-vpn-with-static-routing), [Traffic Selectors IKEv2](https://docs.paloaltonetworks.com/network-security/ipsec-vpn/administration/set-up-site-to-site-vpn/set-up-an-ike-gateway/configure-ikev2-traffic-selectors), [CLI para diagnóstico de VPN](https://docs.paloaltonetworks.com/network-security/ipsec-vpn/administration/troubleshooting/troubleshooting-site-to-site-vpn-issues-using-cli) e [CLI de rede](https://docs.paloaltonetworks.com/ngfw/pan-os-cli-quick-start/cli-cheat-sheet-networking).
- Palo Alto Networks — [consulta e edição via XML API](https://docs.paloaltonetworks.com/ngfw/api/pan-os-xml-api-request-types-and-actions/configuration-api), [exportação via XML API](https://docs.paloaltonetworks.com/ngfw/api/pan-os-xml-api-request-types-and-actions/export-files-api), [commit e acompanhamento de job](https://docs.paloaltonetworks.com/ngfw/api/pan-os-xml-api-request-types-and-actions/commit) e [rollback de configuração](https://docs.paloaltonetworks.com/ngfw/administration/firewall-administration/manage-configuration-backups/revert-firewall-configuration-changes).
- IETF · [RFC 7296 — IKEv2, Traffic Selectors e rekey](https://www.rfc-editor.org/rfc/rfc7296.html).
