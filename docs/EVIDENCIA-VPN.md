# Ensaio IPsec do laboratório

## Escopo e percurso

O plano de aceite do desafio está em [PLANO_VPN_IPSEC.md](PLANO_VPN_IPSEC.md). Este ensaio reproduz o endereçamento, o IKEv2 com PSK, a proposta AES-256-CBC/SHA-256, o grupo DH 20, os seletores IPv4 e o roteamento do plano em duas implementações livres. A execução de FortiOS 7.6.5 com PAN-OS 11.2 permanece pendente de imagens licenciadas ou acesso dedicado aos appliances. As APIs, as zonas e o commit administrativo dos fabricantes precisam ser validados nesses equipamentos.

```text
Host A          LAN A       strongSwan A       WAN privada       Libreswan B      LAN B          Host B
10.10.10.10/24 ────────── 10.10.10.1      192.0.2.1/30 ─ 192.0.2.2/30      10.20.20.1 ───────── 10.20.20.10/24
                            mltun 169.255.1.1/30 ── IPsec ── 169.255.1.2/30 mltun
```

Cada host encaminha a LAN remota para seu gateway. A rota nos gateways aponta para `mltun`, uma VTI em cada namespace com marca 42. As políticas XFRM usam o par 10.10.10.0/24 ↔ 10.20.20.0/24 e o kernel aplica ESP. A faixa 169.255.1.0/30 pertence ao enlace lógico apenas e fica fora dos seletores. O ping de aceite parte dos hosts. Os identificadores e os endpoints de IKE são os endereços WAN. Os gateways só possuem redes conectadas e a rota para a LAN remota, sem rota default. Os três cabos virtuais são pares veth diretos, sem bridge externa e sem publicação de portas.

## Inventário e isolamento

No WSL2 `JuniperLab`, o inventário registrou Ubuntu 24.04.4 LTS e kernel `6.18.33.2-microsoft-standard-WSL2`. A lista local de imagens Docker, o diretório de imagens do laboratório e os nomes de downloads de appliances examinados não identificaram imagens FortiGate ou Palo Alto para esta atividade. A base Alpine 3.22.1 já estava presente. O Dockerfile fixa seu manifesto por digest e instala separadamente os pacotes `strongswan` e `libreswan` dos repositórios assinados da série 3.22. No kernel inspecionado, VTI e ESP IPv4 estão disponíveis como módulos. A opção `CONFIG_XFRM_INTERFACE` está desabilitada. VTI vincula o roteamento de `mltun` às políticas com a marca configurada nos dois peers. [VTI no strongSwan 5.9](https://docs.strongswan.org/docs/5.9/features/routeBasedVpn.html#_vti_devices_on_linux) · [Marcas de IPsec no Libreswan](https://libreswan.org/man/ipsec.conf.5.html)

O executor limita cada teste a quatro containers novos, com `--network none`, nomes aleatórios, IDs registrados para limpeza e conferência dos namespaces do daemon Docker local. `ip_forward` e os parâmetros de VTI são definidos dentro dos namespaces dos gateways. A PSK é sorteada em memória por execução e transmitida por stdin aos arquivos de modo 0600 em `/run` (tmpfs). Os scripts usam `ip xfrm state list nokeys` para ler somente os contadores necessários, e capturas textuais curtas com filtros para links privados. Nenhum pcap ou diagnóstico bruto precisa ser conservado.

## Repetição

No PowerShell do Windows:

```powershell
wsl.exe -d JuniperLab -u root --cd "$($PWD.Path)"
```

No Bash do WSL, a partir da raiz de um clone local:

```bash
docker build --build-arg IKE_PACKAGE=strongswan -t ml-ike-lab:strongswan lab/vpn
docker build --build-arg IKE_PACKAGE=libreswan -t ml-ike-lab:libreswan lab/vpn
python3 lab/vpn/ensaio.py
```

A compilação precisa de acesso ao registro/base e aos repositórios Alpine. O teste propriamente dito exige Docker local, root no Linux, iproute2, util-linux (`nsenter`), Python 3 e suporte do kernel a VTI/ESP. O executor cria os nós, conecta os veths, negocia IKEv2 e verifica o percurso. Com todos os testes aprovados, a última linha anuncia a desmontagem. O teste interrompido com Ctrl+C também desmonta seus quatro nós. Se o próprio WSL for encerrado durante a execução, confira somente o identificador aleatório mostrado na primeira linha com `docker ps -a --filter label=ml.ike.run=IDENTIFICADOR` antes de remover manualmente containers residuais.

## Interpretação do teste

| Verificação | Evidência lida na execução | Primeiro diagnóstico |
| --- | --- | --- |
| Enlace de transporte | Ping de 192.0.2.1 para 192.0.2.2 antes de abrir IKE | Se falhar, confira os endereços, prefixos, vizinhança e os veths da WAN. |
| Plano de controle | `swanctl --list-sas` em A e `ipsec trafficstatus` em B, com a conexão estabelecida, Child SA e seletores | Com IKE ativo e sem Child SA, compare os prefixos local e remoto, a proposta ESP e os logs de negociação dos peers. |
| Plano de dados | Três pings iniciados em cada host, duas janelas separadas. A captura de WAN conta ESP nos dois sentidos. Os quatro contadores ESP são lidos antes e depois de cada lote | Compare encapsulamento no emissor e desencapsulamento no receptor em cada sentido. Na WAN, confira se os endereços externos pertencem aos dois gateways. |
| Falta de retorno | A remoção temporária da rota de B para a LAN A conserva as SAs. O executor procura as solicitações e as respostas na LAN B e verifica se o contador ESP de retorno ficou parado | Requisição e resposta observadas junto a B com `ip route get 10.10.10.10` inalcançável em seu gateway localizam a falha na FIB de retorno. |
| Recuperação | O executor restaura a rota em B para `10.10.10.0/24 dev mltun` e repete o ping e a leitura dos quatro contadores | Se o retorno não recuperar, compare os contadores de B e A, o seletor local de B e a FIB após a restauração. |
| Renovação | `swanctl --rekey --child lans`, releitura de uma nova Child SA e um ping entre os hosts | Compare o ID da SA e o grupo DH negociado no CREATE_CHILD_SA. |

## Resultado medido

Em 3 de dezembro de 2026 às 12:17:33 UTC, o ensaio `23783f5d` terminou com código 0 no WSL identificado acima. As versões observadas foram strongSwan 5.9.14 e Libreswan 5.2. A WAN respondeu a 2/2 sondas antes da negociação. O strongSwan informou IKEv2 estabelecido e Child SA instalada em modo túnel com os dois seletores previstos. O Libreswan confirmou a Child SA ESP. A captura na WAN registrou seis ESP em cada direção e zero pacotes ICMP internos nessa amostra. [Trechos sanitizados da execução](../lab/vpn/evidencia.txt)

| Janela | ICMP no host de origem | Δ A encapsula | Δ B desencapsula | Δ B encapsula | Δ A desencapsula |
| --- | ---: | ---: | ---: | ---: | ---: |
| Iniciada em A | 3/3 | +3 | +3 | +3 | +3 |
| Iniciada em B | 3/3 | +3 | +3 | +3 | +3 |
| Iniciada em A, sem rota de volta em B | 0/2 | +2 | +2 | 0 | 0 |
| Iniciada em A, após restaurar a rota | 2/2 | +2 | +2 | +2 | +2 |

Durante a falha, o host B recebeu duas solicitações ICMP e emitiu duas respostas. No gateway B, a consulta à FIB para 10.10.10.10 retornou `Network is unreachable`. A ausência de ESP B→A na janela localizou a perda depois da resposta do host, antes do encapsulamento no gateway. A restauração da única rota removida recuperou os quatro contadores e a entrega ao host A. Em seguida, a renovação da Child SA passou de #1 a #2 com AES-CBC-256, HMAC-SHA-256-128 e PFS ECP-384. O ping após o rekey voltou 1/1. Os quatro containers temporários foram removidos.
