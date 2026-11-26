#!/usr/bin/env bash
# Run Dino_Miro. Creates a local virtualenv with Selenium on first run.
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    echo "First run: setting up .venv ..."
    python3 -m venv .venv || python3 -m venv --copies .venv
    .venv/bin/pip install -q -r requirements.txt
fi
exec .venv/bin/python dino_bot.py "$@"
