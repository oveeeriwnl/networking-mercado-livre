# Networking Mercado Livre · Laboratório no WSL

Projeto de automação para configurar e auditar um switch Cisco por uma interface web e planejar uma VPN site-to-site entre FortiGate e Palo Alto. A demonstração começa em um navegador no Windows, passa pela aplicação Python no WSL e termina com a releitura da configuração no switch emulado.

**Estado desta versão:** documentação inicial de projeto. O [plano de automação IPsec](docs/PLANO_VPN_IPSEC.md) já está documentado. A aplicação, a imagem do switch, a integração no WSL e as capturas da demonstração dependem da implementação. Os comandos de inventário abaixo podem ser usados antes dessa implementação.

## Desenho e decisões de montagem

| Componente | Onde roda | O que deve ser comprovado |
|---|---|---|
| Navegador | Windows | Acessa o endereço local do frontend e recebe o estado de cada operação |
| Aplicação Python | Distribuição Linux no WSL | Recebe o formulário, abre SSH para a gerência do switch e lê o estado pelo mesmo caminho |
| Switch Cisco L2 | Ambiente emulado no WSL | Aceita a configuração, devolve a tabela de VLANs e persiste o estado |
| Backup da configuração | Diretório privado do projeto no WSL | O arquivo pode ser localizado pelo hostname do switch e pelo horário de execução |

A arquitetura proposta para uma base nova é Flask com Netmiko por SSH. A escolha do mecanismo de emulação parte dos arquivos e do procedimento do laboratório Juniper já utilizado. A topologia deste desafio deve ter identificação própria. A rede de gerência, a porta HTTP e os diretórios de persistência são escolhidos após o inventário para preservar a coexistência com os demais projetos.

O enunciado, página 2, admite switch Cisco simulado ou real e, na página 6, cita Packet Tracer ou GNS3 como ambientes esperados. Este projeto usa emulação no WSL. A versão do NOS, o método de inicialização, as capturas da CLI e o procedimento reproduzível são as informações a apresentar à banca para avaliar essa escolha.

## Inventário inicial

Execute no **PowerShell do Windows** para identificar a distribuição onde o laboratório anterior funciona e verificar se ela roda em WSL 2.

```powershell
wsl --list --verbose
wsl --status
```

Execute este bloco de consulta no **Bash da distribuição do laboratório**, preferencialmente na pasta do projeto Juniper. Ele lista ferramentas presentes, rotas, portas em escuta e arquivos de topologia. Não imprime conteúdo de credenciais.

```bash
pwd
cat /etc/os-release
uname -m
ip -brief address
ip route
ss -ltn
command -v python3 docker podman containerlab qemu-system-x86_64
find . -maxdepth 3 -type f \( -name '*.clab.yml' -o -name '*.clab.yaml' -o -name 'compose*.yml' -o -name 'compose*.yaml' -o -name 'docker-compose*.yml' -o -name 'docker-compose*.yaml' -o -iname 'README*' \) -print
if command -v docker >/dev/null 2>&1; then
  docker context show
  docker image ls --format '{{.Repository}}:{{.Tag}}'
fi
if command -v containerlab >/dev/null 2>&1; then
  containerlab version
fi
```

O resultado identifica ferramentas instaladas e, no caso do Docker, as imagens visíveis ao daemon do contexto atual. Para confirmar o método usado, confronte esses resultados com o README, o script de inicialização ou a topologia do laboratório anterior. Um erro de conexão com o daemon é uma informação sobre o contexto ou o serviço e deve ser resolvido antes de interpretar a lista de imagens.

Se o runtime encontrado for Containerlab, o IOL L2 usa `kind: cisco_iol` com `type: L2`. O IOSvL2 usa `kind: cisco_vios` com `type: switch` nas versões que oferecem esse suporte e executa uma VM QEMU. Para esta segunda opção, confira a aceleração disponível ao runtime. Escolha uma imagem permitida para o ambiente e use o IP de gerenciamento efetivo do nó. As imagens de referência do CML têm termos específicos para uso fora do produto.

## Fluxo da aplicação e demonstração

| Ordem | Ação | Evidência de aceite |
|---:|---|---|
| 1 | Subir um switch com a gerência preparada e conectar por SSH a partir do WSL | CLI Cisco com modelo, versão, hostname inicial e VLANs anteriores |
| 2 | Abrir o formulário e preencher o hostname e as três VLANs | Captura do frontend com os valores a aplicar |
| 3 | Comparar estado inicial e desejado, aplicar o necessário e reler o switch | Captura da CLI com hostname alterado e IDs 10, 20 e 50 com os nomes exatos |
| 4 | Salvar e conferir persistência no NOS, depois gerar o backup | Resultado de salvamento e arquivo identificado pelo hostname e horário. Registrar como a imagem retém VLANs e o que o arquivo contém |
| 5 | Executar de novo com os mesmos valores | Nenhuma mudança de configuração necessária e validação positiva |
| 6 | Alterar somente o nome esperado da VLAN 20 no formulário e selecionar **Somente validar** | Frontend exibe o esperado e o nome `VLAN_VOZ` lido do switch. Restaurar o valor no formulário e validar novamente |

| VLAN | Nome exigido |
|---:|---|
| 10 | `VLAN_DADOS` |
| 20 | `VLAN_VOZ` |
| 50 | `VLAN_SEGURANÇA` |

O teste da VLAN 50 deve abranger formulário, codificação da sessão SSH, CLI e comparação. Uma diferença entre `Ç` e `C` precisa aparecer como divergência. Para o hostname, `SWITCH_AUTOMATIZADO` é o exemplo dado na página 2. O valor usado e sua aceitação devem estar visíveis na demonstração.

## O que falta registrar para a entrega final

| Requisito | Situação desta versão | Registro a incluir na implementação |
|---|---|---|
| Laboratório e aplicação reproduzíveis | Arquitetura definida | Runtime, versão da imagem, arquivos de topologia e bootstrap, comando de início e parada, dependências Python, URL local e instruções desde o clone |
| Frontend, configuração e alertas | Critérios definidos | Código, testes, capturas do navegador e da CLI, resultados positivos e divergentes |
| NVRAM e backup local | Critérios definidos | Método de persistência do NOS, nome e localização real do backup, procedimento de recuperação |
| Plano entre fabricantes | Documentado | [Plano de VPN IPsec](docs/PLANO_VPN_IPSEC.md) com parâmetros, configuração, validação e tratamento de falhas |
| Git e publicação | Pendente de implementação | Commits significativos, URL pública conferida sem autenticação e evidências sem segredos |

Ao fechar a implementação, substituir os itens pendentes pelos comandos executáveis e evidências da versão entregue. O backup bruto permanece em armazenamento privado e sua localização deve constar neste README.

## Referências da plataforma

- [Microsoft — comandos básicos do WSL](https://learn.microsoft.com/pt-br/windows/wsl/basic-commands)
- [Containerlab — execução no Windows/WSL](https://containerlab.dev/windows/)
- [Containerlab — Cisco IOL e IOL L2](https://containerlab.dev/manual/kinds/cisco_iol/)
- [Containerlab — Cisco vIOS e IOSvL2](https://containerlab.dev/manual/kinds/cisco_vios/)
- [Cisco — condições de uso das imagens do CML](https://developer.cisco.com/docs/modeling-labs/vm-images-for-cml-labs/)
