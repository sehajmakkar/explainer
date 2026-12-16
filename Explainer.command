#!/bin/zsh
# Double-click this to open the interface.
cd "${0:A:h}" && exec .venv/bin/python -W ignore app.py "$@"
