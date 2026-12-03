# Ensaio histórico de backup e comparação por NETCONF

O [portal Cisco atual](CAMPUS.md) usa SSH/Netmiko em 5192. Este relatório pertence à extensão NETCONF. Para repetir o ensaio, inicie-a pelo [guia histórico](PAINEL-NETCONF.md) em outra porta livre.

No ensaio de 3 de dezembro de 2026, o Chrome do Windows operou ML-S1 pelo portal Flask. Dois processos independentes verificaram o resultado no WSL: um conferiu o arquivo do S1 por hash e permissões; o outro usou o cliente de teste Flask com transporte NETCONF/SSH real em ML-S2 e no PTX. As cópias ficaram no filesystem Linux do operador.

## Do botão ao arquivo

| Equipamento e fonte | Coleta confirmada | SHA-256 dos bytes no disco |
|---|---|---|
| ML-S1 · Linux · running | Botão **Criar backup** no Chrome, HTTP 201, 927 bytes | `8c2df99b6f759d4462f4e6000f639a1e8cd6c68366776046dc4a8e65dbadbfbb` |
| ML-S2 · Linux · running e startup | Duas capturas, HTTP 201, 927 bytes cada. Os dois datastores coincidiram neste ensaio. | `917edc4d92f486be91ecd4da804d2688d4dfb4f90b1a3863d476399cfb572e57` |
| ML-JUNOS-PROVA · cJunosEvolved 25.2R1.8-EVO · running | HTTP 201, 1.822 bytes. O hello não anunciou `:startup` e a solicitação dessa fonte recebeu HTTP 409. | `50f4a31a7f6e18cca22a358bc6250945aca0f1c627cf5d7730888e1a6f7766b9` |

Para reproduzir, abra o [portal no Windows](http://127.0.0.1:5293/), escolha ML-S1 no inventário, abra **Backups**, selecione `running` e clique em **Criar backup**. A confirmação inclui a fonte, o horário e o hash. Confira no Bash do WSL a cópia recém-criada. O comando abaixo localiza o ID exibido no painel e calcula o hash sem imprimir a configuração.

```bash
read -r -p 'ID do backup mostrado na tela: ' copia
if [[ $copia =~ ^[a-f0-9]{32}$ ]]; then
  find "${NOC_STATE_DIR:-$HOME/.local/state/ml-netconf}/backups" \
    -mindepth 2 -maxdepth 2 -type d -name "$copia" \
    -exec stat -c 'diretório %a' {} \; \
    -exec sh -c 'stat -c "arquivo %a · %s bytes · %n" "$1"/*.xml; sha256sum -- "$1"/*.xml' sh {} \;
fi
```

O XML e o metadado do S1 tinham modo 0600 e os diretórios, 0700. O horário do S1 registrado pelo servidor foi `2026-12-03T14:09:21.492625Z`. Uma nova coleta tem outro horário e ID. O hash pode coincidir quando o NOS devolve os mesmos bytes.

![Metadados do backup de ML-S1, fonte running e horário UTC](portal-backup.png)

## Diferença real, alteração explícita e retorno à conformidade

1. Em ML-S1, abra **Validação**, escolha **Backup privado** e selecione a cópia de `running` criada antes da mudança. O ensaio começou com 15 itens conformes.
2. No switch Linux de teste, em **Configuração**, prepare a alteração do **nome** da VLAN 20 de `VLAN_VOZ` para `VLAN_VOZ_REVISAO`. Confira o delta e confirme a aplicação. Essa mudança preserva o ID e o modo das portas.
3. Volte a **Validação**, selecione a mesma cópia e clique em **Comparar sem aplicar**. A linha `/vlans/20/name` identifica o item divergente. A tela exibiu 14 itens conformes e 1 divergente.
4. Em **Configuração**, prepare e confirme a volta para `VLAN_VOZ`. A releitura de `running` e `startup` confirmou a restauração. A comparação com o mesmo backup voltou a 15 conformes.

![Comparação com o backup do S1 durante o desvio controlado da VLAN 20](portal-comparacao.png)

Uma segunda consulta pelo formulário usou uma proposta para a VLAN 49 com o nome `VLAN_AUSENTE`. A leitura identificou **Faltando** para `/vlans/49/name`. A comparação terminou sem criar a VLAN.

## Prova das operações de leitura

Em S2 e no PTX, um observador antes do envio pelo transporte do ncclient restringiu as operações da sessão a abertura, consulta e fechamento. No Linux, as consultas foram `get` para a identidade e `get-config` para o datastore solicitado. No Junos, as consultas de identidade foram `get-software-information` e `get-chassis-inventory`, seguidas por `get-config running`.

Cada alvo teve três leituras integrais independentes do datastore, realizadas antes da cópia, depois da cópia e depois da comparação. Os três hashes coincidiram em S2 e os três coincidiram no PTX. Os hashes dessas leituras usam a serialização do observador. A tabela acima usa os bytes do arquivo XML gravado, que incluem a declaração XML. O pedido para comparar um backup de S2 no PTX retornou HTTP 409.

O perfil do desafio encontrou no S2 as três VLANs com a grafia esperada, o hostname divergente e três extras informativos. No PTX, as três VLANs apareceram fora da cobertura L2 do perfil. Na referência histórica, o S2 apresentou 15 itens conformes; o PTX, 2 itens observáveis conformes e 2 categorias fora de cobertura. [Cobertura, reprodução e recuperação](PAINEL-NETCONF.md) · [Item correspondente do desafio Cisco](MATRIZ-ACEITE.md).
