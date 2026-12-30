#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname -- "$0")"
if [[ $EUID -eq 0 ]]; then echo "Avvia l'installazione come utente normale (senza sudo)."; exit 1; fi
PY=python3
if [[ -x .venv/bin/python ]]; then PY=.venv/bin/python; fi
if ! "$PY" -c 'import PySide6.QtWidgets, numpy; from printrun.printcore import printcore; from serial.tools import list_ports' >/dev/null 2>&1; then
    echo "Installazione dipendenze su Fedora/Nobara..."
    sudo dnf install python3-pyside6 printrun python3-pyserial python3-numpy
    PY=python3
    "$PY" -c 'import PySide6.QtWidgets, numpy; from printrun.printcore import printcore; from serial.tools import list_ports'
fi
# Heretic 3D calls only the local CLI engine, never the PrusaSlicer GUI.
if ! "$PY" -c 'from blasfemia.slicer import find_engine; assert find_engine()' >/dev/null 2>&1; then
    echo "Installazione del motore di slicing locale..."
    sudo dnf install prusa-slicer
    "$PY" -c 'from blasfemia.slicer import find_engine; assert find_engine(), "Motore CLI non trovato"'
fi
# Compile the local CPU renderer, without privileges or Python development headers.
if ! command -v cc >/dev/null; then sudo dnf install gcc; fi
"$PY" -m blasfemia.raster
# Only the fixed, vendor/product-specific udev rule needs administrator rights.
# User applications are not run as root.
sudo install -m 0644 packaging/70-blasfemia-tronxy.rules /etc/udev/rules.d/70-blasfemia-tronxy.rules
sudo udevadm control --reload-rules
shopt -s nullglob
for device in /dev/ttyUSB*; do
    properties=$(udevadm info --query=property --name="$device" 2>/dev/null || true)
    if grep -qx 'ID_VENDOR_ID=1a86' <<< "$properties" && grep -qx 'ID_MODEL_ID=7523' <<< "$properties"; then
        syspath=$(udevadm info --query=path --name="$device")
        sudo udevadm trigger --action=change "/sys$syspath"
        sudo udevadm settle --timeout=10 || true
        # A non-logind session might not grant uaccess immediately. Grant only
        # the current user, only this device instance, in that situation.
        if [[ ! -r $device || ! -w $device ]] && command -v setfacl >/dev/null; then
            sudo setfacl -m "u:$(id -un):rw" "$device"
        fi
    fi
done
"$PY" packaging/install_desktop.py
if command -v kbuildsycoca6 >/dev/null; then kbuildsycoca6 --noincremental >/dev/null 2>&1 || true; fi
printf '\nHeretic 3D installato. Apri il menu delle applicazioni e cerca Heretic 3D.\n'
