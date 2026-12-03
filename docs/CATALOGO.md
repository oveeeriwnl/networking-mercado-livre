# Catálogo do Atlas

O inventário combina as quatro caixas do cenário com fichas locais opcionais. Para localizar uma ficha, use parte do nome, do IP ou do número de série. Também é possível combinar termos de campos diferentes. A busca ignora maiúsculas e acentos. Em **Filtros**, combine função, estado, plataforma e uso. O filtro **Uso** aparece quando há fichas adicionais.

Os quatro alvos do cenário aparecem em **Automação**. Em **Somente catálogo**, o botão expande a ficha na barra lateral e mostra plataforma e serial declarados. O estado operacional aparece como desconhecido. A caixa aberta na bancada continua selecionada. As opções de 5, 10 ou 25 registros por página operam sobre o resultado filtrado.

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
