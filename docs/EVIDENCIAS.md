# Evidências de execução

## Formulário e backend com CLI simulada

Execução em 3 de dezembro de 2026 no WSL `JuniperLab`, com Python 3.12.3, Flask 3.1.3 e Netmiko 4.6.0 na venv exclusiva do projeto. A suíte completa passou em **31 testes**. São 21 testes do backend com fixtures, filesystem Linux e driver em memória, nove testes da interface pelo cliente de testes do Flask e um ciclo HTTP por TCP em loopback.

No ciclo HTTP, um cliente abriu a página, leu os campos do HTML e preservou o cookie e o token CSRF. Um GET e quatro POSTs receberam HTTP 200. O formulário chamou a função de produção `switch_ops.run`. A conexão com o equipamento foi substituída pela `IOSFixture`, que manteve o estado entre as solicitações. O teste conferiu a tabela renderizada e consultou `show vlan brief` na fixture. O diretório temporário de backups foi removido ao encerrar.

### Primeira aplicação

| Item | Antes na fixture | Esperado no formulário | Observado após aplicação |
| --- | --- | --- | --- |
| Hostname | `IOS-BASE` | `SWITCH-AUTOMATIZADO` | `SWITCH-AUTOMATIZADO` |
| VLAN 10 | Ausente | `VLAN_DADOS` | `VLAN_DADOS` |
| VLAN 20 | `OLD` | `VLAN_VOZ` | `VLAN_VOZ` |
| VLAN 50 | Ausente | `VLAN_SEGURANÇA` | `VLAN_SEGURANÇA` |

As quatro comparações retornaram conformidade. A fixture confirmou `write memory` uma vez e expôs os nomes na leitura simulada do `startup-config`. O backend gravou e releu o backup temporário. O teste de backend também verificou que a VLAN 101, fora do pedido, conservou o nome `FORA_DO_PEDIDO`.

### Reaplicação e validação somente leitura

| Ação do formulário | Esperado na VLAN 20 | Observado na VLAN 20 | Resultado | Comandos de alteração / novos saves |
| --- | --- | --- | --- | --- |
| Aplicar e validar novamente | `VLAN_VOZ` | `VLAN_VOZ` | Quatro itens conformes, delta vazio e novo backup verificado | 0 / 0 |
| Somente validar após editar a VLAN 20 | `VLAN_VOZ_TESTE` | `VLAN_VOZ` | Divergência na VLAN 20. Os outros três itens continuaram conformes | 0 / 0 |
| Somente validar após restaurar o campo | `VLAN_VOZ` | `VLAN_VOZ` | Quatro itens conformes | 0 / 0 |

As duas validações somente leitura preservaram o conjunto de arquivos de backup. Ao final, a saída da consulta simulada `show vlan brief` coincidiu com a da primeira aplicação.

### Reprodução

No **Bash WSL**, abra a raiz do clone e ative a venv instalada conforme o README. Execute a suíte.

```bash
python -B -m unittest discover -s tests -v
```

A saída esperada contém `test_aceitacao_http_com_cli_simulada ... ok`, cinco acessos locais e `OK` ao final. Se a importação de Flask falhar, confira `python -m pip show Flask` na mesma venv. Se a comparação de uma linha falhar, o teste identifica a linha esperada e a tabela recebida. Consulte `tests/test_web.py` para o ciclo HTTP e `tests/test_switch.py` para a CLI e as falhas simuladas.

## Aceitação no switch

Permanecem pendentes o acesso SSH a um IOS L2 autorizado e a comprovação de hostname, nomes de VLAN, persistência e backup nesse equipamento. Em particular, a leitura de `VLAN_SEGURANÇA` acima veio da fixture. A suíte também simulou um equipamento que retorna `VLAN_SEGURANCA` e verificou que a aplicação exibe a divergência e interrompe o save. O comportamento do `Ç` na imagem selecionada precisa de leitura direta no NOS.

## Capturas no navegador Windows

O formulário do processo real foi aberto na porta 5188. O ciclo abaixo ocorreu no navegador integrado do Codex, no Windows conectado, com `tests.demo_fixture` em processo separado na porta 5190. O operador clicou em aplicar, repetiu com delta vazio, editou apenas o campo da VLAN 20, validou, restaurou o campo e validou novamente. O cabeçalho de cada captura de resultado identifica a CLI simulada.

![Formulário do serviço Flask real, antes de enviar](formulario.jpg)

![Aplicação na fixture com antes, esperado e observado](aplicacao-fixture.jpg)

![Alerta da fixture com VLAN_VOZ_TESTE como esperado e VLAN_VOZ como observado](alerta-fixture.jpg)

Para repetir no Bash WSL com a venv ativa, rode `python -m tests.demo_fixture` e abra `http://127.0.0.1:5190/` no Windows. O último POST de restauração exibiu quatro itens conformes. Ao encerrar a coleta, as portas temporárias foram liberadas.

O teste `tests.test_switch.TestDriverIOS.test_driver_real_sobre_canal_em_memoria` exercitou o driver Cisco IOS do Netmiko 4.6.0 em canal local sintético, incluindo troca de prompt e envio de `Ç` (bytes UTF-8 `c3 87`). Esse ensaio não negociou SSH e não executou software da Cisco.

O teste de arquivo executado no WSL confirmou o caminho relativo à home, diretório 0700, arquivo 0600 e mapa de VLANs relido. O Netmiko emitiu um aviso de depreciação de DSA ao importar um driver de outro fabricante. O ensaio Cisco passou.
