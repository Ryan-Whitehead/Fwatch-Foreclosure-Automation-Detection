#!/bin/sh
# Run the Fwatch demo from anywhere, with the right Python and paths.
cd "$HOME/foreclosure-watch" || exit 1
PYTHONPATH=src .venv/bin/python scripts/demo.py "$@"
