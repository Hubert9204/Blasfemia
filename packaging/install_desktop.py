"""Install the desktop launcher for the current checkout and interpreter."""
import os
import shutil
import sys
from pathlib import Path


def desktop_exec_arg(value):
    # Desktop Entry Exec quoting, including the two levels of backslash escaping.
    value = str(value).replace('%', '%%')
    escaped = ''.join('\\' + c if c in '\\"`$' else c for c in value)
    return '"' + escaped.replace('\\', '\\\\') + '"'


def desktop_string(value):
    return str(value).replace('\\', '\\\\').replace('\n', '\\n').replace('\r', '\\r')


def install(root, data_home, python):
    root = Path(root).absolute()
    applications = Path(data_home) / 'applications'
    icons = Path(data_home) / 'icons/hicolor/256x256/apps'
    applications.mkdir(parents=True, exist_ok=True)
    icons.mkdir(parents=True, exist_ok=True)
    icon = icons / 'blasfemia.png'
    shutil.copyfile(root / 'blasfemia/assets/blasfemia.png', icon)
    entry = applications / 'blasfemia.desktop'
    entry.write_text('\n'.join([
        '[Desktop Entry]', 'Type=Application', 'Name=Blasfemia',
        'Comment=Preparazione modelli, slicing e stampa 3D via USB per Tronxy X1',
        f'Exec={desktop_exec_arg(python)} -m blasfemia',
        f'Path={desktop_string(root)}', 'Icon=blasfemia',
        'Terminal=false', 'StartupNotify=true', 'StartupWMClass=Blasfemia',
        'Categories=Utility;Engineering;', 'Keywords=3D;Printer;Marlin;Tronxy;STL;OBJ;3MF;G-code;', ''
    ]), encoding='utf-8')
    entry.chmod(0o644)
    return entry


if __name__ == '__main__':
    if os.geteuid() == 0:
        sys.exit('Installare come utente normale.')
    root = Path(__file__).absolute().parent.parent
    data_home = os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share'
    print(install(root, data_home, sys.executable))
