# Bancada do site Linux

O Atlas Campus usa duas bridges Linux no GNS3. **S1** e **S2** têm agentes do laboratório que atendem o subsistema NETCONF sobre SSH. A identidade observada vem do agente e da chave de host matriculada no console. O nome físico de um equipamento Cisco e o aceite no IOS exigem outra execução.

O [caderno de execução](ENSAIO-GALPAO.md) identifica as sessões NETCONF, os comandos de conferência, os nomes relidos e os dois backups privados.

## Entrada da banca no Windows

Abra **Abrir Atlas Banca** na conta em que o laboratório foi preparado. O atalho abre o navegador e autentica uma sessão de até oito horas. Na bancada, confirme **Ambiente local**, **Galpão de laboratório** e a caixa **S1**. Um navegador novo ou uma sessão expirada pode entrar pelo mesmo atalho. A senha pessoal da aplicação, quando o operador a configurar, também serve para entrar pela página de login. A chave dos equipamentos fica com o backend.

1. Selecione S1 e clique em **Ler equipamento**. Anote a série virtual, o hostname observado, as portas e a hora UTC. Em **Configuração**, adicione as linhas da proposta. **Gerar prévia** compara o rascunho com uma leitura fresca.
2. Confira os IDs e os nomes na prévia. Ao clicar em **Aplicar prévia**, o backend abre a sessão NETCONF, confere a identidade e a revisão, envia apenas o delta e relê a configuração e o estado operacional. Marque **Salvar após verificar a aplicação** para copiar running para startup. Repita a prévia para verificar o delta vazio.
3. Para testar uma divergência sem alterar a caixa, modifique o nome desejado de uma VLAN no formulário e use **Somente validar**. Compare a coluna observada com o console. Restaure o campo no rascunho.
4. Em **Backups**, escolha running ou startup e clique em **Criar backup**. Ao lado do recibo, clique em **Baixar backup** para salvar o arquivo completo pelo navegador. Para obter uma execução anterior, use **Baixar backup** na linha correspondente do histórico. Confira o hostname observado, a data UTC, a fonte, o tamanho e o SHA-256 do recibo. O Atlas armazena e relê o XML e os metadados no diretório privado do backend. Abra o histórico depois de reiniciar o portal com o mesmo estado. A comparação usa os campos modelados da mesma caixa. A impressão digital e a série vinculam o arquivo ao alvo.
5. Abra o [console serial do S1](CONSOLES-GALPAO.md) e confira o hostname, as interfaces e as VLANs. O mapa do projeto identifica qual bridge carrega a VLAN 20. O agente mantém o catálogo das VLANs no kernel e a associação às portas em tabelas distintas. Uma VLAN recém-criada pode constar no catálogo antes de integrar o trunk.

O seletor **Site** guarda a escolha no navegador. Equipamentos de consulta só aparecem na localidade correspondente. Os itens de exemplo da versão sintética ficam fora da demonstração operacional. [Cadastro e localidades](CATALOGO.md)

## Montagem em outro computador

Para preparar o site Linux e as duas matrículas NETCONF, siga [a montagem do projeto da banca](GALPAO-GNS3.md) e [os campos do manifesto](GALPAO-NETCONF.md). Para instalar o atalho local, siga [a entrada do navegador](SESSAO-BANCA.md).

A mídia Linux e a topologia GNS3 têm uma [receita de construção](../lab/gns3/linux/IMAGEM.md) e [uma tabela de cabos e endereços](GNS3-LINUX.md). O preparo do site Linux precisa de um manifesto privado com um endereço e porta, chave pública de host conferida pelo console, chave cliente e série por alvo. Use os dados do próprio projeto. Os discos dos convidados e o estado da aplicação ficam na máquina da banca.

## Diagnóstico durante a apresentação

| O que apareceu | Primeira verificação |
|---|---|
| CORE-01 aparece no inventário | A seleção está no **Site Demo Cisco**. Para trabalhar nos alvos Linux já matriculados, troque **Site** para **Galpão de laboratório** e selecione S1 ou S2. |
| A página pede código de operador ou aprovação via Python | Confira a URL e abra **Abrir Atlas Banca** da conta que preparou a entrada. O perfil atual usa uma sessão do Atlas. |
| Página **Entrar na bancada** ou sessão expirada | Abra novamente o atalho no mesmo Windows. O servidor exige o seu socket de loopback e confere Host, origem e CSRF. |
| Falha de conexão SSH | Confira no GNS3 se o nó está ligado. No console, confira a série e o pin matriculado. Verifique se o encaminhamento de gerência local chega ao subsistema NETCONF desse nó. |
| Prévia desatualizada ou erro do agente | Leia a caixa, confronte os valores e gere outra prévia. Os recibos distinguem alteração da configuração e cópia para startup. |
| Backup não encontrado após reiniciar | Confira a conta do servidor, o diretório privado, a mesma caixa e sua matrícula. Os arquivos têm modo 0600 e os diretórios, 0700. |

O frontend clássico da Parte 1 continua em `app.py` e tem seu [próprio roteiro Cisco SSH/Netmiko](GNS3-DESAFIO.md). O [teste anterior de tráfego no GNS3](ACEITE-GNS3.md) usou outro painel Flask. Consulte a [matriz](CHECKLIST-PDF.md) para o estado dos requisitos do PDF.

## Prova no Chrome do Windows em 3 de dezembro de 2026

Às 22:46 UTC, o S1 Linux respondeu pela sessão NETCONF de coleta. O Atlas abriu outra sessão para criar o backup de running. No Chrome, o botão junto ao recibo baixou o XML novo e o botão da linha anterior baixou outro arquivo com o horário daquela captura. Cada download tinha 859 bytes. A leitura dos arquivos privados confirmou ambos os hashes e os nomes com o hostname observado e o instante UTC. As cópias continham a mesma configuração do S1.

Às 22:49 UTC, o atalho iniciou a porta 5241 após a parada da unidade. Um perfil novo do Chrome gráfico chegou à bancada autenticada em 2,9 segundos. A nova sessão releu os mesmos dois IDs, tamanhos e hashes no histórico do equipamento. A visita direta à URL abriu as instruções para **Abrir Atlas Banca**. O histórico recusou a consulta sem sessão com HTTP 403. Acesso com origem divergente e POST sem o valor CSRF correto também receberam 403.

No **Site Demo Cisco**, os quatro IDs constam como **Não provisionado**. A CLI de ACCESS-01 indicou **Imagem não verificada** e manteve desabilitada a execução de consultas. Para obter o aceite em IOS, siga o procedimento de boot e de identidade por dispositivo. [Aceite do Site Demo](ACEITE-SITE-CISCO.md)
