# Aceite no GNS3

O teste integrou cinco convidados Alpine Linux, o painel Flask e dois agentes NETCONF reais de laboratório. Dados da VLAN 20 atravessaram o tronco marcado entre os dois switches Linux. O aceite do desafio em Cisco IOS por SSH/Netmiko ainda depende de imagens autorizadas para o GNS3.

## O que abriu no controlador

O preflight no Windows verificou os executáveis, as pastas usuais de instalação do GNS3, a pasta padrão de imagens do usuário e a árvore deste laboratório. No Ubuntu separado, os comandos GNS3 Server, QEMU, uBridge e VPCS estavam ausentes do PATH. As pastas pesquisadas não continham imagens Cisco. A banca deve confirmar origem, licença e suporte a cada runtime antes de iniciar o IOS.

O compute do ensaio rodou em Ubuntu 26.04. GNS3 Server 2.2.61 usou CPython 3.12.16 em um venv dedicado. QEMU 10.2.1 em TCG e Dynamips 0.2.14 vieram de pacotes Ubuntu extraídos em diretório privado, com SHA-256 conferido contra o índice APT. uBridge 0.9.19 foi compilado da tag oficial. O controlador e o compute usaram loopback dentro de um namespace de rede isolado, sem rota para fora dele. O switch interno de gerência usou Dynamips. [Fonte do uBridge](https://github.com/GNS3/ubridge/tree/v0.9.19)

| Entrada no GNS3 Server | Resultado |
| --- | --- |
| Cópia do [arquivo nativo](../lab/gns3/linux/Atlas-Linux.gns3), validada com `python -m gns3server.schemas.topology Atlas-Linux.gns3` | Esquema aprovado. `POST /v2/projects/load` com o caminho da cópia devolveu HTTP 201, projeto aberto. GET de nós e enlaces retornou 200, seis registros em cada lista. Fechamento com HTTP 204. |
| `Atlas-Linux.gns3project`, ZIP contendo somente esse JSON com o nome interno `project.gns3` | `POST /v2/projects/{novo_uuid}/import` do binário devolveu 201, projeto fechado. `POST /v2/projects/{novo_uuid}/open` devolveu 201. O controlador regenerou os identificadores da cópia. O [verificador](../lab/gns3/verificar_projeto.py) reconstruiu os seis cabos pelas duas pontas. |
| Tipo e versões disponíveis no compute | GET de `/v2/version`, `/v2/computes`, `/v2/computes/local/qemu/binaries` e `/v2/computes/local/qemu/images` retornou 200. A última rota listou `atlas-vmlinuz`, `atlas-initrd.gz` e `atlas-state.qcow2`. |
| Cinco nós QEMU e um switch interno MGMT | Para APP, S1, S2, A e B, `POST /v2/projects/{uuid}/nodes/{node_id}/start` devolveu 200. Em seguida, `uname -r` e `cat /etc/alpine-release` nos cinco consoles confirmaram `6.12.120-0-virt` e `3.22.8`. Cada convidado tinha o disco de estado montado. |

O JSON nativo tem SHA-256 `5bcca92450cef62a19ad1aa115bcfe544e3b2d6d5b085dd36ac1b4ae29904816`. O pacote portável usado no ensaio tem SHA-256 `273b4b2e159c29ac4a8d4d835bf6584e1851956f927ed394aa2e6c4ebdde4715`. Seu único membro foi comparado byte a byte com o JSON original. O ensaio precisou dar nomes distintos às cópias no controlador. [API de importação do GNS3](https://api.gns3.net/en/stable/api/v2/controller/project/projectsprojectidimport.html)

**Correção confirmada por boot.** A e B inicialmente chegavam ao console com 256 MiB, mas sem endereço IPv4 e com Python incompleto. Em ambos, `dmesg` registrou `Initramfs unpacking failed: write error`. Com 384 MiB por convidado, uma nova carga, importação e leitura dos consoles confirmou os endereços abaixo e a presença da biblioteca Python. Esta é a revisão testada.

## Caminho da gerência e validação do painel

| Console | Consulta | Observado |
| --- | --- | --- |
| APP | `ip -o -4 addr show dev eth0` | `198.18.68.1/29` |
| S1 e S2 | `ip -n mlnc-s1 -o -4 addr show dev mgmt0` e comando correspondente em `mlnc-s2` | S1 em `198.18.68.2/29`, S2 em `198.18.68.3/29`. Cada agente escutou TCP/830 no seu endereço. |
| A e B | `ip -o -4 addr show dev eth0` | A em `198.18.69.1/30` e B em `198.18.69.2/30`. |

A matrícula usou as chaves públicas obtidas pelos consoles da APP e dos switches. Os pins de host de S1 e S2 eram distintos. No console da APP, o teste usou o painel local em `127.0.0.1:5000`. O primeiro acesso logo após a partida em TCG encontrou o serviço ainda inicializando. Antes de enviar a proposta, confira o HTTP da APP e os dois listeners de gerência.

```bash
# Console da APP dentro do projeto GNS3, após a matrícula.
cd /opt/atlas
python3 lab/gns3/linux/aceitar.py
python3 lab/gns3/linux/aceitar.py --aplicar
```

O primeiro comando informou `get` e `get-config running` positivos nos dois alvos com identidade conferida; a VLAN 20 ainda não estava pronta. No ensaio de aplicação, os registros HTTP da APP mostram **6 prévias, 6 aplicações, 2 backups e 2 comparações por switch**. Os backups responderam 201 e as demais operações, 200. Cada switch terminou com VLANs 10, 20 e 50, porta `swp1` de acesso na 20 e `swp2` em trunk com 1, 10, 20 e 50.

A sessão do coletor foi interrompida antes de gravar no host o marcador final do primeiro `--aplicar`. A conferência independente releu os dois alvos, as associações de VLAN no kernel e os quatro backups. Repetir a proposta de acesso em cada switch produziu **delta zero**, com releitura de running, startup e telemetria e sem RPC `edit-config` ou `copy-config`. As contagens HTTP da primeira execução não são contagens de RPCs individuais.

| Backup por switch | Resultado da comparação sem escrita em cada switch |
| --- | --- |
| Running anterior, 661 bytes | 10 campos conformes, 2 divergentes e 3 extras, correspondentes às diferenças após configurar a bancada. |
| Startup final, 959 bytes | 15 campos conformes, zero faltantes, divergentes ou extras. O painel conferiu a integridade SHA-256 ao listar as cópias. |

## VLAN 20 no caminho A–S1–S2–B

O teste enviou dois pings em cada sentido entre A e B. Os dois chegaram na ida e na volta. Na captura da porta de acesso de B, os quadros ICMP tinham saída sem tag. No tronco S1–S2, os 32 quadros capturados carregaram VID 20; entre eles havia Echo Request e Echo Reply nos dois sentidos.

Para o controle negativo, um par de endereços de teste na rede `198.18.70.0/30` confirmou 2/2 respostas no caminho nativo. B enviou o mesmo teste com VID 4093 e obteve 0/2. A captura do lado de B registrou duas consultas ARP com VID 4093; nenhuma apareceu no tronco. Após retirar a subinterface e os endereços temporários, o teste voltou a 2/2 nas duas direções. Somente contagens de quadros entram no recibo distribuível.

## Persistência após desligar e ligar

Após o retorno do controle negativo ao estado inicial, a API parou e iniciou novamente APP, S1 e S2, com HTTP 200 em cada operação. Os três identificadores de boot mudaram e os volumes privados de estado voltaram a montar. Os serviços Flask/NETCONF foram iniciados dentro dos convidados usando as matrículas persistidas. A APP leu os dois switches com a VLAN 20 configurada, comparou a startup com os backups e obteve 15 campos conformes por switch. Os quatro hashes dos backups corresponderam byte a byte aos registrados antes do desligamento. O ping após o boot chegou em 2/2 tentativas de A para B e 2/2 de B para A.

Ao fim, o projeto foi fechado com HTTP 204. O controlador de teste foi encerrado e seu namespace ficou sem processos. A porta 3080 foi usada somente dentro desse namespace durante o ensaio.

## Como a banca repete

1. Extraia o ZIP, clone o bundle com as instruções do README e confira a revisão em `REVISAO.txt`. O ZIP inclui o projeto importável e o recibo sanitizado, com os hashes dos quatro backups e contagens das capturas. Os links deste relatório abrem dentro da pasta `docs/` do clone.
2. Em um Linux x86-64 de laboratório, construa os três arquivos de mídia Alpine e instale-os apenas no diretório QEMU escolhido para o ensaio. A topologia precisa de 384 MiB por VM e de cinco VMs em execução. [Construção e conferência da mídia](../lab/gns3/linux/IMAGEM.md)
3. No controlador GNS3 2.2, importe o pacote ou prepare a cópia para o compute da banca. Siga o mapa de portas, a matrícula e os comandos de coleta. [Montagem do projeto Linux](GNS3-LINUX.md)
4. Para acesso gráfico, prepare a variante de loopback. Em uma APP QEMU isolada, o cliente HTTP obteve 200 para HTML, JavaScript, CSS e inventário. O host inválido recebeu 400, e os POSTs sem token ou com origem cruzada receberam 403. O teste desta variante fez as requisições via HTTP. A execução gráfica no cliente e o GNS3 3.x ficam fora da cobertura desta rodada. [Acesso por navegador](GNS3-NAVEGADOR.md) · [Recibo HTTP](../lab/gns3/linux/prova-navegador.json)

A importação, o boot e os enlaces Linux foram executados no GNS3 Server 2.2.61 pela API. Para a Parte 1, o caminho mínimo usa um switch Cisco L2 e o formulário original Flask/Netmiko. O cenário ampliado acrescenta os demais equipamentos do campus. Os dois perfis de bootstrap passaram no preflight offline. A imagem com licença para o runtime GNS3 é o pré-requisito para observar a CLI, os nomes completos das VLANs, o save e o tráfego em IOS. [Um switch para o desafio](GNS3-DESAFIO.md) · [Campus Cisco de quatro nós](GNS3.md)
