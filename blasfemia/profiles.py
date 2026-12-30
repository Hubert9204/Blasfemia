"""Validated, local-only reusable PLA presets."""
import json
import os
import tempfile
from pathlib import Path
from dataclasses import asdict,replace
from .slicer import Settings

BUILTINS={
    'PLA • Equilibrato':Settings(),
    'PLA • Dettaglio':replace(Settings(),layer=.12,first_layer=.20,speed=25,outer_speed=20),
    'PLA • Rapido':replace(Settings(),layer=.28,first_layer=.28,speed=45,infill_speed=45,infill=10,top_layers=3,bottom_layers=3),
    'PLA • Resistente':replace(Settings(),walls=4,infill=35,top_layers=5,bottom_layers=5),
}

def profile_path():return Path(os.environ.get('XDG_CONFIG_HOME',Path.home()/'.config'))/'blasfemia'/'profiles.json'

def load_profiles(path=None):
    path=Path(path or profile_path());out=dict(BUILTINS)
    if path.exists():
        if path.stat().st_size>100_000:raise ValueError('File profili troppo grande.')
        data=json.loads(path.read_text())
        if not isinstance(data,dict):raise ValueError('File profili non valido.')
        for name,value in data.items():
            if name in BUILTINS:continue
            if not isinstance(name,str) or not 1<=len(name)<=80:raise ValueError('Nome profilo non valido.')
            out[name]=Settings(**value).validate()
    return out

def save_profile(name,settings,path=None):
    name=name.strip()
    if not name or len(name)>80 or name in BUILTINS:raise ValueError('Scegli un nome personalizzato (massimo 80 caratteri).')
    path=Path(path or profile_path());profiles=load_profiles(path);profiles[name]=settings.validate()
    data={n:asdict(s) for n,s in profiles.items() if n not in BUILTINS}
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.profiles-',dir=path.parent)
    try:
        with os.fdopen(fd,'w') as f:json.dump(data,f,ensure_ascii=False,indent=2)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
