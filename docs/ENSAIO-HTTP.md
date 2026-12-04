# Ensaio HTTP do painel NETCONF no Windows

PowerShell fez GET e POST em `http://127.0.0.1:5192` com a sessão local do navegador reproduzida por cookie e token. Cada POST de aplicação consumiu uma prévia específica daquele alvo. A tabela contém os valores retornados nas respostas. Infraestrutura do ensaio: cliente Flask no WSL, duas sessões de gerência sobre SSH para agentes Linux com bridge e interfaces veth.

| Alvo e operação | Esperado | Running relido | Startup relido | Campos com delta | RPC de edição |
|---|---|---|---|---:|---|
| s2 · alterar hostname | ML-S2-NOC | ML-S2-NOC | ML-S2-NOC | 1 | edit-config running |
| s2 · reaplicar | ML-S2-NOC | ML-S2-NOC | ML-S2-NOC | 0 | nenhuma |
| s2 · restaurar | ML-S2 | ML-S2 | ML-S2 | 1 | edit-config running |

O hostname de s1 foi lido antes e depois da mudança em s2: `ML-S1` e `ML-S1`. Na mudança de s2, o cliente registrou, em ordem:

```text
lock running: ok
lock startup: ok
get-config running: ok
get: ok
get-config startup: ok
edit-config running: ok
get-config running: ok
get: ok
copy-config startup: ok
get-config startup: ok
unlock startup: ok
unlock running: ok
```

Para repetir pelo formulário, selecione s2 e anote o hostname. Escolha a operação de hostname, informe `ML-S2-NOC`, gere a prévia e confirme. Reaplique o mesmo valor e confira delta vazio e ausência de `edit-config`. Restaure o hostname anotado pela mesma operação, confira startup e selecione s1 para reler o equipamento vizinho. Os identificadores ML-LNX são identidades virtuais do laboratório.
