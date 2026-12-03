# Ensaio do campus no Chrome do Windows

Em 3 de dezembro de 2026, o Chrome abriu o Atlas servido pelo WSL. A página operacional mostrou quatro equipamentos previstos, três enlaces declarados e zero leituras Cisco. A seleção de R1 sincronizou a ficha, a busca e o mapa. O navegador confirmou zoom e reset, filtro por IP/função, paginação, fallback 2D e largura móvel de 390 px. A [topologia declarada](campus-mapa.png) identifica a fonte de cada enlace. A [versão anterior](portal-inventario.png) mostra o ponto de partida do redesenho.

## Alteração pelo formulário

O ensaio de escrita usou o processo de **CLI sintética** em `127.0.0.1:5195`. O navegador, o servidor Flask e o armazenamento privado rodaram no computador de teste.

| Passo em ACCESS-01 | Observação |
|---|---|
| Ler e gerar prévia | O hostname e a VLAN 10 já coincidiam. A 20 tinha o nome `VOZ_ANTIGA`. A 50 estava ausente. VLANs externas ao pedido permaneceram como extras. |
| Revisar a proposta | O patch continha apenas a troca de nome da 20 e a criação da 50. A abertura e a limpeza da running integral exigiram ação explícita do operador. |
| Salvar uma cópia da running, aplicar e solicitar save | O portal releu o hostname e os três nomes. A fixture devolveu a grafia literal `VLAN_SEGURANÇA` e confirmou o conteúdo da startup sintética. |
| Repetir o desejado | Quatro itens existentes e patch vazio. |
| Comparar com o backup anterior | 18 campos conformes, dois divergentes e dois extras. Os caminhos distinguem os blocos da configuração e os registros da tabela de VLANs ativas. |

![Prévia sintética com valores esperados, observados e comandos calculados](campus-previa-fixture.png)

## Reabrir os backups após reiniciar o servidor

O Chrome solicitou as cópias abaixo em momentos distintos. Um processo independente calculou o SHA-256 dos arquivos no WSL, verificou modo 0600 e diretórios 0700. Após encerrar e iniciar outro processo do portal com o mesmo diretório privado, o Chrome recuperou os mesmos dois IDs e hashes. A comparação da startup com a segunda cópia retornou 22 campos conformes e texto integral idêntico.

| Fonte e hora UTC | Bytes | ID | SHA-256 |
|---|---:|---|---|
| Running antes da aplicação · 15:15:31 | 601 | `139c8345f1fd172bf271731be520176b` | `7bc8d326893794d321f24b8ad98284a3c4758f2e59ebe25963a6ac3f0c30c99d` |
| Startup após o save · 15:16:12 | 631 | `ed7c34ec86c37fa6ef4a886edbc8f848` | `f451e079b2bcf33f2cc15aeb651325b49eb421d1589ebdb987f1520f0c9c6617` |

O [teste de reinício entre dois processos](../campus/test_archive.py) também alterou apenas o hostname da running. Encontrou uma divergência na running, nenhuma na startup e nenhuma após restaurar o nome. O catálogo recusou o ID de ACCESS-01 quando solicitado em ACCESS-02 (HTTP 404). A comparação e a listagem usaram somente comandos `show` da CLI de teste.

A banca pode repetir a operação pela [instrução do portal](CAMPUS.md). Os quatro consoles IOS, o ping com origem nas SVIs e a persistência do banco VLAN após boot continuam aguardando as [imagens autorizadas](../lab/campus/INVENTARIO.md). A [conferência do PDF](CHECKLIST-PDF.md) identifica cada condição aberta.
