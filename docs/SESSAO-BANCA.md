# Entrada na bancada local

Na conta Windows preparada, dê duplo clique em **Abrir Atlas Banca**. O atalho verifica a porta, inicia ou reutiliza a própria unidade WSL e abre o Chrome na bancada com sessão válida por até oito horas. Selecione **Site Demo** para o cenário Cisco ou **Galpão de laboratório** para as bridges Linux matriculadas. O backup e a proposta de configuração usam a matrícula do equipamento selecionado.

## Visita local ao desenho do Site Demo

Em um clone Windows, com Ubuntu WSL e systemd do usuário disponíveis, prepare as dependências do projeto na raiz do clone em **Bash/WSL**.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r noc/requirements.txt
```

Na mesma raiz, em **PowerShell/Windows**, a partida da visita usa um único comando sem entrada interativa.

```powershell
pwsh -NoProfile -NonInteractive -File .\tools\Abrir-AtlasBanca.ps1 -VisitaLocal
```

O comando imprime `http://127.0.0.1:5241/` quando o servidor responde como visitante. Abra o endereço em uma aba do navegador. Repita o comando para reutilizar a unidade do mesmo perfil. Para um ensaio em outra porta, acrescente `-Porta 5250`. Se necessário, escolha a distribuição com `-Distribuicao`, o venv com `-PythonLinux '/caminho/do/venv/bin/python'` e o diretório de estado 0700 no WSL com `-EstadoLinux '/caminho/privado'`. Os padrões são Ubuntu, `.venv/bin/python` do clone e `$HOME/.local/state/atlas-visita-<porta>` da conta WSL. Se a porta pertence a outra instalação, o comando informa o conflito. Em uma instalação sem matrícula, a primeira página apresenta a topologia declarada.

Para usar o preparo manual de uma unidade integrada em novo perfil, o responsável pode permitir que a URL da bancada abra diretamente em um navegador sem sessão. Em Bash/WSL, execute `export CAMPUS_VISITA_LOCAL=1` antes de `preparar` na etapa 1. O preparo persiste a escolha para os próximos inícios daquela unidade. Sem essa opção, a página de entrada continua sendo o primeiro passo.

Com a unidade ativa, abra `http://127.0.0.1:5241/` no Windows (substitua a porta se escolheu outra). A visita mostra os quatro nós e três enlaces do projeto público **Site Demo**. O mapa e as interfaces ilustram o desenho declarado. A conta de operador vê os sites locais e pode coletar dados dos equipamentos matriculados. Para assumir essa função, use o atalho privado ou **Entrar como operador** e a senha da aplicação, se configurada. O endereço, sozinho, não autoriza leituras de CLI, histórico, backup ou aplicação de configuração.

Para testar em primeiro plano em outro estado e porta livres, use `python -B -m campus.banca --integrado --visita-local --porta 5250`. Acesse `http://127.0.0.1:5250/` e encerre essa execução de teste com Ctrl+C. Cada unidade com atalho mantém sua própria configuração de início.

## Preparo único pelo responsável do laboratório

Use um clone local, a distribuição WSL com systemd de usuário ativo e o ambiente Python do projeto. Na raiz do clone, em **Bash/WSL**, ative o venv. Use o mesmo usuário, checkout, executável e estado Linux nas duas etapas abaixo. O exemplo usa a porta local 5241.

**1. Registre o perfil privado do servidor.** Se a própria unidade integrada já atender nessa porta, basta indicar seu estado. O comando verifica a unidade em uso e registra as referências de gerência que ela já utiliza. O processo continua atendendo.

```bash
export CAMPUS_STATE_DIR="$HOME/.local/state/atlas-banca"
python -c 'import sys; print(sys.executable)'
python -B -m tools.inicio_banca preparar --porta 5241
```

Em uma **instalação nova**, conclua a [matrícula das caixas](BANCA.md) e defina as variáveis da instalação **antes** de executar `preparar`. Para incluir o galpão Linux, informe `CAMPUS_LINUX_MANIFEST` com o caminho absoluto do cadastro, `NOC_MGMT_CIDR` com sua rede de gerência e `CAMPUS_LINUX_RUNTIME=gns3` se os nós rodam no GNS3. Para IOS matriculado, informe `CAMPUS_IOS_STATE_DIR` com o estado Cisco e os parâmetros GNS3 do avaliador quando usados. Na ausência de matrículas, o Site Demo informa a disponibilidade de cada caixa.

O preparo guarda as referências, o caminho do checkout e o venv num arquivo 0600 em `$CAMPUS_STATE_DIR/.banca-inicio-5241.json`. As chaves e senhas permanecem nos cadastros privados originais. Uma divergência de estado, perfil ou matrícula interrompe a operação. O ensaio com matrícula Linux tem um [roteiro próprio](GALPAO-GNS3.md).

**2. Instale o atalho.** Em **PowerShell/Windows**, na raiz do clone, substitua os dois campos entre sinais de menor e maior pelos caminhos absolutos da etapa anterior:

```powershell
.\tools\Abrir-AtlasBanca.ps1 -InstalarAtalho -InicioIntegrado -Porta 5241 -Distribuicao Ubuntu -EstadoLinux '<estado-absoluto-linux>' -PythonLinux '<executavel-python-linux>'
```

O comando cria **Abrir Atlas Banca** na Área de Trabalho. O duplo clique usa PowerShell 7 quando disponível, com `RemoteSigned` limitado ao processo, e abre um perfil de Chrome exclusivo do Atlas. O lançador também reconhece Edge. Nesta estação, o atalho utiliza PowerShell 7. A origem do exemplo é `http://127.0.0.1:5241`. Ao alterar os caminhos da instalação, prepare um perfil correspondente e reinstale o atalho.

### O que acontece no duplo clique

1. O Windows confere se a porta está livre ou reservada por um relay WSL em loopback. No Ubuntu, o auxiliar aceita somente a unidade transitória de usuário `atlas-galpao-banca-5241.service` com checkout, venv, modo integrado e estado correspondentes. Confere também que o PID da unidade detém o socket de escuta exclusivo de 127.0.0.1.
2. Se a porta e o nome estiverem livres, o auxiliar solicita ao systemd de usuário que inicie o processo com o perfil salvo. Se a unidade estiver ativa com o mesmo perfil, reutiliza o PID. Um ocupante conflitante recebe diagnóstico e continua em execução. GNS3 e seus nós precisam estar preparados para operações contra as caixas.
3. O Windows confirma a resposta da origem. O lançador emite o convite local. Após entrar, o operador pode coletar, preparar o delta, conferir e criar backup na sessão autorizada. Cada nova abertura do atalho emite outro convite. Reiniciar apenas o portal invalida a sessão anterior e conserva os arquivos da mesma área privada.

Para reproduzir o teste de infraestrutura no **Bash/WSL**, rode `ATLAS_TESTE_SYSTEMD=1 python -m unittest -v tools.test_inicio_banca`. Os testes usam estado e porta efêmeros, passam pelo servidor integrado e conferem reutilização, reinício e recusa de conflitos. O ensaio Windows do atalho gerou, em 4,0 segundos, a sequência de início com porta livre e login HTTP 200 em perfil de Chrome novo. Para QA, `-DiretorioAtalho <pasta-existente>` instala um atalho descartável nessa pasta. A variável de processo `ATLAS_BANCA_PERFIL_TESTE` aceita apenas 32 dígitos hexadecimais minúsculos e seleciona um subperfil isolado de navegador.

### Login opcional da aplicação

Para entrar digitando o endereço em um navegador novo, defina antes uma senha **da aplicação**. Em outro **Bash/WSL**, com o mesmo estado e venv do servidor, execute `python -m campus.banca --definir-senha`. O preparo pede a senha em entrada oculta e guarda somente o verificador privado. A banca poderá entrar em `http://127.0.0.1:5241/entrar`. O login tem limite de tentativas. A senha pessoal da aplicação e a chave de automação dos nós têm finalidades distintas. O atalho executa o script local sob RemoteSigned apenas nesse processo do Windows PowerShell e respeita as políticas de grupo da estação.

## O que autoriza cada acesso

- O processo da conta local emite um convite aleatório de 256 bits no estado protegido. Um arquivo HTML de entrada com validade de 90 segundos abre no navegador. No Windows, sua cópia herda uma ACL exclusiva do usuário. A versão do WSL fica em pasta 0700 com arquivo 0600. A linha de comando, a URL e os logs HTTP contêm apenas o caminho ou a rota.
- O navegador entrega o convite em um POST de navegação. A recepção só aceita conexão direta ao socket da bancada, Host canônico, documento de topo e origem opaca do arquivo local. Valida o convite, o consome e abre uma transição de até 30 segundos. O processo verifica porta, instância e expiração. O acesso aos equipamentos continua bloqueado nessa etapa.
- A página da própria origem finaliza o acesso em um segundo POST com nonce CSRF e cookie. O backend troca o nonce e assina a sessão com expiração. O cookie usa HttpOnly e SameSite=Strict. O atalho comum remove a cópia temporária no Windows após a recepção ou expiração. Reiniciar o servidor invalida cookies e convites anteriores.
- A aplicação confere o socket de escuta IPv4 em 127.0.0.1, o peer local, a origem e a porta. Recusa peers externos e cabeçalhos de encaminhamento. Mantenha a porta exclusiva do operador, sem proxy TCP ou redirecionamento externo: um intermediário que termina a conexão TCP localmente pode aparecer no socket como processo da própria máquina. Requisições POST de operação exigem sessão autorizada, nonce e origem exata. A sessão da aplicação permite pedir operações tipadas; o driver usa sua própria matrícula da caixa, chave de host e credencial backend. Um operador remoto precisa de uma implantação autenticada adequada; o modo da banca aceita somente o acesso local.
- O responsável deve usar uma conta local de confiança. Acesso à conta Windows e aos arquivos privados do usuário WSL já concede a capacidade de emitir convites. O atalho serve o operador dessa conta no computador do laboratório.

## Verificação reproduzível

Em **Bash/WSL** no clone com o venv ativo:

```bash
python -m unittest campus.test_bench_session campus.test_local_session -v
```

Os testes abrem sockets TCP de loopback efêmeros. Verificam escuta, Host, outra origem, peer remoto, CSRF inválido, proxy, reprodução/expiração do convite, expiração da sessão e login opcional. Na fixture, fazem um backup com a primeira sessão, reiniciam a aplicação, comprovam a rejeição do cookie antigo e conferem ID e SHA-256 após nova entrada. A evidência contra a bridge Linux do GNS3 vem do caderno do galpão.

Se aparecer a tela pública de acesso ou o fluxo de uma revisão anterior, confira a porta e abra **Abrir Atlas Banca**. Se a janela indicar porta ocupada, identifique o processo e escolha outra porta livre para o ensaio. Se a recepção exibir erro de convite, reabra o atalho. Se a aplicação informar que a matrícula está incompleta, confira o manifesto e a credencial privada do equipamento no backend.
