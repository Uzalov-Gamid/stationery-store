#!/bin/zsh -f
set -eu
umask 077
cd -- "${0:A:h}"
if [[ ! -x .venv/bin/python ]] || ! .venv/bin/python -c 'import django, PySide6' 2>/dev/null; then
    print -u2 'Установите зависимости requirements.txt и requirements-web.txt по инструкции в README.md.'
    exit 1
fi
exec .venv/bin/python -B web.py --demo --buyer
