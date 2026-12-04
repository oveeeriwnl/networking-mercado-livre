# Consoles de S1 e S2 no Windows

Na Área de Trabalho, abra **Atlas Galpao - Console S1** ou **Atlas Galpao - Console S2**. Uma janela identifica o switch e abre o console serial do convidado Linux QEMU no projeto GNS3. O prompt da VM dá acesso ao Linux de laboratório. O hostname do switch no modelo NETCONF pertence ao namespace UTS do agente e pode diferir do hostname do shell do convidado.

## Instalar em outra estação

Prepare primeiro o [site Linux no GNS3](GALPAO-GNS3.md). Inicie S1 e S2 e confirme o boot no projeto dedicado. O lançador espera o UUID em `id`, o PID do controlador em `ns.pid` e sua configuração em `server.conf`, na mesma pasta Linux 0700 do operador que provisionou o site Linux. A distribuição precisa de um usuário padrão sem privilégios, Python de sistema com `os.setns` e Python 3.12 com `telnetlib` para o cliente serial. A porta da API interna é 3080.

No **PowerShell 7 do Windows (pwsh)**, na raiz do clone da banca, instale os dois atalhos com o comando abaixo. O instalador grava no atalho o executável do PowerShell que o iniciou. Na estação do ensaio o script passou no pwsh e o Windows PowerShell 5 bloqueou a execução de scripts pela política local.

```powershell
.\tools\Abrir-ConsoleGalpao.ps1 -InstalarAtalhos
```

Por padrão, o script seleciona a distribuição `Ubuntu`, o estado em `~/.local/share/atlas-galpao-banca` e o ambiente Python de console em `~/.local/share/atlas-gns3-aceite/venv/bin/python`. Em outra instalação, informe `-Distribuicao`, `-EstadoLinux` e `-PythonLinux` com os valores efetivos. O instalador vincula o UUID verificado aos dois atalhos do usuário. Eles contêm caminhos e identificadores de laboratório. A credencial de automação NETCONF permanece no backend e não é necessária para o console serial local.

## Usar e conferir

- O duplo clique abre a janela **Atlas Campus | Galpao Linux | Console S1** ou **S2**. Pressione Enter para ver o prompt. Fechar a janela desconecta o cliente. A VM continua ligada. Aguarde terminar uma coleta serial antes de usar aquele console.
- Na **VM S1**, `ip -n mlnc-s1 -br link` mostra as interfaces; `ip netns exec mlnc-s1 bridge vlan show` mostra os VIDs da bridge e os associados às portas. Em S2 use `mlnc-s2`. Os nomes de VLAN e os limites de evidência constam no [guia NETCONF](GALPAO-NETCONF.md).
- Para testar somente a seleção, execute `.\tools\Abrir-ConsoleGalpao.ps1 -No S1 -Projeto <UUID-do-galpão> -Verificar` no PowerShell, substituindo o marcador pelo UUID do provisionamento. A resposta confirma S1, Linux/QEMU, serial GNS3 e o projeto. Repita com S2. O preflight usa consultas GET e deixa as conexões seriais livres.
- Se aparecer **UUID mudou**, confira a criação do novo projeto, a seleção em `id` e a inicialização de S1/S2. Reinstale os atalhos após confirmar os alvos. **Console ocupado** pede que se conclua a sessão de coleta ou se use a janela já aberta.
- O script confere proprietário, processo, arquivo de configuração e namespace do controlador antes de entrar no namespace isolado. A conta Windows/WSL entra como root apenas para a troca de namespace e perde esses privilégios antes da consulta HTTP e da execução do cliente. O alvo precisa pertencer ao UUID fixado, ao compute local e ao conjunto de VMs com marcadores de boot `atlas.galpao=1` e `atlas.role=S1` ou `S2`. A porta serial vem do próprio nó iniciado.
