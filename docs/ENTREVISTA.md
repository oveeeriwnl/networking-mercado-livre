# Apresentação técnica · dez minutos

Comece pelo [README](../README.md) e pelas [evidências Cisco IOS no CML](evidencias/cml/README.md). Separe os resultados: o IOS foi exercitado no CML; as telas de fixture ilustram o fluxo sem equipamento; e o bônus VPN foi executado em strongSwan/Libreswan, não nos firewalls comerciais.

| Tempo | O que mostrar e dizer |
|---|---|
| 0:00–1:00 | Apresente as duas entregas e abra o [README](../README.md). No ensaio IOS, o navegador e o Flask/Netmiko rodaram na APP do CML. O navegador não abre SSH: o backend acessa o switch pela rede de gerência. O ensaio GNS3 publicado usa Linux; não é a mesma prova. |
| 1:00–2:00 | Mostre o [antes/depois coletado](evidencias/cml/logs/antes-e-depois.md), `show version`, o hostname e a tabela de VLANs. Abra o formulário com os três pares editáveis. A VLAN 50 foi validada com `VLAN_SEGURANCA`, grafia retornada pela imagem IOL. |
| 2:00–4:00 | Siga `VLAN_VOZ` desde o clique. No navegador, `POST /` leva o par ID/nome e a ação. Em `app.py`, `index` verifica token, campos e cardinalidade. `validated_vlans` detecta duplicidades antes de formar o mapa. `switch_ops.run` valida de novo, lê o alvo fixo no servidor e abre SSH com chave conferida. `capture` lê hostname e `show vlan brief`. `plan` escolhe somente diferenças. Se o nome atual da 20 já coincide, omite o comando. Caso contrário, `apply_delta` envia `vlan 20` e `name VLAN_VOZ`. A mudança de hostname vem por último. `to_exec` volta ao EXEC e atualiza o prompt. `capture` relê os dados e `rows` forma a linha da tabela HTML. Mostre a célula observada. |
| 4:00–5:30 | Diferencie estado ativo (releitura da CLI), NVRAM (`write memory` mais `show startup-config`) e recuperação (JSON relido). Abra `persist` e `backup`. Quando a startup omitir nomes, a presença de `vlan.dat` só confirma o arquivo. Para provar que a VLAN voltou depois do boot, compare o mesmo nome na CLI após um reinício controlado. Demonstre a conferência seletiva do backup do README em terminal privado. |
| 5:30–6:30 | Mostre delta vazio ao reaplicar os mesmos valores. A conferência posterior pode gerar novo backup no formulário clássico. No Atlas, o ensaio **Somente validar** comparou `VLAN_VOZ_TESTE` a `VLAN_VOZ`, sem escrita. Mostre a [releitura no IOS](evidencias/cml/logs/access-01-console-pos-aplicacao.txt); o print ilustrativo do alerta é da fixture. |
| 6:30–7:30 | Mostre a [conferência dos backups baixados](evidencias/cml/logs/app-verificacao-dos-backups.txt): tamanho e SHA-256 dos arquivos conferem com os recibos. Não declare restauração nem Stop/Start do Cisco como testados. |
| 7:30–9:30 | Abra o [plano FortiGate ↔ Palo Alto](PLANO_VPN_IPSEC.md). Explique rota, política, seletores e o commit PAN-OS. Em seguida use o [registro strongSwan ↔ Libreswan](../lab/vpn/evidencia.txt): ausência da rota de retorno, deltas `+2,+2,0,0` (A enc, B dec, B enc, A dec) e recuperação `2/2` após restaurá-la. Não atribua esse resultado aos appliances comerciais. |
| 9:30–10:00 | Abra o [scorecard do Challenge 2](ACEITE-CHALLENGE-2.md) e o [histórico de commits da main](https://github.com/oveeeriwnl/networking-mercado-livre/commits/main/). Encerre distinguindo o que foi observado no IOS, o que foi medido entre os peers Linux e o que ainda é plano para os firewalls comerciais. |

## Coletas adicionais para uma nova execução em IOS

Guarde apenas trechos públicos necessários. Identifique versão sem serial/licença, NOS, data UTC, nome lógico do nó e ação. Uma folha de aceite precisa de quatro registros vinculados à mesma instância.

1. **Antes e depois.** Em cada ponto, salve hostname e linhas completas das VLANs de `show vlan brief` e a tela da operação. Anote o nome literal da VLAN 50.
2. **Save e backup.** Anote retorno do save, campos presentes no startup, informação da base VLAN e o resultado da verificação privada do arquivo. Registre separadamente qualquer teste após reinício. O conteúdo bruto permanece privado.
3. **Reaplicação e alerta.** Guarde o delta vazio e o alerta que mostra o mesmo ID com nomes esperado e observado diferentes. Pela CLI, verifique o nome real antes e depois do alerta. Restaure apenas o campo no navegador.
4. **Caminho de dados.** Com as portas exclusivamente de teste associadas à VLAN 20, registre MACs anonimizados por rótulo A/B, portas e deltas Tx/Rx. Na VPN, marque exemplos da documentação como hipotéticos até haver coleta em firewalls.
