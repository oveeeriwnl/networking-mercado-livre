# Ensaio do formulário clássico no Cisco CML

O ensaio de 4 de dezembro de 2026 usou um Cisco IOS XE Linux L2 17.15.1 RELEASE fc4 em CML 2.7.2. O navegador Firefox e o Flask/Netmiko rodaram no Desktop Alpine da mesma topologia isolada. A console nativa confirmou a imagem. A estação APP recebeu duas respostas de ping e abriu a sessão SSH após conferir a chave de host pelo console com a console. A CLI mostrou privilégio 15 e ausência das VLANs 10, 20 e 50 antes da operação.

| Passo | Evidência observada |
| --- | --- |
| Aplicação clássica | A primeira aplicação mudou o hostname de SW-BOOT para SWITCH-AUTOMATIZADO. A releitura pelo portal confirmou 10 VLAN_DADOS e 20 VLAN_VOZ. |
| Alerta | Com VLAN_SEGURANÇA no formulário, a leitura da VLAN 50 divergiu. Com esse resultado, o portal bloqueou o salvamento. |
| Segunda operação | O operador escolheu explicitamente VLAN_SEGURANCA no formulário. A releitura coincidiu, o delta de configuração foi vazio e o portal registrou confirmação de write memory, hostname e três nomes na startup. |
| Arquivo | O formulário informou que verificou a cópia privada nomeada com hostname e hora. O CLI do switch registrou as sessões SSH. |
 
Os originais de tela e console ficam no caderno privado da execução. Esta página preserva o relato sanitizado. O arquivo completo de running e os dados de acesso ficam na APP. O formulário clássico registra a cópia local; o download nativo do navegador pertence à extensão Atlas Campus.

Para fechar o aceite restante, use o roteiro clássico no GNS3 ou Packet Tracer quando houver uma imagem Cisco autorizada para o ambiente escolhido. Na mesma caixa do ensaio, capture hostname e nomes completos pela CLI, incluindo `show vlan id 50`, execute o teste deliberado de divergência da VLAN 20 em Somente validar, confira a cópia privada de modo independente e repita a leitura após Stop/Start controlado. A execução no CML comprova integração com IOS. A exigência de ambiente da p. 6 continua com prova própria. A montagem de quatro Cisco e o ensaio do Atlas completo também exigem suas próprias leituras.

[Checklist do PDF](CHECKLIST-PDF.md) · [Roteiro clássico no GNS3](GNS3-DESAFIO.md)
