# Inventário do campus Cisco

Em 3 de dezembro de 2026 o PowerShell e as próprias distribuições WSL do computador Windows conectado forneceram os dados abaixo. As consultas em JuniperLab e Ubuntu ocorreram entre 14:57:12Z e 14:57:17Z.

| Item | Observação medida |
|---|---|
| Distribuições | Ubuntu e JuniperLab estavam em execução em WSL 2. Docker Desktop aparecia parado. |
| JuniperLab | Ubuntu 24.04.4 LTS, kernel 6.18.33.2-microsoft-standard-WSL2, dispositivo de caractere `/dev/kvm` presente. Docker Engine local 29.8.0, imagem do executor `ghcr.io/srl-labs/clab:0.79.0`. A lista de imagens continha Alpine, Python, cJunosEvolved, hosts Juniper e os dois endpoints Linux do ensaio IPsec. Nenhuma imagem Cisco nessa lista. |
| Ubuntu | Ubuntu 26.04 LTS com o mesmo kernel e `/dev/kvm` presente. O cliente visível pela integração Docker Desktop não alcançou um engine nessa distribuição. |
| Mídia local | Procura por nomes IOL/IOL-L2, IOSvL2, refplat e binários de referência até profundidade cinco em /opt, /home, /root, /srv, /var/lib/libvirt/images e /var/tmp nas duas distribuições. No Windows, procura até profundidade quatro em Downloads, Documents e Desktop. Nenhum nome candidato retornado nessas consultas. O escopo da busca não cobre outras mídias ou um cofre de licenças. |
| Endereços | As consultas às rotas do Windows/WSL e aos pools Docker não detectaram sobreposição de `172.31.247.0/28`, `fd42:6d6c:247::/64`, `10.247.1.0/29` ou `10.247.255.1/32`. A bridge do lab Juniper é outra, em 172.31.250.0/24. O painel NETCONF anterior usa 198.18.68.0/29. |
| Direito de uso | Não foi identificada autorização de uma mídia Cisco para o campus. Uma licença de CML por si só restringe o uso das imagens de referência ao CML. A banca ou o operador deve ter direito para o runtime escolhido. [Política oficial Cisco](https://developer.cisco.com/docs/modeling-labs/vm-images-for-cml-labs/). |

## Recibo de pré-validação

Execução iniciada às **15:07:59 UTC** no Bash de JuniperLab e repetida na mesma distribuição após o ajuste da entrada padrão do preflight. O comando `show` foi lido pelo PyYAML local. O resultado abaixo é um resumo sanitizado do terminal.

```text
check           0   quatro nós, três enlaces, seis pontas únicas
show + PyYAML   0   ml-campus · core-01, access-01, access-02, r1
status          0   cabeçalho NAMES STATE IMAGE, zero nós
executor            ghcr.io/srl-labs/clab:0.79.0, ID abreviado sha256:4b836d22c04f
preflight       1   ausente switch=vrnetlab/cisco_iol:L2-17.12.01
                    ausente router=vrnetlab/cisco_iol:17.12.01
```

A renderização de cada switch produziu apenas a declaração de VLAN 901 e sua rota para 10.247.255.1/32. A de R1 produziu a interface Loopback0. O comando `show` usa marcador de senha e não abre SSH. A suíte offline `python3 -B -m unittest -v lab.campus.test_campus` passou em 4/4 casos no WSL. Ela verificou estrutura e tipos da topologia, seis pontas únicas, configuração por papel, rotas, proteção de E0/0 e duas inscrições com RSA produzido exclusivamente para o teste. Em estado privado temporário, as quatro senhas geradas diferiram e o cadastro recusou uma chave substituta mantendo o manifesto original. Não houve deploy Cisco, boot de NOS, execução em GNS3, configuração de VLAN em Cisco nem recuperação de NVRAM. A versão 17.12.01 nas tags é exemplo de mídia requerida pelo preflight. [Comandos de reprodução](README.md).
