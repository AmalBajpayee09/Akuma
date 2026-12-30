#!/bin/sh
# Launch from an extracted source archive or a checkout.
set -eu
cd "$(dirname "$0")"
command -v git >/dev/null || { echo "Install Git and retry." >&2; exit 1; }
py=.venv-studio/bin/python
if [ ! -x "$py" ]; then
    python_bin=${AKUMA_PYTHON:-python3}
    "$python_bin" -c 'import sys; sys.exit(sys.version_info < (3,11))' || {
        echo "Choose Python 3.11+ with AKUMA_PYTHON=python3.12 sh Start-Akuma.sh" >&2
        exit 1
    }
    "$python_bin" -m venv .venv-studio
fi
"$py" -m pip install --disable-pip-version-check .
"$py" -m pip check
.venv-studio/bin/akuma --version
if [ "${1:-}" = "--check" ]; then
    exec .venv-studio/bin/akuma studio --help
fi
echo "Keep this terminal open. Press Ctrl+C to stop Studio."
exec .venv-studio/bin/akuma studio
