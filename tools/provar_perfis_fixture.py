"""Prova HTTP local de reuso dos perfis e do mesmo backup após reiniciar a fixture."""
from contextlib import contextmanager
from datetime import datetime, timezone
from http.cookiejar import CookieJar
import json
import os
from pathlib import Path
import re
import selectors
import subprocess
import sys
import tempfile
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener

REPO = Path(__file__).resolve().parents[1]
DEVICE = "/api/nodes/access-01/"


def check(value, message):
    if not value:
        raise RuntimeError(message)


def no_access_data(payload):
    if isinstance(payload, dict):
        denied = {"username", "password", "secret", "password_file", "secret_file", "known_hosts", "operator_code"}
        check(not denied.intersection(payload), "Campo de autenticação na resposta")
        for v in payload.values():
            no_access_data(v)
    elif isinstance(payload, list):
        for v in payload:
            no_access_data(v)


class Browser:
    def __init__(self, origin):
        self.origin = origin
        self.opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))
        page = self.opener.open(origin + "/", timeout=8).read().decode()
        token = re.search(r'<meta name="noc-token" content="([^"]+)">', page)
        check(token, "HTML do portal sem nonce")
        self.csrf = token[1]

    def api(self, path, data=None, expected=200):
        headers = {"Accept": "application/json"}
        content = None
        if data is not None:
            headers.update({"Content-Type": "application/json", "Origin": self.origin, "X-NOC-Token": self.csrf})
            content = json.dumps(data).encode()
        req = Request(self.origin + path, content, headers)
        try:
            response = self.opener.open(req, timeout=10)
        except HTTPError as exc:
            response = exc
        with response:
            check(response.status == expected, f"{path} retornou {response.status}, esperado {expected}")
            result = json.loads(response.read())
        no_access_data(result)
        return result

    def pair(self, env):
        status = self.api("/api/session")
        check(status["mode"] == "local" and not status["authorized"], "A nova sessão não iniciou sem autorização")
        reference = self.api("/api/session/pair", {})["reference"]
        subprocess.run([sys.executable, "-B", "-m", "campus.demo", "--aprovar-sessao", reference],
                       cwd=REPO, env=env, check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=15)
        check(self.api("/api/session")["authorized"], "O pareamento local não autorizou a sessão")

    def rename(self, host):
        plan = self.api(DEVICE + "preview", {"hostname": host})
        applied = self.api(DEVICE + "apply", {"token": plan["token"], "save": False})
        check(applied["status"] == "ok", "Falha na aplicação sintética")


@contextmanager
def portal(env):
    with subprocess.Popen([sys.executable, "-B", "-m", "campus.demo", "--pareamento-local"], cwd=REPO, env=env,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as child:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(child.stdout, selectors.EVENT_READ)
                check(selector.select(20), "A fixture não iniciou em loopback")
            match = re.search(r"(http://127\.0\.0\.1:\d+)/", child.stdout.readline())
            check(match and child.poll() is None, "A fixture não informou o listener privado")
            yield Browser(match[1])
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)


def audit():
    with tempfile.TemporaryDirectory(prefix="atlas-perfis-") as tmp:
        state = Path(tmp) / "fixture"
        env = {**os.environ, "CAMPUS_FIXTURE_DIR": str(state), "CAMPUS_PORT": "0", "PYTHONDONTWRITEBYTECODE": "1"}
        with portal(env) as first:
            first.pair(env)
            check(first.api("/api/scenario")["mode"] == "fixture", "O modo deveria ser sintético")
            manifest = json.loads((state / "targets.json").read_text())
            refs = {Path(item["password_file"]) for item in manifest.values()}
            check(len(refs) == 4 and all(p.parent == state and p.stat().st_mode & 0o777 == 0o600 for p in refs),
                  "A fixture nova deveria ter quatro referências próprias 0600")
            start = first.api(DEVICE + "read", {})["snapshot"]["hostname"]
            second_node = first.api("/api/nodes/access-02/read", {})["snapshot"]
            check(second_node["hostname"] == "ACCESS-02", "Leitura da segunda caixa não corresponde ao cadastro")
            item = first.api(DEVICE + "backups", {"source": "running"}, 201)["backup"]
            before = (item["id"], item["sha256"])
            first.rename("ACCESS-PROVA")
        with portal(env) as again:
            again.pair(env)
            entries = again.api(DEVICE + "backups")["backups"]
            check([(b["id"], b["sha256"]) for b in entries] == [before], "ID ou hash mudou entre processos")
            report = again.api(DEVICE + "compare", {"backup_id": before[0]})
            check(report["counts"].get("divergente") == 1 and any(
                r["path"] == "/config/hostname" and r["expected"] == start and r["observed"] == "ACCESS-PROVA"
                for r in report["rows"]), "Mudança de hostname não identificada após reinício")
            again.api("/api/nodes/access-02/compare", {"backup_id": before[0]}, 404)
            check(again.api(DEVICE + "read", {})["snapshot"]["hostname"] == "ACCESS-PROVA",
                  "A comparação alterou o estado da caixa")
            again.rename(start)
            restored = again.api(DEVICE + "compare", {"backup_id": before[0]})
            check(restored["counts"].get("divergente") == 0, "Restauração não confirmada")
    return {"tipo": "fixture IOS simulada; HTTP real em loopback", "utc": datetime.now(timezone.utc).isoformat(),
            "caixas_lidas": ["ACCESS-01", "ACCESS-02"], "referencias_distintas_novas_0600": len(refs),
            "processos_do_portal": 2, "sessoes_http_novas_pareadas": 2, "credenciais_ssh_enviadas_via_http": False,
            "backup": {"caixa": "ACCESS-01", "fonte": "running", "id": before[0], "sha256": before[1],
                       "http_criacao": 201, "mesmo_id_e_sha256_apos_reinicio": True},
            "backup_da_outra_caixa_http": 404, "diferencas_apos_edicao": 1, "diferencas_apos_restaurar": 0}


if __name__ == "__main__":
    print(json.dumps(audit(), ensure_ascii=False, indent=2))
