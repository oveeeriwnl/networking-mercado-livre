#!/bin/sh
set -eu
umask 077

usage() {
    printf '%s\n' 'Uso: sh lab/cml/iniciar-atlas.sh definir-senha|servir' >&2
    exit 2
}

[ "$#" -eq 1 ] || usage
action=$1
case "$action" in
    definir-senha|servir) ;;
    *) usage ;;
esac

repo=$(CDPATH= cd "$(dirname "$0")/../.." && pwd -P)
account_home=$(awk -F: -v uid="$(id -u)" '$3 == uid { print $6; exit }' /etc/passwd)
case "$account_home" in
    /*) ;;
    *) printf '%s\n' 'A conta local precisa ter um HOME válido.' >&2; exit 1 ;;
esac
HOME=$account_home
export HOME

base="${ATLAS_CML_BASE:-$account_home/.local/share/atlas-cml}"
case "$base" in
    /*) ;;
    *) printf '%s\n' 'Use um caminho absoluto de estado Linux.' >&2; exit 1 ;;
esac
python="$base/venv/bin/python"
[ -x "$python" ] || {
    printf 'Prepare o ambiente virtual do guia em %s.\n' "$base/venv" >&2
    exit 1
}

CAMPUS_STATE_DIR="$base/portal"
CAMPUS_IOS_STATE_DIR="$base/ios"
export CAMPUS_STATE_DIR CAMPUS_IOS_STATE_DIR
mkdir -p "$CAMPUS_STATE_DIR" "$CAMPUS_IOS_STATE_DIR"
unset CAMPUS_VISITA_LOCAL
cd "$repo"

case "$action" in
    definir-senha)
        # Configure a senha num terminal, em uma etapa separada do day-0.
        if ! [ -t 0 ] || ! [ -t 2 ]; then
            printf '%s\n' 'Abra um terminal interativo da APP para definir a senha do portal.' >&2
            exit 1
        fi
        exec "$python" -B -m campus.banca --definir-senha
        ;;
    servir)
        exec "$python" -B -m campus.banca --integrado --porta "${ATLAS_CML_PORT:-5241}"
        ;;
esac
