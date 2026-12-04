# Aceite do Site Demo Cisco

**Resultado do inventário de 3 de dezembro de 2026.** O Site Demo Cisco requer três switches Cisco L2 e um roteador Cisco L3. O inventário encontrou **0 de 4** em execução nos runtimes de laboratório consultados. Os quatro papéis e os três cabos passaram na validação estática dos perfis GNS3. Boot, identidade, CLI, portas, backup integral e persistência em IOS continuam pendentes nos quatro equipamentos.

## Histórico da porta 5241 antes da integração

| Ponto observado | Resultado do preflight | Recibo privado |
|---|---|---|
| Chrome/Windows → WSL | `127.0.0.1:5241` retornou HTTP 200 e HTML Atlas Campus. O listener Windows era `wslrelay` em loopback. Nenhum listener em 5192 nessa coleta. | `preflight-5241-windows.json` |
| Backend e estado | O processo Python da 5241 executava `-m campus.banca --linux --porta 5241` no checkout `atlas-galpao-banca`. O inventário vinha de `backend/targets.json` no diretório privado de matrícula. O estado e os históricos residiam no diretório de `CAMPUS_STATE_DIR`. O arquivo opcional `catalog.json` estava ausente. | `preflight-compute.json` |
| Frontend | Em 21:54 UTC, o SHA-256 dos seis assets HTTP conferidos coincidiu com o arquivo equivalente em `campus/static/`. Cinco correspondiam ao Git da base `0b02b1d88337af14150c9f28afb0b6fe157555b6`. `campus.js` já refletia a edição em andamento. O processo Python havia iniciado antes dessa coleta. | `preflight-5241-windows.json` |
| Localidade inicial | `/api/scenario` indicou `mode=linux`, um galpão, S1 e S2 por NETCONF sobre SSH e um enlace declarado `S1 swp2 ↔ S2 swp2`. | `preflight-5241-windows.json` |

Para repetir o diagnóstico no Windows, abra o atalho do Atlas, confira o site selecionado e rode `Invoke-RestMethod 'http://127.0.0.1:5241/api/scenario'`. No compute do backend, `ss -lntp 'sport = :5241'` identifica o PID. Confira `/proc/<PID>/cwd`, `git rev-parse HEAD` nesse diretório e o digest dos assets que o navegador recebeu. O commit do diretório sozinho não identifica módulos Python já carregados.

## Rechecagem da bancada integrada

Em 3 de dezembro de 2026, entre 22h32 e 22h36 UTC, o Windows tinha o Atlas em `127.0.0.1:5241` e a porta antiga 5192 estava livre de listener. No Ubuntu WSL, o processo dessa porta executava `campus.banca --integrado`. O cenário HTTP expunha **Site Demo Cisco**, com CORE-01, ACCESS-01, ACCESS-02 e R1 declarados, e **Galpão de laboratório**, com S1 e S2 por NETCONF/SSH. No controlador GNS3 2.2.61, somente o projeto `Atlas-Galpao-S1-S2` estava aberto. As cinco VMs com mídia Linux e os dois elementos de rede desse projeto estavam iniciados.

No Docker do JuniperLab, o gerador confirmou Containerlab 0.79.0, retornou código 1 no `preflight` pela ausência das duas imagens de IOS e listou zero contêineres do campus no `status`. O `check` estático do desenho retornou 0. A busca nos catálogos locais consultados também retornou zero candidatos Cisco por nome. Recibo da coleta: `runtime-2234.json`. Para a próxima janela, a banca pode fornecer os dois wrappers prontos ou as mídias e a autorização correspondente ao compute escolhido. [Preparo das imagens no compute](../lab/campus/README.md#preparar-mídia-fornecida-pela-banca)

## Inventário de mídia e consoles

| Ambiente consultado | O que foi encontrado |
|---|---|
| Ubuntu WSL2 | GNS3 Server 2.2.61 e QEMU 10.2.1 no compute privado. A API listou apenas `Atlas-Galpao-S1-S2` aberto. Cinco VMs QEMU Linux e dois elementos de rede iniciados. Nenhum socket do Docker Engine local em `/var/run/docker.sock`. |
| Catálogos GNS3 | Diretórios usuais do Windows, inclusive Documentos, e do Ubuntu sem candidato por nome. O diretório de imagens do compute dedicado tinha 46 arquivos incluindo checksums, discos vazios e mídia Linux. A árvore de mídia do ensaio Linux anterior também foi consultada. |
| Engine do JuniperLab | Sete tags locais e cinco contêineres iniciados. O catálogo continha `ghcr.io/srl-labs/clab:0.79.0`. Nenhuma tag candidata Cisco. As duas tags IOL de exemplo do gerador estavam ausentes. |
| Docker Desktop | A distribuição WSL aparecia parada. O inventário cobriu os runtimes disponíveis e os diretórios de imagens do laboratório. |

Os recibos `preflight-catalogos.json`, `preflight-compute.json` e `preflight-gns3-cli.json` preservam contagens, versões e comandos de verificação. Os nomes de referência do gerador são `vrnetlab/cisco_iol:L2-17.12.01` e `vrnetlab/cisco_iol:17.12.01`. A tag descreve o artefato esperado. Preencha a versão de cada nó depois de ler seu `show version`.

## Quatro papéis e três enlaces

Os endereços abaixo são os exemplos do projeto, em uma gerência isolada `172.31.247.0/28`. Confira a disponibilidade desses prefixos no compute da banca. O perfil IOU usa `Ethernet`; para IOSv o gerador usa `GigabitEthernet` com os mesmos índices por padrão. Ajuste pelo console se a ordem do appliance diferir. [Desenho do campus](../lab/campus/scenario.json)

| ID do Atlas | Imagem necessária | Gerência | Resultado no hardware virtual |
|---|---|---|---|
| CORE-01 | IOL-L2 ou IOSvL2, switching e trânsito por SVI | `.2`, índice 0 | Sem imagem/versão, prompt ou série observados |
| ACCESS-01 | Segunda instância da imagem L2 | `.3`, índice 0 | Sem imagem/versão, prompt ou série observados |
| ACCESS-02 | Terceira instância da imagem L2 | `.4`, índice 0 | Sem imagem/versão, prompt ou série observados |
| R1 | IOL L3 ou IOSv, subinterface 802.1Q e Loopback0 | `.5`, índice 0 | Sem imagem/versão, prompt ou série observados |

| Ponta A declarada em IOU | Ponta B declarada em IOU | Função prevista | CDP/LLDP | Estado das duas pontas |
|---|---|---|---|---|
| CORE-01 Ethernet0/1 | ACCESS-01 Ethernet0/1 | Trunk 10, 20, 50, 901 | Sem leitura | Desconhecido |
| CORE-01 Ethernet0/2 | ACCESS-02 Ethernet0/1 | Trunk 10, 20, 50, 901 | Sem leitura | Desconhecido |
| CORE-01 Ethernet0/3 | R1 Ethernet0/1 | Trânsito VLAN 901, subinterface `.901` em R1 | Sem leitura | Desconhecido |

**Leitura independente do laboratório Linux.** O controlador GNS3 vinculou o adaptador 2 de S1 ao adaptador 2 de S2. Os dois consoles seriais estavam livres. A leitura direta em cada convidado identificou Alpine 3.22.8 e kernel `6.12.120-0-virt`. Os comandos `ip -n mlnc-s1 -d -j link show` e `ip netns exec mlnc-s1 bridge vlan show`, repetidos em `mlnc-s2`, mostraram `swp1` e `swp2` administrativamente UP e operacionalmente UP nos dois nós. Em S1, a bridge continha `1 DEFAULT`, `10 VLAN_DADOS`, `20 VLAN_VOZ` e `50 VLAN_SEGURANÇA`. Em S2, apenas `1 DEFAULT`. Nas duas `swp2`, a tabela da bridge listou somente VLAN 1. A API de cabeamento confirma as duas pontas virtuais, a CLI confirma o estado de cada porta e a descoberta de vizinhos por protocolo continua sem leitura. Consulte `preflight-gns3-cli.json` para os horários UTC dos dois consoles.

## Reproduzir e encerrar o aceite Cisco

1. **Obter as mídias para o runtime escolhido.** A banca fornece privadamente uma imagem de switch que possa instanciar três vezes e uma imagem L3 que possa instanciar uma vez, com autorização para o compute escolhido. As imagens fornecidas com a licença padrão do CML destinam-se ao CML. O IOL-L2 descrito pela Cisco para CML 2.11 carece de NETCONF. Neste perfil, use SSH/Netmiko e confirme o SSH pelo próprio backend. [Licença de imagens do CML](https://developer.cisco.com/docs/modeling-labs/vm-images-for-cml-labs/) · [Recursos e limites do IOL-L2](https://developer.cisco.com/docs/modeling-labs/iol-l2/)
2. **WSL/Containerlab.** Em Bash na raiz do clone, exporte `CAMPUS_IOL_L2` e `CAMPUS_IOL_L3` com as referências OCI locais autorizadas e reserve um `CAMPUS_STATE_DIR` privado para esse campus. Rode primeiro `python3 -B lab/campus/campus.py preflight`. O preflight precisa confirmar o engine, as imagens e os prefixos livres. Em janela de bancada autorizada, rode `python3 -B lab/campus/campus.py up` e `python3 -B lab/campus/campus.py status`. Se a saída apontar referência ausente, confira o catálogo do mesmo daemon antes de qualquer deploy. [Bootstrap e matrícula WSL](../lab/campus/README.md) · [Perfil cisco_iol do Containerlab 0.79.0](https://raw.githubusercontent.com/srl-labs/containerlab/v0.79.0/docs/manual/kinds/cisco_iol.md)
3. **GNS3.** No servidor isolado, use três instâncias IOU L2 e uma IOU L3, ou três VMs IOSvL2 e uma VM IOSv no compute QEMU compatível. A APP deve alcançar uma NIC de gerência por caixa. Em Bash no clone, execute os dois comandos abaixo para o perfil escolhido. Nesta revisão `iou` e `iosv` retornaram código 0 nos dois comandos. O `check` confirmou quatro nós, três enlaces, seis pontas e a ausência das VLANs do formulário no bootstrap. Monte os cabos da tabela e importe os appliances autorizados conforme o roteiro. [GNS3 com quatro nós](GNS3.md) · [Mínimo de um switch para o PDF](GNS3-DESAFIO.md)

   ```bash
   export CAMPUS_GNS3_PROFILE=iou CAMPUS_GNS3_MGMT=172.31.247.0/28
   python3 -B lab/campus/campus.py preflight
   python3 -B lab/campus/campus.py check
   ```

4. **Matrícula e console nativa.** No GNS3, selecione um nó iniciado pelo nome e use **Console** no menu do próprio nó. Confira o prompt e execute `show version`, `show inventory`, `show ip interface brief` e `show crypto key mypubkey rsa` nessa sessão de console privada. Em WSL/Containerlab, confira pelo Docker o entrypoint, o supervisor, a TTY e o listener da instância. O supervisor `iouyap` atual oferece console TCP/5000 no namespace de rede do contêiner. Conecte localmente ao loopback desse namespace antes de matricular a chave. Depois da matrícula, use SSH à gerência. [Comandos de console, pin e partida do portal integrado](../lab/campus/README.md#quatro-consoles-e-cadastro-com-chave-conferida). Registre o IP, o modelo/versão, a identidade disponibilizada pelo equipamento, o pin e as portas no manifesto privado correspondente. Use um cadastro distinto para cada ID. Na APP matriculada, abra uma segunda sessão de conferência por IP, com `StrictHostKeyChecking=yes` e `UserKnownHostsFile` apontando para o arquivo do nó. Exemplo para ACCESS-01, com `CAMPUS_IOS_STATE_DIR` apontando para a raiz usada pelo gerador em `enroll`, a conta local já definida em `IOS_USER` e o segredo fornecido pelo mecanismo SSH privado:

   ```bash
   ssh -o StrictHostKeyChecking=yes -o GlobalKnownHostsFile=/dev/null \
     -o "UserKnownHostsFile=$CAMPUS_IOS_STATE_DIR/access-01.known_hosts" \
     -l "$IOS_USER" 172.31.247.3
   ```

5. **Cruzar portal, CLI e fio.** Na sessão autorizada do portal, selecione **Site Demo Cisco**, a caixa e uma interface realmente descoberta. A CLI de consulta do portal aceita comandos `show` previstos; o console nativo permanece disponível na VM para conferência independente. Em cada ponta de cada enlace, guarde `show interfaces <interface>`, `show running-config interface <interface>` e, nos switches, `show interfaces <interface> switchport` e `show interfaces trunk`. Em R1 confira também a `.901` e `show ip interface brief`. Cruze o IP, o prompt, o identificador do dispositivo e o nome da interface com `show cdp neighbors detail` ou `show lldp neighbors detail` onde houver suporte. Registre hora e origem. Valide tráfego de trânsito com a loopback `10.247.255.1/32`; para atribuir tráfego à VLAN 20, use hosts e contadores dessa VLAN. Para o estado UP/DOWN, separe `shutdown` administrativo de uma interrupção do enlace. Em CML IOL-L2 o desligamento do link pode cortar o tráfego sem mudança de carrier reportada na CLI.
6. **Provar operação e recuperação.** Em ACCESS-01, prepare as três VLANs, confira delta, aplique, releia, valide e salve. Pelo console independente confronte `show vlan id 50` com `VLAN_SEGURANÇA`, além do hostname e das VLANs 10/20. Preserve os valores lidos pela imagem. Reaplique e confirme delta vazio. Na validação seguinte, altere apenas o nome esperado da 20 e registre esperado/observado e a releitura independente. Faça o backup avulso pelo portal, baixe-o na sessão autorizada e confira o conteúdo contra um segundo `show running-config` paginado até o prompt em estado estável. Registre somente ID, horário, bytes, SHA-256 e conclusão sanitizada. Confira o hostname em `show startup-config`, a modalidade VTP, `show vlan brief` e o armazenamento efetivo da base VLAN segundo a imagem. Um backup completo para recuperação pode incluir `vlan.dat` além da startup. O aceite Cisco encerra após as quatro identidades verificadas, as seis pontas confrontadas e o ciclo completo comprovado no switch.

A [lista de requisitos do PDF](CHECKLIST-PDF.md) mantém a situação de cada requisito do desafio, e o [ensaio funcional em Linux](ENSAIO-GALPAO.md) preserva seus próprios resultados.
