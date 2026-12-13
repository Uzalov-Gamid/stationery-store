#!/bin/zsh -f
set -eu
cd -- "${0:A:h}"
if [[ ! -x .venv/bin/python ]]; then
    print -u2 'Сначала установите зависимости по инструкции в README.md в папке проекта.'
    exit 1
fi
exec .venv/bin/python -B main.py --demo --pair
