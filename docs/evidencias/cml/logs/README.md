# Saídas coletadas · Cisco IOS no CML

| Arquivo | O que comprova |
| --- | --- |
| [Console durante a aplicação](access-01-console-aplicacao.txt) | Janela coletada: sessões SSH, evento de configuração e novo prompt. |
| [Console após a aplicação](access-01-console-pos-aplicacao.txt) | Saídas completas dos comandos enviados: hostname na running e startup, mais `show vlan id 20`. |
| [Verificação dos backups na APP](app-verificacao-dos-backups.txt) | Saídas de `wc`, `sha256sum` e do filtro de VLANs na cópia do ACCESS-01. |
| [antes-e-depois.md](antes-e-depois.md) | Mudanças por switch, com a origem de cada leitura. |
| [show-running-config.txt](show-running-config.txt) | Trechos das configurações baixadas de ACCESS-01 e ACCESS-02; hostname final conferido na running e na startup pelo console. |
| [show-vlan.txt](show-vlan.txt) | VLANs 10/20/50 retornadas pela consulta remota no ACCESS-02; VLAN 20 preservada após a divergência no ACCESS-01. |
| [estado-inicial-sw-boot.txt](estado-inicial-sw-boot.txt) | Versão do Cisco, privilégio e ausência das VLANs do desafio antes da automação no ensaio clássico. |
| [ios-console-recorte.txt](ios-console-recorte.txt) | Horários de autenticação, eventos de configuração e releitura no console. |
| [backup-recibos.jsonl](backup-recibos.jsonl) | Tamanho e SHA-256 verificados para os dois backups baixados na APP. |

Os arquivos são recortes das saídas coletadas, não configurações completas. O SHA-256 nos recibos é do backup original, não dos recortes publicados. A [galeria](../README.md) relaciona os arquivos com os prints. Os cadernos do [Atlas Campus](../../../EVIDENCIA-ATLAS-CML.md) e do [formulário clássico](../../../EVIDENCIA-CML.md) descrevem ensaios distintos.

## Arquivos completos para uma nova execução

No console IOS, colete `show running-config` e `show vlan brief` antes e depois no mesmo switch, e `show startup-config` depois do salvamento. Guarde o arquivo de origem e, quando possível, seu SHA-256 em privado. Para o repositório, copie as saídas na íntegra, sem remontar linhas por screenshots. Retire valores de senhas, hashes de credenciais, chaves privadas, PSKs, comunidades SNMP e tokens, mantendo as demais linhas e marcando as substituições. Identifique caixa, horário UTC, comando e etapa. Os arquivos integrais originais do ensaio de referência não foram localizados neste repositório; os arquivos acima são as coletas publicadas e têm seu alcance indicado.
