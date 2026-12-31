"""Bounded layer-aware toolpath preview of actual G-code, not a simulator."""
from dataclasses import dataclass, field
from array import array
import re
from .core import CODE, PARAM

COLORS={'Parete':'#f6ab56','Esterna':'#f17a52','Riempimento':'#f3d16a','Solido':'#57b8d4','Supporti':'#80c997','Adesione':'#b8a1e3','Viaggio':'#526273','Altro':'#aab4bf'}
ROLE_NAMES={'perimeter':'Parete','external perimeter':'Esterna','internal infill':'Riempimento','solid infill':'Solido','top solid infill':'Solido','bridge infill':'Solido','gap fill':'Parete','skirt/brim':'Adesione','ironing':'Solido'}
@dataclass
class Layer:
    z:float=0
    roles:dict=field(default_factory=dict)
    support_heights:array=field(default_factory=lambda:array('f'))
    def add(self,role,x,y,a,b,z=None):
        self.roles.setdefault(role,array('f')).extend((x,y,a,b))
        if role=='Supporti':self.support_heights.append(self.z if z is None else z)

@dataclass
class Preview:
    layers:list
    truncated:bool=False
    support_filament_mm:float=0.

def read_layers(path,cancel=None,limit=1_500_000):
    layers=[];layer=None;role='Altro';x=y=z=e=0.;absolute=True;extrude_absolute=True;count=0;truncated=False;support_filament=0.
    with open(path,encoding='utf-8',errors='replace') as f:
        for i,raw in enumerate(f):
            if cancel and i%4096==0 and cancel.is_set():raise ValueError('Slicing annullato.')
            line=raw.strip()
            if line==';LAYER_CHANGE':
                layer=Layer(z);layers.append(layer);continue
            if line.startswith(';Z:') and layer is not None:
                try:layer.z=float(line[3:])
                except ValueError:pass
                continue
            if line.startswith(';TYPE:'):
                r=line[6:].strip().lower();role=ROLE_NAMES.get(r,'Supporti' if 'support' in r else 'Altro');continue
            line=line.split(';',1)[0].strip();m=CODE.match(line)
            if not m:continue
            cmd=m.group(1).upper()+str(int(m.group(2)))
            params={a.upper():float(b) for a,b in PARAM.findall(line[m.end():])}
            if cmd=='G90':absolute=True;extrude_absolute=True
            elif cmd=='G91':absolute=False;extrude_absolute=False
            elif cmd=='M82':extrude_absolute=True
            elif cmd=='M83':extrude_absolute=False
            elif cmd=='G92':x,y,z,e=(params.get(k,v) for k,v in zip('XYZE',(x,y,z,e)))
            elif cmd=='G28':x=y=z=0.
            elif cmd in ('G0','G1'):
                a,b,c=(params.get(k,v) if absolute else v+params.get(k,0) for k,v in zip('XYZ',(x,y,z)))
                ne=params.get('E',e) if extrude_absolute else e+params.get('E',0)
                if layer is not None and (a!=x or b!=y):
                    if role=='Supporti' and ne>e+1e-7:support_filament+=ne-e
                    if count<limit:
                        layer.add(role if ne>e+1e-7 else 'Viaggio',x,y,a,b,c);count+=1
                    else:truncated=True
                x,y,z,e=a,b,c,ne
    return Preview(layers,truncated,support_filament)
