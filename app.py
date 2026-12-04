"""Interface HTTP local do laboratório. Executar no Bash do WSL com python app.py."""

import re
import secrets

from flask import Flask, abort, render_template, request, session

from switch_ops import run

DEFAULT_HOSTNAME = "SWITCH-AUTOMATIZADO"
DEFAULT_ROWS = [("10", "VLAN_DADOS"), ("20", "VLAN_VOZ"), ("50", "VLAN_SEGURANÇA")]
FORM_FIELDS = {"csrf_token", "hostname", "vlan_id", "vlan_name", "action"}
ACTIONS = {"aplicar": "Aplicar e validar", "validar": "Somente validar"}
STATUS_LABELS = {
    "ok": "Validação positiva",
    "divergencia": "Divergência encontrada",
    "entrada": "Revise o formulário",
    "conexao": "Falha de conexão SSH",
    "comando": "Falha de comando",
    "parcial": "Possível aplicação parcial",
    "save": "Falha ao salvar ou conferir a persistência",
    "backup": "Falha no backup",
    "persistencia_limitada": "Persistência parcialmente verificável",
    "ocupado": "Switch ocupado",
    "ambiente": "Configuração do laboratório incompleta",
    "inesperado": "Execução interrompida",
}


def validated_vlans(hostname, rows):
    if not re.fullmatch(r"[A-Za-z](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", hostname):
        raise ValueError("Use um hostname de até 63 caracteres ASCII. Comece com uma letra, termine com letra ou dígito e use hífen apenas no interior.")

    vlans = {}
    names = set()
    for index, (raw_id, name) in enumerate(rows, 1):
        if not re.fullmatch(r"[0-9]{1,4}", raw_id) or not 2 <= int(raw_id) <= 1001:
            raise ValueError(f"Linha {index}. Informe um ID entre 2 e 1001 usando dígitos ASCII.")
        vlan_id = int(raw_id)
        if vlan_id in vlans:
            raise ValueError(f"Linha {index}. O ID {vlan_id} aparece mais de uma vez.")
        if not re.fullmatch(r"[A-Za-zÇç0-9_-]+", name) or len(name.encode("utf-8")) > 32:
            raise ValueError(f"Linha {index}. Use letras ASCII, Ç, ç, dígitos, hífen ou sublinhado e respeite o limite de 32 bytes UTF-8.")
        if name.casefold() in names:
            raise ValueError(f"Linha {index}. Cada VLAN precisa de um nome distinto.")
        names.add(name.casefold())
        vlans[vlan_id] = name
    return vlans


def create_app(runner=run):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=secrets.token_bytes(32),
        SESSION_COOKIE_NAME="lab_networking_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        MAX_CONTENT_LENGTH=8192,
        TRUSTED_HOSTS=["127.0.0.1", "localhost"],
    )

    @app.after_request
    def protect_response(response):
        response.headers.update({
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        })
        return response

    @app.route("/", methods=["GET", "POST"])
    def index():
        hostname = DEFAULT_HOSTNAME
        rows = DEFAULT_ROWS
        result = None
        action = None
        http_status = 200
        if request.method == "POST":
            if request.mimetype != "application/x-www-form-urlencoded":
                abort(415)
            form = request.form
            token = form.get("csrf_token", "")
            if (not re.fullmatch(r"[A-Za-z0-9_-]{43}", token)
                    or not secrets.compare_digest(session.get("csrf_token", ""), token)):
                abort(403, "A sessão do formulário expirou. Reabra a página e tente novamente.")

            ids = form.getlist("vlan_id")
            names = form.getlist("vlan_name")
            if (set(form) != FORM_FIELDS or request.args
                    or any(len(form.getlist(key)) != 1 for key in ("action", "hostname", "csrf_token"))
                    or len(ids) != 3 or len(names) != 3 or form["action"] not in ACTIONS):
                abort(400, "Os campos enviados não correspondem ao formulário do laboratório.")

            action = form["action"]
            hostname = form["hostname"]
            rows = list(zip(ids, names))
            try:
                vlans = validated_vlans(hostname, rows)
            except ValueError as error:
                result = {"status": "entrada", "message": str(error), "rows": [], "details": []}
                http_status = 422
            else:
                try:
                    result = runner(hostname, vlans, apply=action == "aplicar")
                except Exception:
                    # Uma exceção do driver pode conter trechos de configuração privada.
                    result = {
                        "status": "inesperado",
                        "message": "Confira o estado atual pela CLI de gerência antes de repetir a operação.",
                        "rows": [], "details": [],
                    }
                    http_status = 500

        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(32)
        return render_template(
            "index.html", hostname=hostname, vlan_rows=rows, result=result, labels=STATUS_LABELS,
            action_label=ACTIONS.get(action), csrf_token=session["csrf_token"],
        ), http_status

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5188, debug=False, use_reloader=False)
