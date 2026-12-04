# Credenciais de automação do Atlas Campus

Cadastre cada caixa uma vez no servidor do portal. Ao abrir **Ler**, **Prévia**, **Aplicar**, **Backups** ou **Comparar**, o backend seleciona o perfil pelo ID da caixa e abre a sessão SSH com o pin correspondente. O mesmo cadastro atende a sessões novas do navegador e a reinicializações com o mesmo diretório de estado. A autorização do navegador e a conta SSH da caixa têm finalidades distintas.

## Ficha de provisionamento

| Campo | Preencher privadamente no servidor |
|---|---|
| Caixa | `<ID_CADASTRADO>` |
| Usuário de automação | `<USUÁRIO_AUTORIZADO_NA_CAIXA>` |
| Senha de automação | `<SEGREDO_LOCAL>` no arquivo referenciado por `password_file` |
| Senha de enable, quando o IOS pedir | `<SEGREDO_ENABLE_LOCAL>` no arquivo referenciado por `secret_file` |
| Série declarada | `<SÉRIE_CONFERIDA_NO_CONSOLE>` |
| Chave pública do servidor SSH | Pin do IP da caixa obtido por canal independente, em `known_hosts` |

Os campos entre sinais de menor e maior são marcadores. Mantenha valores reais no estado local do operador ou no cofre usado pela bancada. O cadastro salvo no servidor é a ficha que o aplicativo utiliza.

## Cadastrar uma caixa Cisco

No gerador da bancada, `console-inputs` cria um segredo aleatório por caixa. Pelo console privado da caixa, aplique o bootstrap, confira a série e a chave do servidor SSH. Na mesma sessão Bash Linux que definiu o cenário e `CAMPUS_STATE_DIR`, execute `python3 -B lab/campus/campus.py enroll access-01 --console` para inscrever ACCESS-01. Repita para os equipamentos verificados. A matrícula preenche o cadastro com usuário, referências de arquivos e série. [Passos para o GNS3](GNS3.md#bootstrap-pin-e-acesso) · [Procedimento Containerlab](../lab/campus/README.md).

Para um provisionamento manual autorizado, o exemplo a seguir mostra uma entrada de `$CAMPUS_STATE_DIR/targets.json`. Substitua os marcadores em um editor local privado. Cada caminho no JSON deve ser absoluto, sem `~` ou variáveis de shell. Preserve as entradas existentes. A omissão de `secret_file` é adequada quando a conta já tem o privilégio necessário.

```json
{
  "access-01": {
    "username": "<USUÁRIO_AUTORIZADO_NA_CAIXA>",
    "password_file": "<ESTADO_ABSOLUTO>/credenciais/access-01.senha",
    "secret_file": "<ESTADO_ABSOLUTO>/credenciais/access-01.enable",
    "known_hosts": "<ESTADO_ABSOLUTO>/credenciais/access-01.known_hosts",
    "expected_serial": "<SÉRIE_CONFERIDA_NO_CONSOLE>"
  }
}
```

Use `umask 077` na sessão de provisionamento. O diretório de estado e os subdiretórios de credenciais devem pertencer ao usuário do processo Linux e ter modo 0700. O manifesto, senhas e pins devem ser arquivos regulares 0600 do mesmo usuário, em filesystem Linux local, fora do Git. Guarde uma senha por arquivo, em uma linha. O portal verifica o caminho efetivo e rejeita links e referências fora do estado privado. Se uma instalação antiga usava arquivos externos, coloque cópias privadas no novo diretório e ajuste as referências localmente. Preserve o pin e a identidade originais para reencontrar o histórico de backups.

O destino SSH vem do desenho local aprovado. A chave precisa corresponder ao IP da caixa antes da conexão. IP, porta, pin e senha não são campos editáveis pelo navegador. A divergência de série observada impede uma escrita que dependa da identidade. Confirme mudanças de chave ou substituições de equipamento pelo console antes de renovar o cadastro.

## Reutilizar e conferir sem mostrar senhas

1. No portal, abra a caixa, faça uma leitura e capture um **Backup**. Anote somente o ID, a fonte e o SHA-256 devolvidos.
2. Reinicie **somente a instância do portal da bancada** com o mesmo estado. Abra outra sessão local permitida. Selecione a mesma caixa, consulte o histórico e compare o registro anterior. ID e SHA devem coincidir. Uma prévia e o backup reutilizam o perfil, sem passar o usuário ou a senha da caixa no pedido HTTP.
3. Para investigar falha de preparo, confira o caminho absoluto, a propriedade e os modos com `stat -c '%a %U %n' -- ARQUIVO` na console privada da APP. Para falha de SSH, confira primeiro alcance, pin e usuário no console da caixa. Retenha apenas metadados sanitizados na evidência.

Na fixture, uma área nova recebe quatro referências de senha independentes e pins sintéticos. Um manifesto já existente conserva suas referências, inclusive as das demonstrações antigas. As credenciais da fixture só atendem ao transporte simulado; o aceite de autenticação em IOS exige equipamento autorizado.

## Reproduzir a prova HTTP

Na raiz do clone, com o Python e as dependências do portal ativos em Linux, execute:

```bash
python -B tools/provar_perfis_fixture.py
```

O comando inicia duas instâncias sucessivas da fixture em portas dinâmicas de loopback e usa uma sessão HTTP nova em cada instância. Confere quatro referências de autenticação, lê ACCESS-01 e ACCESS-02, cria o backup de running, altera o hostname sintético e reinicia o processo com o mesmo estado temporário. O recibo JSON contém ID e hash do backup, a divergência encontrada após o reinício, a recusa da mesma referência em outra caixa e o resultado após restauração. A área temporária é descartada ao terminar.
