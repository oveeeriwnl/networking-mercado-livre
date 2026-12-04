# Saídas coletadas · Cisco IOS no CML

| Arquivo | O que comprova |
| --- | --- |
| [antes-e-depois.md](antes-e-depois.md) | Mudanças por switch, com a origem de cada leitura. |
| [show-running-config.txt](show-running-config.txt) | Trechos das configurações baixadas de ACCESS-01 e ACCESS-02; hostname final conferido na running e na startup pelo console. |
| [show-vlan.txt](show-vlan.txt) | VLANs 10/20/50 retornadas pela consulta remota no ACCESS-02; VLAN 20 preservada após a divergência no ACCESS-01. |
| [estado-inicial-sw-boot.txt](estado-inicial-sw-boot.txt) | Versão do Cisco, privilégio e ausência das VLANs do desafio antes da automação no ensaio clássico. |
| [ios-console-recorte.txt](ios-console-recorte.txt) | Horários de autenticação, eventos de configuração e releitura no console. |
| [backup-recibos.jsonl](backup-recibos.jsonl) | Tamanho e SHA-256 verificados para os dois backups baixados na APP. |

Os arquivos são recortes das saídas coletadas, não configurações completas. O SHA-256 nos recibos é do backup original, não dos recortes publicados. A [galeria](../README.md) relaciona os arquivos com os prints. Os cadernos do [Atlas Campus](../../../EVIDENCIA-ATLAS-CML.md) e do [formulário clássico](../../../EVIDENCIA-CML.md) descrevem ensaios distintos.
