# Evidências do painel NETCONF

## Ambiente e alcance

Em 3 de dezembro de 2026, o Chrome no Windows acessou o Flask em loopback na porta 5192. O navegador executou os módulos locais do painel. As consultas e alterações chegaram à API Flask, que abriu as sessões NETCONF dos equipamentos do laboratório no WSL. As ações abaixo foram executadas na interface HTML. As capturas PNG originais ficam no diretório de evidências entregue à parte.

O chassi é um modelo procedural. A projeção em perspectiva desenha até 24 interfaces por página em Canvas 2D, sob demanda. A interface tem vista plana com botões de teclado. O índice da célula é uma posição de visualização. A seleção sempre usa o nome da interface lida. Alinhar VLANs nas duas pontas verifica a configuração local e remota. Os testes de encaminhamento pelo laboratório têm evidência própria.

## Dois switches Linux do laboratório

| Verificação no navegador | Resultado observado | Captura |
| --- | --- | --- |
| Seleção de s1 e de s2 | Hostnames `ML-S1` e `ML-S2`, seriais de instância distintos, duas interfaces em cada leitura | `01-s1-chassi.png`, `04-s2-inventario.png` |
| Prévia e aplicação da descrição de `s1/swp1` | O diff mostrou `host` → `acesso-host-lab`. Após clicar em aplicar, o esperado coincidiu com o observado e o serviço confirmou running e startup | `05-s1-descricao-previa.png`, `05-s1-descricao-aplicado.png` |
| Restauração pelo formulário | A segunda prévia mostrou `acesso-host-lab` → `host`. A aplicação e uma nova consulta confirmaram `host` | `06-s1-restauracao-previa.png`, `06-s1-restauracao-aplicado.png` |
| Filtro da VLAN 20 | A tabela incluiu `s1/swp1` em access 20 e `s1/swp2` em trunk 10, 20, 50 | `07-s1-vlan-20.png` |
| Comparação bilateral do trunk | O painel exibiu `s1/swp2` e o par `s2/swp2` identificado por NETCONF e veth recíproco, ambos operacionais up, modo trunk e VLANs 10, 20, 50 | `07b-s1-par-remoto.png` |
| Perda de portadora | Durante a indisponibilidade controlada da interface do host B, `s2/swp1` continuou administrativamente habilitada e a leitura operacional mudou para down. A linha do acesso mostrou “Inativa”. O host foi restaurado após a captura | `08-s2-admin-up-oper-down.png` |
| Filtro da VLAN 50 | A tabela mostrou apenas o trunk `swp2`. O acesso `swp1` ficou atenuado em sua posição no modelo | `09-s1-vlan-50-trunk.png` |
| Vista plana e teclado | Enter no botão de uma porta selecionou a mesma interface no inspetor. A vista mostrou nomes, estados e VLANs. O acesso `swp1` não apresentou par NETCONF verificado | `10-vista-2d-vlan-20.png` |

No chassi 3D, o clique sobre `swp2` selecionou o inspetor correto. A dica do ponteiro informou o nome, o estado e as três VLANs do trunk. Arrastar alterou a projeção, o botão de ampliação mudou a escala e “Repor vista” recuperou os pixels da projeção inicial. Em um viewport de 390 px o documento permaneceu dentro da largura da janela.

Os estados exibidos têm fontes distintas. “Desativada (adm.)” corresponde à desabilitação administrativa observada. “Inativa” corresponde a estado operacional down com a porta habilitada. Uma leitura sem informação operacional reconhecida aparece como “Desconhecido”. A captura 08 documenta especificamente a segunda situação.

## Seis prévias tipadas em s1

Cada prévia recebeu os valores anteriores do equipamento. O navegador confirmou que nenhum pedido de aplicação foi enviado durante este ensaio de seis prévias.

| Operação | Campo | Antes | Esperado na prévia |
| --- | --- | --- | --- |
| Hostname | `/hostname` | ML-S1 | ML-S1-TESTE |
| VLAN | `/vlans/155` | Ausente | VLAN_COBERTURA |
| Descrição | `/interfaces/swp1/description` | host | teste-de-previa |
| Administração | `/interfaces/swp1/enabled` | true | false |
| Access | `/interfaces/swp1/access_vlan` | 20 | 50 |
| Trunk | `/interfaces/swp2/trunk_vlans` | 10, 20, 50 | 10, 20 |

## PTX com Junos nativo emulado

O formulário selecionou o terceiro alvo permitido e leu via NETCONF o modelo `ptx10001-36mr`, a versão `25.2R1.8-EVO` e o serial informado pelo chassi emulado. O serial observado coincidiu com o declarado. O perfil `junos-ptx-lab` ofereceu somente a alteração de hostname. O seletor continha **29 registros de interface**. O modelo exibiu 24 células na primeira página e cinco na segunda. A posição das células representa a ordem dos registros recebidos da RPC.

| Verificação no navegador | Resultado observado | Captura |
| --- | --- | --- |
| Inventário e seleção | O card `PTX Junos` selecionou o alvo de gerência. O cadastro do mesmo IP com nome `PTX Junos NOC` preservou o alvo e o novo nome permaneceu após recarregar a página | `11-junos-nativo-29-interfaces.png`, `12-junos-hostname-previa.png` |
| Aplicação de hostname | A prévia mostrou `ML-JUNOS-PROVA` → `ML-JUNOS-NOC`. Após aplicar, `/hostname` na configuração e `/state/hostname` na telemetria apresentaram o valor esperado | `12-junos-hostname-aplicado.png` |
| Restauração | A prévia inversa e o segundo commit retornaram o hostname a `ML-JUNOS-PROVA`. O cadastro voltou a `PTX Junos`. Uma recarga confirmou ambos os valores finais | `13-junos-restauracao-previa.png`, `13-junos-restauracao-aplicado.png` |

Em cada aplicação, a lista de RPCs no navegador mostrou bloqueio da candidate, revisão, edição, validação, commit provisório com janela de 180 segundos, releitura, commit de confirmação e desbloqueio. Os campos administrativos, operacionais, de VLAN e de contadores apareceram conforme o perfil e a disponibilidade dos dados. O equipamento Junos deste ensaio validou hostname em seu próprio datastore e na telemetria. O ensaio de VLANs e do trunk utilizou os dois switches Linux.

## Como repetir a comparação pelo navegador

1. Com o laboratório do README em execução, abra o painel local. Selecione `s1`, atualize a leitura e filtre a VLAN 20. Se o filtro não existir, confira primeiro se a configuração das VLANs já foi aplicada.
2. Selecione `swp2` no modelo, na tabela ou no seletor. Confira o modo, as VLANs e a identificação do par. Se a outra ponta estiver desconhecida, consulte as duas instâncias e a identidade dos pares veth.
3. Selecione descrição de interface e anote o valor atual de `swp1`. Prepare uma descrição temporária, confira o diff, aplique e compare o valor observado. Restaure a descrição original pela mesma sequência.
4. Selecione o PTX. Compare serial declarado, serial lido e versão. Prepare o hostname temporário, confira a prévia e a lista de RPCs, aplique e verifique os dois campos da comparação. Repita com o hostname original e atualize a leitura no final.
