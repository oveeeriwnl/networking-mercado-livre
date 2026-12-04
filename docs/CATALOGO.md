# Catálogo do Atlas

O inventário combina as quatro caixas do cenário com fichas locais opcionais. Para localizar uma ficha, use parte do nome, do IP ou do número de série. Também é possível combinar termos de campos diferentes. A busca ignora maiúsculas e acentos. Em **Filtros**, combine função, estado, plataforma e uso. O filtro **Uso** aparece quando há fichas adicionais.

Os quatro alvos do cenário aparecem em **Automação**. Em **Somente catálogo**, o botão expande a ficha na barra lateral e mostra plataforma e serial declarados. O estado operacional aparece como desconhecido. A caixa aberta na bancada continua selecionada. As opções de 5, 10 ou 25 registros por página operam sobre o resultado filtrado.

## Cadastrar e editar no portal

Na sessão autorizada, selecione o Site e abra **Cadastrar equipamento** no inventário. Informe nome, IP, porta, modelo declarado e papel. O servidor valida o IP pela rede de gerência desse Site antes de persistir a ficha. Entradas novas são consultivas: endereço e porta são metadados, e o Atlas nunca abre SSH a partir deles. A rota operacional usa a matrícula privada com o destino aprovado, credencial do backend e chave de host conferida.

Em **Editar equipamento**, uma ficha consultiva conserva seu ID. Nas caixas operacionais, a edição permite alterar nome e modelo declarados. IP, porta, Site e papel pertencem ao perfil do laboratório. A série observada vem da leitura da caixa. A separação mantém a identidade usada na topologia e nos backups ao renomear uma ficha.

Sem leitura da caixa, a proposta pode ser exibida como rascunho no perfil correspondente, sem emitir token de aplicação. Depois de ler o IOS matriculado, compare o running observado, o delta e a revisão indicada antes de aplicar. A aplicação abre outra sessão, relê o estado e valida a identidade antes de escrever.

## Cadastrar fichas no Linux

Crie `catalog.json` no diretório privado efetivamente usado pelo processo. No modo de laboratório, o padrão é `~/.local/state/ml-campus` e a opção de ambiente é `CAMPUS_STATE_DIR`. Para a demonstração, o padrão é `~/.local/state/ml-campus-fixture` e a opção é `CAMPUS_FIXTURE_DIR`. Inicie o portal ao menos uma vez para criar o diretório e, na demonstração, seu marcador.

No Bash do Linux, como o mesmo usuário que executa o portal:

```bash
cd "${CAMPUS_STATE_DIR:-$HOME/.local/state/ml-campus}"
umask 077
${EDITOR:-vi} catalog.json
chmod 600 catalog.json
```

Para a demonstração, troque o primeiro comando por `cd "${CAMPUS_FIXTURE_DIR:-$HOME/.local/state/ml-campus-fixture}"`. O conteúdo abaixo é um exemplo fictício e usa um IP reservado à documentação.

```json
[
  {
    "id": "reserva-a",
    "name": "Switch de reserva A",
    "ip": "192.0.2.30",
    "role": "access",
    "platform": "Modelo cadastrado",
    "serial_declared": "EXEMPLO-030"
  }
]
```

Os campos obrigatórios são `id`, `name`, `ip`, `role` e `platform`. A série `serial_declared` é opcional. Os códigos de função `core`, `access` e `router` usam os rótulos e ícones do campus. Outras funções aparecem pelo texto cadastrado. Cada ID, nome e endereço deve ser único, inclusive em relação aos quatro alvos. O IP aceita IPv4 ou IPv6 numérico. O arquivo admite até 1.000 fichas e 256 KiB. Dados de acesso pertencem ao cadastro privado dos alvos, separado das fichas.

Recarregue a página para reler o arquivo. Se o catálogo estiver inválido, a barra lateral mostra um aviso; as quatro caixas continuam disponíveis. Confira primeiro a linha lógica indicada, os campos, o proprietário do arquivo e o modo 0600.

O ensaio com 56 fichas sintéticas está em [tests/catalog.browser.fixture.js](../tests/catalog.browser.fixture.js). Na raiz do clone, com Node e Chrome ou Chromium instalados, execute `node --test tests/operations.browser.test.js`. A regressão da API integra `python -m unittest campus.test_api campus.test_catalog` no ambiente Python do projeto.

## Sites da bancada

O perfil Linux lê os alvos matriculados no manifesto privado. As fichas consultivas de `catalog.json` são opcionais. Um registro pode ter o campo `site` com o ID da sua localidade. Cadastros antigos sem esse campo continuam acessíveis em **Sem site atribuído** quando o cenário tem sites. As fichas sintéticas do teste de paginação ficam exclusivamente em `tests/`.

O seletor **Site** filtra inventário, busca e mapa. O mapa exige duas pontas conhecidas no site selecionado. A seleção persiste neste navegador e nesta origem do portal, por cenário. Um site declarado sem alvos abre vazio. O filtro organiza a visualização do operador. A autorização usa sessão e cadastro de destinos do backend.

Para distribuir os nós de um cenário por localidade, crie `sites.json` no mesmo diretório privado que `catalog.json` (arquivo 0600). A configuração é lida ao iniciar o Atlas. O exemplo abaixo é ilustrativo. Substitua os IDs de nós pelos IDs existentes no manifesto.

```json
{
  "sites": [
    {"id": "norte", "name": "Galpão Norte"},
    {"id": "sul", "name": "Galpão Sul"}
  ],
  "default_site": "norte",
  "assignments": {"s1": "norte", "s2": "sul"}
}
```

A lista aceita localidades vazias. Atribuições a nós inexistentes, IDs repetidos ou um site padrão ausente interrompem a inicialização com indicação para conferir `sites.json`. A localização mantém o mesmo ID, pin, credencial e histórico de backup da caixa.

## Credenciais e operações IOS

Na ficha operacional, **Atualizar acesso SSH** recebe o usuário da caixa e uma senha nova em campo mascarado. Campos em branco mantêm o valor anterior. A primeira matrícula exige os dois valores e a chave pública de host previamente conferida na console. O backend usa o cadastro IOS privado e grava a senha em arquivo 0600, separado dos metadados exportáveis. A interface não recupera a senha anterior. A senha da aplicação serve apenas ao operador do portal.

No Linux da aplicação, o responsável seleciona a raiz privada de matrícula com `CAMPUS_IOS_STATE_DIR` e prepara o pin `<id>.known_hosts` em modo 0600 dentro dela. Para um alvo já matriculado, a edição reaproveita o pin existente. A configuração do site define os endpoints aceitos. A chave da console deve coincidir com a chave oferecida pelo equipamento antes do primeiro login. O pin também é exigido pelo Netmiko em cada nova sessão. A mudança de credencial invalida leituras e prévias anteriores da caixa.

A ação **Salvar configuração (NVRAM)** parte de uma leitura recente. A confirmação nomeia a caixa e avisa que o comando persiste toda a running atual. O backend confere de novo a identidade e a revisão, envia `write memory` e detalha em separado a confirmação do IOS e a releitura da startup. Se os nomes forem mantidos em base de VLAN separada, o resultado indica o limite da conferência. O rascunho e o backup têm ações próprias.

## Terminal manual do laboratório

O perfil integrado da bancada pode liberar **Terminal IOS** por ID em `CAMPUS_TERMINAL_IOS_IDS`, por exemplo `access-01`. Use somente caixas de laboratório com gerência isolada, matrícula privada e chave conferida. A opção requer sessão de operador já autenticada no loopback. Use a CLI de consulta do perfil normal para os demais nós. O terminal usa a sessão SSH do IOS e o prompt daquele Cisco. A troca de caixa e o encerramento da sessão local fecham o canal. Alterações manuais exigem releitura antes de gerar uma nova prévia.

Para conferir em IOS, abra o terminal da caixa matriculada, digite `show version` e `show vlan brief`, observe uma sugestão antes de enviar e entre e saia de configuração sem alterar a caixa. Compare o prompt e a identidade com a console privada. O ensaio do formulário clássico em CML é independente da comprovação do terminal.
