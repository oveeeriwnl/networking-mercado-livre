"""Servidor local e emissão de entrada da conta que preparou o laboratório."""
import argparse
import getpass
import os
import secrets

from werkzeug.security import generate_password_hash
from werkzeug.serving import make_server

from . import settings
from .app import create_app
from .bench_session import BenchSessions, WindowsBenchSessions, issue_launcher, write_new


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
    parser.add_argument("--broker-local", type=int, metavar="PORTA_WINDOWS",
                        help="usa o mediador da conta Windows na porta pública indicada")
    args = parser.parse_args()
    if args.broker_local is not None and (
            args.emitir or args.definir_senha or args.visita_local
            or not 1024 <= args.broker_local <= 65535 or args.porta == args.broker_local):
        parser.error("O mediador Windows requer modo de laboratório e portas pública e interna distintas.")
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
        if args.broker_local:
            if not os.environ.get("CAMPUS_STATE_DIR"):
                parser.error("Informe um estado privado exclusivo para a fixture Windows.")
            os.environ["CAMPUS_FIXTURE_DIR"] = str(settings.state_dir())
        demo.initialize()
    manager = WindowsBenchSessions(args.broker_local) if args.broker_local else BenchSessions()
    local_visit = not manager.transparent and (args.visita_local or (
        args.integrado and os.getenv("CAMPUS_VISITA_LOCAL") == "1"))
    app = create_app(fixture=args.fixture, linux=args.linux, integrated=args.integrado,
                     bench_sessions=manager, local_visit=local_visit)
    with make_server("127.0.0.1", args.porta, app, threaded=True) as server:
        name = f"atlas_windows_{args.broker_local}" if manager.transparent else f"atlas_banca_{server.server_port}"
        app.config["SESSION_COOKIE_NAME"] = name
        with manager.running(server.socket):
            url = f"http://127.0.0.1:{args.broker_local or server.server_port}/"
            print(f"Atlas Campus · Ambiente local em {url}", flush=True)
            server.serve_forever()


if __name__ == "__main__":
    main()
