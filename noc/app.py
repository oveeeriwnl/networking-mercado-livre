"""Console local de operação NETCONF da extensão, iniciado com python -m noc.app."""
from contextlib import closing
import hmac
import json
import os
import secrets
import sqlite3

from flask import Flask, abort, jsonify, render_template, request, session
from werkzeug.exceptions import HTTPException

from . import backups, compare as comparison, inventory, links, protocol


def create_app():
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=secrets.token_bytes(32), MAX_CONTENT_LENGTH=8192,
        TRUSTED_HOSTS=["127.0.0.1", "localhost"], SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict", SESSION_COOKIE_NAME="ml_noc_session",
    )

    @app.before_request
    def protect():
        if request.method == "POST":
            secret = session.get("nonce", "")
            provided = request.headers.get("X-NOC-Token", "")
            if not secret or not hmac.compare_digest(secret.encode(), provided.encode()):
                abort(403, description="A sessão mudou. Recarregue o painel antes de enviar.")
            if not request.is_json or not isinstance(request.get_json(silent=True), dict):
                abort(400, description="Envie um objeto JSON.")
            if request.headers.get("Sec-Fetch-Site") == "cross-site":
                abort(403, description="Origem da requisição recusada.")

    @app.after_request
    def headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        return response

    @app.errorhandler(HTTPException)
    def web_error(exc):
        return jsonify(error=exc.description), exc.code

    @app.errorhandler(inventory.InventoryError)
    def invalid(exc):
        return jsonify(error=str(exc)), 400

    @app.errorhandler(protocol.ProtocolError)
    def netconf_error(exc):
        code = getattr(exc, "http_status", None) or getattr(exc, "status", None)
        if not isinstance(code, int) or not 400 <= code <= 599:
            code = 409
        return jsonify(error=str(exc), category=getattr(exc, "status", None), rpc=getattr(exc, "rpc", []),
                       recovery=getattr(exc, "recovery", None), checks=getattr(exc, "checks", [])), code

    @app.errorhandler(OSError)
    @app.errorhandler(KeyError)
    @app.errorhandler(json.JSONDecodeError)
    @app.errorhandler(sqlite3.Error)
    def local_error(_exc):
        return jsonify(error="Falha ao abrir o estado privado ou o manifesto. Confira o bootstrap e as permissões."), 503

    @app.get("/")
    def dashboard():
        if "nonce" not in session:
            session["nonce"] = secrets.token_urlsafe(32)
        return render_template("index.html", csrf_token=session["nonce"])

    @app.route("/api/inventory", methods=["GET", "POST"])
    def list_inventory():
        allowed = inventory.profiles()
        with closing(inventory.connect()) as db:
            if request.method == "POST":
                target = inventory.save_target(db, allowed, request.get_json())
                return jsonify(target=target, targets=inventory.list_targets(db, allowed), endpoints=sorted(allowed))
            return jsonify(targets=inventory.list_targets(db, allowed), endpoints=sorted(allowed))

    @app.get("/api/targets/<int:tid>")
    def inspect(tid):
        with closing(inventory.connect()) as db:
            allowed = inventory.profiles()
            target = inventory.get_target(db, allowed, tid)
            result = links.observe(db, allowed, target, protocol.read(target))
        return jsonify(result)

    def selected_target(tid):
        with closing(inventory.connect()) as db:
            return inventory.get_target(db, inventory.profiles(), tid)

    @app.route("/api/targets/<int:tid>/backups", methods=["GET", "POST"])
    def target_backups(tid):
        target = selected_target(tid)
        if request.method == "GET":
            return jsonify(backups=backups.list_backups(target))
        data = request.get_json()
        if set(data) - {"source"} or data.get("source", "running") not in ("running", "startup"):
            abort(400, description="Escolha running ou startup como fonte da cópia.")
        result = backups.capture(target, source=data.get("source", "running"))
        return jsonify(backup=result), 201

    @app.post("/api/targets/<int:tid>/compare")
    def compare_target(tid):
        target = selected_target(tid)
        return jsonify(comparison.compare(target, request.get_json()))

    @app.post("/api/targets/<int:tid>/preview")
    def preview(tid):
        with closing(inventory.connect()) as db:
            target = inventory.get_target(db, inventory.profiles(), tid)
            plan = protocol.preview(target, request.get_json())
            token = inventory.issue(db, session["nonce"], target, plan)
        return jsonify({**plan, "token": token})

    @app.post("/api/targets/<int:tid>/apply")
    def apply(tid):
        data = request.get_json()
        if set(data) != {"token"} or not isinstance(data.get("token"), str) or len(data["token"]) > 100:
            abort(400, description="Uma prévia válida é necessária.")
        with closing(inventory.connect()) as db:
            target = inventory.get_target(db, inventory.profiles(), tid)
            op, rev = inventory.take(db, session["nonce"], target, data["token"])
        return jsonify(protocol.apply(target, op, rev))

    return app


def main():
    os.umask(0o077)
    port = int(os.getenv("NOC_PORT", "5192"))
    app = create_app()
    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False, threaded=True)


if __name__ == "__main__":
    main()
