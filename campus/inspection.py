"""Consultas privadas da CLI e download do arquivo de configuração verificado."""
from io import BytesIO
import re

from flask import abort, jsonify, send_file

from . import ios


def register_routes(app, *, backend, resolve, get_node, authorized, data_fields,
                    device_locks, is_fixture):
    def cisco_modules(key):
        node = get_node(key)
        driver, storage = backend(key)
        if driver is not ios:
            abort(409, description="Esta caixa usa NETCONF. Consulte o get-config no painel Configuração.")
        return resolve(node), driver, storage

    @app.post("/api/nodes/<key>/console")
    def inspect_command(key):
        authorized()
        command = data_fields(("command",), ("command",))["command"]
        if command not in ("version", "interfaces", "running", "vlans"):
            abort(400, description="Selecione um comando de consulta disponível.")
        target, driver, _ = cisco_modules(key)
        with device_locks[key]:
            result = driver.console(target, command)
        return jsonify(**result, device_id=key, simulated=is_fixture)

    @app.post("/api/nodes/<key>/interface-detail")
    def inspect_interface(key):
        authorized()
        name = data_fields(("interface",), ("interface",))["interface"]
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9./:_-]{0,79}", name):
            abort(400, description="Escolha uma interface observada desta caixa.")
        target, driver, _ = cisco_modules(key)
        with device_locks[key]:
            result = driver.interface_detail(target, name)
        return jsonify(**result, device_id=key, simulated=is_fixture)

    @app.post("/api/nodes/<key>/backups/<backup_id>/download")
    def download_backup(key, backup_id):
        authorized()
        data_fields(())
        if not re.fullmatch(r"[0-9a-f]{32}", backup_id):
            abort(400, description="ID da cópia inválido.")
        target = resolve(get_node(key))
        _, storage = backend(key)
        with device_locks[key]:
            filename, raw, meta = storage.download(target, backup_id)
        response = send_file(BytesIO(raw), mimetype="application/octet-stream",
                             as_attachment=True, download_name=filename,
                             conditional=False, etag=False)
        response.headers["X-Backup-SHA256"] = meta["sha256"]
        return response
