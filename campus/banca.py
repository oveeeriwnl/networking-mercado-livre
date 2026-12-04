"""Servidor local e emissão de entrada da conta que preparou o laboratório."""
import argparse
import getpass
import os
import secrets

from werkzeug.security import generate_password_hash
from werkzeug.serving import make_server

from . import settings
from .app import create_app
from .bench_session import BenchSessions, issue_launcher, write_new


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--integrado", action="store_true", help="inicia o Site Demo Cisco e os sites Linux matriculados")
    group.add_argument("--linux", action="store_true", help="inicia a bancada Linux NETCONF")
    group.add_argument("--fixture", action="store_true", help="inicia a bancada CLI sintética")
    group.add_argument("--emitir", action="store_true", help="gera uma entrada privada e imprime apenas seu caminho")
    group.add_argument("--definir-senha", action="store_true", help="configura a senha opcional da aplicação via terminal privado")
    parser.add_argument("--porta", type=int, default=int(os.environ.get("CAMPUS_PORT", "5241")))
    parser.add_argument("--visita-local", action="store_true", help="abre o cenário declarado para visita local; operações exigem sessão da banca")
    args = parser.parse_args()
    if args.visita_local and not args.integrado:
        parser.error("--visita-local requer --integrado.")
    if not 1 <= args.porta <= 65535:
        parser.error("Porta inválida.")
    if args.emitir:
        try:
            print(issue_launcher(args.porta))
        except (OSError, settings.SetupError):
            parser.exit(1, "Bancada indisponível. Confira o estado privado e a porta do servidor.\n")
        return
    if args.definir_senha:
        secret = getpass.getpass("Nova senha da aplicação (mínimo 12 caracteres): ")
        if not 12 <= len(secret) <= 256 or secret != getpass.getpass("Confirme a senha da aplicação: "):
            parser.error("Use uma senha de 12 a 256 caracteres e repita o mesmo valor.")
        folder = settings.state_dir()
        temp = folder / (".banca-senha-" + secrets.token_hex(8))
        write_new(temp, generate_password_hash(secret))
        os.replace(temp, folder / ".banca-senha")
        return
    if args.fixture:
        from . import demo
        demo.initialize()
    manager = BenchSessions()
    app = create_app(fixture=args.fixture, linux=args.linux, integrated=args.integrado, bench_sessions=manager,
                     local_visit=args.visita_local or (args.integrado and os.getenv("CAMPUS_VISITA_LOCAL") == "1"))
    with make_server("127.0.0.1", args.porta, app, threaded=True) as server:
        app.config["SESSION_COOKIE_NAME"] = f"atlas_banca_{server.server_port}"
        with manager.running(server.socket):
            print(f"Atlas Campus · Ambiente local em http://127.0.0.1:{server.server_port}/", flush=True)
            server.serve_forever()


if __name__ == "__main__":
    main()
