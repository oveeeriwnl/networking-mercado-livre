# Bancada local pela conta Windows

O operador inicia o Atlas uma vez pelo PowerShell e abre a URL local diretamente no navegador. A entrada usa a conta Windows do processo que abriu a conexão. O Flask roda em uma unidade transitória do usuário WSL e o mediador roda em segundo plano no Windows. Fechar o PowerShell ou a aba do navegador permite continuar usando a mesma instância em outra aba. Depois de reiniciar o Windows, encerrar o WSL ou parar os processos, execute o iniciador novamente.

## Iniciar no PowerShell

Use a conta Windows que controla a bancada e a distribuição WSL onde o laboratório está preparado. O exemplo usa Ubuntu e duas portas livres, **5261** no Windows e **5262** no backend. Os padrões do script são 5241 e 5256. O lançador exige portas distintas entre 1024 e 65535 e interrompe a partida se encontrar outro serviço na porta pública.

Mantenha um clone em disco local do Windows, por exemplo \`C:\Users\<conta>\atlas-campus\`, para executar o script PowerShell como arquivo local. O WSL também usa esse checkout. O Python WSL e o estado ficam em filesystem Linux. Use uma distribuição com \`systemd --user\` e uma instalação Windows de Python que inclua \`pythonw.exe\`. Os comandos criam um venv Linux quando ele ainda não existe.

\`\`\`powershell
$distAtlas = 'Ubuntu'
$checkoutAtlas = (Resolve-Path -LiteralPath "$env:USERPROFILE\atlas-campus").Path
$baseLinux = (& wsl.exe -d $distAtlas --exec printenv HOME).Trim()
$venvAtlas = "$baseLinux/.local/share/atlas-banca-windows/venv"
Set-Location -LiteralPath $checkoutAtlas

wsl.exe -d $distAtlas --cd $checkoutAtlas --exec python3 -m venv $venvAtlas
wsl.exe -d $distAtlas --cd $checkoutAtlas --exec "$venvAtlas/bin/python" -m pip install -r requirements.txt -r noc/requirements.txt

$opcoesAtlas = @{
    Distribuicao = $distAtlas
    EstadoLinux = "$baseLinux/.local/state/atlas-banca-windows-5261"
    PythonLinux = "$venvAtlas/bin/python"
    Porta = 5261
    PortaInterna = 5262
}
.\tools\Iniciar-AtlasBancaWindows.ps1 @opcoesAtlas
```

Se o iniciador não encontrar o interpretador Windows, acrescente `-PythonWindows 'C:\caminho\para\pythonw.exe'` ao comando, substituindo o caminho pelo executável instalado. A sequência inicia o backend e verifica a porta interna, inicia ou reutiliza o mediador compatível e consulta `/api/session`. O resultado esperado no PowerShell é `http://127.0.0.1:5261/#bancada` depois de a consulta retornar `mode=banca` e `authorized=true`. Abra exatamente o endereço impresso. Também é possível entrar por `http://127.0.0.1:5261/entrar`, que redireciona à página da bancada. A navegação normal dispensa atalho, código e senha próprios do Atlas neste perfil.

### Escolher o inventário

| Opção na partida | Estado usado na bancada |
| --- | --- |
| Sem opções de modo | Inicia o modo integrado com os padrões do projeto, o `-EstadoLinux` informado e as referências de configuração permitidas que o processo WSL receber. Um estado novo pode exibir o Site Demo apenas com as caixas e os enlaces declarados. |
| `-PerfilIntegrado` | Reutiliza o perfil local anterior `.banca-inicio-<porta pública>.json` dentro de `-EstadoLinux`. A versão, os campos permitidos e o diretório de estado precisam coincidir. Use a porta pública que consta no nome e o estado da instalação que deseja reabrir. |
| `-Fixture` | Inicia a CLI sintética de demonstração. Use estado próprio para a fixture. O lançador aceita uma única opção de modo. |

Para um inventário integrado existente, forneça o estado e as portas correspondentes e execute `.\tools\Iniciar-AtlasBancaWindows.ps1 @opcoesAtlas -PerfilIntegrado`. Confira a matrícula esperada nas fichas do equipamento. O acesso Windows autoriza a sessão do portal. Para uma leitura no IOS, o backend ainda precisa do alvo cadastrado, das credenciais SSH privadas e da chave de host matriculada. Os sites Linux dependem do manifesto de gerência correspondente. O desenho e o nome de uma caixa podem aparecer antes de qualquer leitura operacional. [Matrícula do Site Demo](SITE-DEMO-CISCO.md) · [Credenciais do laboratório](CREDENCIAIS-LAB.md)

## O que protege a conexão

1. O navegador conecta a `127.0.0.1:<porta pública>`. Para cada requisição, o mediador correlaciona os dois pares de endereço e porta com uma conexão IPv4 estabelecida na tabela TCP do Windows, obtém o PID e compara o SID de usuário do processo cliente com o seu próprio SID. Antes de encaminhar a requisição, volta a conferir o PID do socket. A autorização abrange **processos dessa conta**. Um programa iniciado pelo mesmo usuário pode representar o operador. Use uma conta confiável para a demonstração.
2. O mediador abre uma conexão separada até a porta privada do WSL. O backend escuta apenas em `127.0.0.1:<porta interna>`. Antes de encaminhar o HTTP, o mediador confere o processo Windows na outra ponta desse socket. A implementação reconhece `wslrelay.exe` no diretório WSL de Program Files ou `wslhost.exe` em `System32\lxss\tools`. O processo do encaminhador precisa pertencer à mesma conta Windows. Quando identifica o encaminhador, usa o mesmo socket para apresentar o segredo de `.broker-local-key`. O mediador obtém esse segredo por um pipe privado do `wsl.exe` depois de validar no Linux o estado 0700 e o arquivo regular 0600 do usuário. A linha de comando contém apenas o caminho do arquivo. O navegador recebe seu cookie de sessão e o token CSRF da aplicação. Mantenha a chave e o diretório de estado fora de logs, pacotes e repositórios.
3. A autoridade HTTP (`Host`) é o endereço público literal com sua porta. Uma requisição POST exige a origem pública exata, cookie de sessão válido e token CSRF em `X-NOC-Token`. O mediador rejeita cabeçalhos de encaminhamento ou de autenticação do broker enviados pelo cliente. O backend também verifica a origem e a prova do mediador. A porta pública liga-se ao loopback IPv4. Na privada, o Flask recusa o acesso direto que chega sem a prova do mediador.

## Falhas e encerramento

No PowerShell do operador, descubra quem está escutando na porta do exemplo. No Bash da mesma conta WSL, consulte a unidade correspondente. Estes comandos são de leitura.

```powershell
Get-NetTCPConnection -State Listen -LocalPort 5261 |
    Select-Object LocalAddress,LocalPort,OwningProcess
```

```bash
systemctl --user show atlas-banca-windows-5261.service \
  -p ActiveState -p MainPID -p WorkingDirectory -p ExecStart
journalctl --user -u atlas-banca-windows-5261.service -n 30 --no-pager
```

| Sintoma | Primeiro diagnóstico e correção |
| --- | --- |
| Porta pública ocupada | Compare o endereço, PID e linha de comando do ouvinte com o mediador deste checkout. Deixe um serviço de outra instalação em funcionamento. Para uma bancada paralela, escolha outro par de portas e estado próprio. |
| Backend privado falhou ao iniciar | Verifique o caminho do Python Linux e se a unidade do usuário está disponível. Confira dono e modo do diretório de estado e se a porta interna está livre. Com `-PerfilIntegrado`, confira o arquivo no estado e na porta selecionados. |
| O mediador abriu, mas a sessão direta não foi confirmada | Abra o endereço literal impresso pelo iniciador, no Windows e na conta que iniciou o mediador. HTTP 403 aponta para a identidade da conta, o Host, a origem ou a sessão. HTTP 502 também pode indicar que o encaminhador WSL não pôde ser identificado. Confira a porta interna e a unidade esperada antes de tentar novamente. Se uma sessão já aberta expirar, reabra a URL pública. |
| O site abre, mas o IOS aparece como não matriculado ou a leitura falha | Confira o perfil integrado e os arquivos da matrícula do equipamento antes de verificar a conectividade do lab. Uma sessão aceita pelo portal só comprova a entrada Windows. |

Para encerrar o perfil do exemplo, identifique no Windows o PID da escuta `127.0.0.1:5261`. Use `Get-CimInstance Win32_Process -Filter "ProcessId=<PID>"`, substituindo `<PID>` pelo número observado. Confirme que o executável é o `pythonw.exe` escolhido e que a linha de comando aponta para `tools\atlas_windows_broker.py` deste checkout, com as duas portas e o caminho privado esperados. Somente então encerre esse PID com `Stop-Process -Id <PID>`. No WSL, confira `WorkingDirectory` e `ExecStart` exibidos acima e pare a unidade específica com `systemctl --user stop atlas-banca-windows-5261.service`.

Se a verificação final da partida falhar, o iniciador encerra o mediador que acabou de criar. A unidade WSL pode continuar ativa e pode ser examinada ou encerrada pelo procedimento acima. Para voltar ao perfil anterior, use seu estado original e o iniciador correspondente depois de liberar as portas que ele usa. O procedimento conserva os arquivos privados de matrícula e os backups. [Iniciador anterior e visita local](SESSAO-BANCA.md)

Os resultados descritos aqui são critérios para conferir uma instalação. A comprovação ponta a ponta exige abrir o navegador Windows sob a conta escolhida, chegar à bancada pela URL pública e comparar a identidade e a fonte exibidas na primeira leitura do equipamento.
