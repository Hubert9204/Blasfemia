#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname -- "$0")"
if [[ -x .venv/bin/python ]]; then
    PY=.venv/bin/python
else
    PY=python3
fi
if ! "$PY" -c 'import PySide6.QtWidgets, numpy; from printrun.printcore import printcore; from serial.tools import list_ports' >/dev/null 2>&1; then
    echo "Dipendenze mancanti. Su Nobara: sudo dnf install python3-pyside6 printrun python3-pyserial python3-numpy"
    echo "Vedi README.md per l'ambiente isolato con Printrun 2.2.0."
    exit 1
fi
exec "$PY" -m blasfemia
