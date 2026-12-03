# Abrir o portal Linux no navegador

A banca pode usar o navegador da estação para operar a APP da topologia Linux. Prepare uma cópia opcional do projeto com acesso pelo loopback do compute GNS3. Use as mesmas três mídias do [guia de construção](../lab/gns3/linux/IMAGEM.md) e siga a [matrícula de S1 e S2 no projeto](GNS3-LINUX.md). Sem a opção de navegador, o projeto mantém sua configuração habitual.

## Preparar a cópia

No **Bash do compute Linux** ou do cliente que prepara o projeto, a partir do clone, use o ID de compute retornado pelo seu controlador. No exemplo, o compute é `local`, o destino é uma pasta nova e a porta escolhida é `18573`. Confira no compute que `ss -Hltn 'sport = :18573'` retorna vazio antes de iniciar a cópia. Se estiver ocupada, escolha outra porta livre no comando.

```bash
python3 lab/gns3/linux/preparar_projeto.py "$HOME/Atlas-Banca/Atlas-Banca.gns3" \
  --compute local --qemu qemu-system-x86_64 --porta-navegador 18573
```

A opção acrescenta à APP uma NIC QEMU de uso exclusivo do navegador. A NIC de gestão do projeto continua ligada ao switch de gerência. A segunda NIC usa `10.0.2.15/24`, MAC `02:41:54:4c:57:01` e SLIRP restrito. O QEMU recebe somente as conexões TCP para `127.0.0.1:18573` do compute e as entrega à porta `5000` dessa NIC. Os outros nós e os cabos vêm do projeto base. [Encaminhamento de portas no QEMU](https://www.qemu.org/docs/master/system/invocation.html)

## Iniciar na APP

1. Importe a cópia em um compute de laboratório e inicie os nós. O arquivo gerado conserva o ID do projeto base. Use uma instância dedicada quando o mesmo projeto já estiver carregado no controlador. Confira `ATLAS_READY APP` no console serial da APP.
2. Faça a matrícula das chaves e inicie S1 e S2 como no guia do projeto. Na APP, use o lançador do navegador **no lugar do comando de start da APP**. O lançador precisa da porta `5000` livre dentro desse convidado.
3. No computador com o clone, abra o [lançador de console](../lab/gns3/linux/navegador.sh) ou execute `cat lab/gns3/linux/navegador.sh`. Cole o bloco inteiro, inclusive os parênteses das extremidades, no console da APP. Se o terminal deixar a última linha no prompt, pressione Enter. O bloco usa o código Flask já presente na mídia e imprime `ATLAS_WEB_READY`. O painel continua atendendo também ao cliente local em `127.0.0.1:5000` dentro da APP.
4. No navegador que compartilha o loopback do compute, abra **http://127.0.0.1:18573/**. Se o compute estiver em outro servidor, use seu acesso SSH autorizado para criar um túnel explícito no desktop: `ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18573:127.0.0.1:18573 usuario@servidor-do-compute`. Conserve o mesmo número nas duas pontas e digite no navegador `127.0.0.1`. Um compute em namespace privado requer executar o cliente HTTP dentro daquele namespace ou dispor de um caminho autorizado até ele.

A página traz o inventário e o formulário de cadastro. O endpoint de inventário retorna os dois IPs permitidos assim que a matrícula termina. Selecione S1 ou S2 no inventário para consultar interfaces e estado NETCONF. Os dois cadastros iniciais vêm do manifesto de chaves matriculadas. O token CSRF é gerenciado pelo navegador. A APP exige Host de loopback e utiliza o mesmo objeto Flask e as mesmas verificações de sessão para os dois sockets. O socket da NIC privativa fica preso à interface por `SO_BINDTODEVICE`. A configuração usa endereço estático sem rota padrão.

## Primeiro diagnóstico

| Sintoma | Onde verificar | Resultado esperado |
|---|---|---|
| Navegador recusa conexão | Compute: `ss -Hltn 'sport = :18573'` | Escuta somente em `127.0.0.1:18573`. Se o QEMU não iniciar, confira porta livre, suporte a `-netdev user` e a linha gerada para APP. |
| O QEMU escuta, porém o portal não responde | Console APP: `cat /proc/cmdline`, `ip -br address`, `ip route show default` | Papel APP com `atlas.webport=18573`, gerência em eth0, `10.0.2.15/24` em eth1, saída vazia para rota padrão. Confira `ATLAS_WEB_READY`. |
| HTTP 400 ao abrir | Barra de endereços do navegador | Use `http://127.0.0.1:18573/` com a porta preparada, sem nome externo ou cabeçalho Host reescrito. |
| HTTP 403 ao enviar formulário | Sessão do navegador | Recarregue o painel nessa mesma origem para obter o cookie e token atuais. |
| HTTP 200 no portal, mas falta o switch | Console APP e consoles S1/S2 | Confira a matrícula, os agentes em execução e os cabos de gerência. A chegada da página comprova somente o caminho até o Flask. |

## Teste de acesso da APP

A prova de acesso usa uma APP em QEMU/TCG dentro de um namespace de rede privado com loopback próprio. A NIC de gestão ficou em um hub isolado. Duas chaves públicas descartáveis no manifesto permitiram testar o inventário sem alcançar switches. O cliente de prova foi Python urllib no loopback do compute. A execução de JavaScript em navegador gráfico permanece sem medição nesta variante. O cliente HTTP abriu a porta encaminhada, leu o HTML, os assets e o inventário e registrou uma entrada na SQLite privada mediante cookie e token corretos. O Host externo recebeu 400. Os POSTs sem token ou com origem cruzada receberam 403. [Recibo HTTP sanitizado](../lab/gns3/linux/prova-navegador.json). Consulte separadamente o ensaio de NETCONF e tráfego entre convidados do [guia GNS3 Linux](GNS3-LINUX.md).
