"""Demonstração de interface com CLI em memória. Executar da raiz: python -m tests.demo_fixture."""
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app import create_app
import switch_ops
from .test_switch import IOSFixture


def main():
    device = IOSFixture()
    with ExitStack() as scope:
        directory = Path(scope.enter_context(TemporaryDirectory()))
        scope.enter_context(patch.object(switch_ops, "settings", return_value=(99, {})))
        scope.enter_context(patch.object(switch_ops, "connect", return_value=device))
        scope.enter_context(patch.object(switch_ops, "private_directory", return_value=directory))
        app = create_app()

        @app.after_request
        def identify_fixture(response):
            if response.mimetype == "text/html":
                html = response.get_data(as_text=True)
                response.set_data(html.replace("<main", "<aside role='note'><strong>Ensaio com CLI simulada · sem SSH</strong></aside><main", 1))
            return response

        app.run(host="127.0.0.1", port=5190, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
