"""Audita o conteúdo alcançável pelos refs deste projeto antes de sua publicação."""
import hashlib
from pathlib import PurePosixPath
import re
import subprocess
import sys

# Recursos gráficos revisados. Uma alteração exige nova inspeção.
GRAFICOS = {
    "docs/imagens/atlas-access-01-cml.png": "41cd63d38ed8aa214db5b007bf0cb602ee903cff3441e93ad2b46fb8ff0216cb",
    "docs/imagens/atlas-campus-demo.png": "b3b5efdac47d8eb019fa8f4da184706355941aa84ebf93ff11608d4590b34cb0",
    "campus/static/atlas-campus.svg": "736c112e55da3d5a3f807d37c51064dc4330dd22b789472fcfba0ea7ebdfcfaf",
    "docs/campus-previa-fixture.png": "d26bac4b05b32618b8bb47e0074d571d6e7db3f3ff2c46648faee234901efc18",
    "docs/campus-mapa.png": "8ab53fb6080d8531e792bc83a1be41c04ca047bdcdef5af3bca56194136c7d41",
    "docs/portal-backup.png": "3200485269bfb58334f061fcbce29e242d6aa0501aed20e03b8c08a78543520f",
    "docs/portal-comparacao.png": "1996f25403cc73b2bf5612ac98da38e2f6fffab6aea5d8e86b8ad131525deed2",
    "docs/portal-inventario.png": "3c93323bb75c614b7e94890f1cb3f528592402c96e0cea97a84e0901d7a13cb9",
    "docs/noc-vlan20.jpg": "479010f929fa20f75f2c20286015c7b00a5eaaa24c90d478f77344358696f0ec",
    "docs/formulario.jpg": "0b12241006fca5a1917a207e5c3cf77a9724dbead242fcea7cd7b27af380e645",
    "docs/aplicacao-fixture.jpg": "ee87bb6836a69c8b4a232e861e667ceda28bc4487af5b7d7c7620e78e047ccfe",
    "docs/alerta-fixture.jpg": "608c12c372ed47c3e9ebd13d4b93a45eab1788973fcd174a858398db3be85bc5",
}
FONTES = {".py", ".ps1", ".html", ".css", ".md", ".yml", ".js", ".yang"}
ESPECIAIS = {".gitignore", ".gitattributes", "requirements.txt", "lab/bootstrap.cfg.in", "lab/gns3/bootstrap.cfg.in",
             "tests/interactive-cli.test.cjs",
             "noc/requirements.txt", "lab/vpn/Dockerfile", "lab/vpn/libreswan.conf", "lab/vpn/swanctl.conf",
             "lab/vpn/evidencia.txt", "lab/junos/evidencia.txt", "lab/campus/scenario.json",
             "lab/gns3/linux/Atlas-Linux.gns3", "lab/gns3/linux/Atlas-Galpao.gns3", "lab/gns3/linux/init-guest.sh", "lab/gns3/linux/navegador.sh",
             "lab/gns3/linux/prova-navegador.json"}
INDICIOS = {
    "PSK literal em configuração IPsec": r"""(?mi)^\s*(?:secret\s*=|[^#\n]*?:\s*PSK)\s*["']?[a-zA-Z0-9+/=_-]{8,}["']?\s*$""",
    "caminho de perfil pessoal": r"""(?i)(?:[a-z]:[\\/]+users|/mnt/[a-z]/users)[\\/]+[a-z0-9_.-]+[\\/]""",
    "endereço de túnel temporário": r"(?i)https?://[a-z0-9-]+\.trycloudflare\.com",

    "chave privada": r"-----BEGIN (?:[A-Z0-9 ]* )?PRIVATE KEY-----",
    "token estruturado": r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[A-Z0-9]{16})\b",
    "material de autenticação IOS": r"(?mi)^\s*(?:enable secret|username \S+ [^\n]*?secret)\s+(?!@@ML_PASSWORD@@)(?:[05789]\s+)?[^\s@]{6,}\s*$",
    "segredo em configuração ativa": r"(?mi)^\s*set\s+(?:psksecret|password|api-key)\s+(?:ENC\s+)?[A-Za-z0-9+/=._-]{10,}\s*$",
    "segredo exportado literal": r'''(?mi)^\s*export (?:SWITCH_PASSWORD|SWITCH_SECRET|PSK|GH_TOKEN)=["']?[a-zA-Z0-9+/_=-]{8,}["']?\s*$''',
    "credencial em URL": r"https?://[^/\s:@]+:[^/\s@]{3,}@",
}
PADROES = {label: re.compile(expr) for label, expr in INDICIOS.items()}


def git(*args):
    return subprocess.check_output(["git", *args])


def revisar():
    commits = git("rev-list", "--all").decode().splitlines()
    vistos, arquivos = set(), set()
    falhas = set()
    for commit in commits:
        # Mensagens de commit também viajam no bundle.
        mensagem = git("log", "-1", "--format=%B", commit).decode("utf-8")
        for regra, padrao in PADROES.items():
            if padrao.search(mensagem):
                falhas.add((commit[:12], regra + " na mensagem de commit"))
        for entrada in git("ls-tree", "-r", "-z", commit).split(b"\0"):
            if not entrada:
                continue
            metadados, raw = entrada.split(b"\t", 1)
            modo, tipo, oid = metadados.decode().split()
            nome = raw.decode("utf-8")
            if (nome, oid) in vistos:
                continue
            vistos.add((nome, oid))
            arquivos.add(nome)
            if modo not in {"100644", "100755"} or tipo != "blob":
                falhas.add((nome, "tipo de entrada inesperado"))
                continue
            data = git("cat-file", "blob", oid)
            if nome in GRAFICOS:
                if hashlib.sha256(data).hexdigest() != GRAFICOS[nome]:
                    falhas.add((nome, "recurso gráfico requer revisão visual"))
                continue
            path = PurePosixPath(nome)
            if nome not in ESPECIAIS and (path.suffix not in FONTES or any(
                    p.startswith(".") or p.casefold() in {"private", "logs", "backups", "images"}
                    for p in path.parts)):
                falhas.add((nome, "arquivo fora do conjunto de fontes previsto"))
                continue
            try:
                conteudo = data.decode("utf-8")
                if "\0" in conteudo:
                    raise ValueError
            except ValueError:
                falhas.add((nome, "conteúdo binário inesperado"))
                continue
            for regra, padrao in PADROES.items():
                if padrao.search(conteudo):
                    falhas.add((nome, regra))
    for nome in sorted(arquivos):
        print(nome)
    print(f"{len(commits)} commits; {len(vistos)} versões de arquivos; {len(arquivos)} caminhos.")
    for nome, causa in sorted(falhas):
        print(f"Revisar {nome}: {causa}", file=sys.stderr)
    if not commits or falhas:
        return 1
    if git("status", "--porcelain").strip():
        print("Árvore com mudanças locais. Audite também a revisão final.", file=sys.stderr)
        return 1
    print("Histórico conferido pelos critérios acima. Árvore limpa.")
    return 0


if __name__ == "__main__":
    raise SystemExit(revisar())
