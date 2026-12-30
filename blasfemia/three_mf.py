"""Geometry-only import of standard, single-package 3MF core models.

Material/printer profiles, production-extension external parts, executable
content and other vendor metadata are deliberately not imported.
"""
from pathlib import Path
import math
import zipfile
import xml.etree.ElementTree as ET
import numpy as np
from .scene import make_asset, MAX_TRIANGLES, MAX_OBJECTS, MAX_BYTES

NS='{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}'
IDENTITY=np.eye(4,dtype=np.float64)[:,:3]

def _matrix(s):
    if s is None:return IDENTITY
    values=[float(x) for x in s.split()]
    if len(values)!=12 or not all(math.isfinite(x) and abs(x)<=1e6 for x in values):
        raise ValueError('Trasformazione 3MF non valida.')
    return np.asarray(values).reshape(4,3)

def _transform(tri,m):
    out=tri@m[:3,:]+m[3,:]
    if not np.isfinite(out).all() or np.max(np.abs(out))>1e6:raise ValueError('Coordinate 3MF non valide.')
    if np.linalg.det(m[:3,:])<0:out=out[:,[0,2,1],:]
    return out

def _xml(data):
    if b'<!DOCTYPE' in data.upper() or b'<!ENTITY' in data.upper() or b'\x00' in data:raise ValueError('XML 3MF non supportato.')
    return ET.fromstring(data)

def read_3mf(path):
    path=Path(path)
    if path.stat().st_size>MAX_BYTES:raise ValueError('3MF troppo grande.')
    with zipfile.ZipFile(path) as archive:
        infos=archive.infolist()
        if len(infos)>1024 or len({i.filename for i in infos})!=len(infos):raise ValueError('Archivio 3MF non valido.')
        model='3D/3dmodel.model'
        if '_rels/.rels' in archive.namelist():
            info=archive.getinfo('_rels/.rels')
            if info.file_size>100_000:raise ValueError('Relazioni 3MF troppo grandi.')
            rel=_xml(archive.read(info))
            for r in rel:
                if r.get('Type','').endswith('/3dmodel'):
                    if r.get('TargetMode','Internal')!='Internal':raise ValueError('Modello 3MF esterno non supportato.')
                    model=r.attrib['Target'].lstrip('/')
                    break
        if '..' in model.split('/') or not model.lower().endswith('.model'):raise ValueError('Percorso 3MF non valido.')
        info=archive.getinfo(model)
        if info.file_size>30_000_000:raise ValueError('Geometria XML 3MF oltre 30 MB: esporta in STL.')
        root=_xml(archive.read(info))
    if root.tag!=NS+'model':raise ValueError('3MF core non riconosciuto.')
    unit=root.get('unit','millimeter')
    factor={'micron':.001,'millimeter':1,'centimeter':10,'inch':25.4,'foot':304.8,'meter':1000}.get(unit)
    if factor is None:raise ValueError('Unità 3MF non supportata.')
    resource=root.find(NS+'resources');build=root.find(NS+'build')
    if resource is None or build is None:raise ValueError('3MF senza risorse o piano.')
    nodes={}
    for obj in resource.findall(NS+'object'):
        ident=obj.attrib['id']
        if ident in nodes:raise ValueError('Identificatore 3MF duplicato.')
        nodes[ident]=obj
    if len(nodes)>2048:raise ValueError('Troppe risorse 3MF.')
    cache={};count=0
    def resolve(ident,stack=()):
        nonlocal count
        if ident in stack or len(stack)>24:raise ValueError('Riferimento ciclico o troppo profondo nel 3MF.')
        if ident in cache:return cache[ident]
        obj=nodes[ident];mesh=obj.find(NS+'mesh');components=obj.find(NS+'components')
        if mesh is not None and components is None:
            v=mesh.find(NS+'vertices');t=mesh.find(NS+'triangles')
            if v is None or t is None:raise ValueError('Mesh 3MF incompleta.')
            vs=v.findall(NS+'vertex');ts=t.findall(NS+'triangle')
            if not 0<len(ts)<=MAX_TRIANGLES or len(vs)>3*MAX_TRIANGLES:raise ValueError('Mesh 3MF troppo complessa.')
            vertices=np.array([[float(n.attrib[k]) for k in ('x','y','z')] for n in vs],dtype=np.float64)
            faces=np.array([[int(n.attrib[k]) for k in ('v1','v2','v3')] for n in ts])
            if not len(vertices) or not np.isfinite(vertices).all() or np.min(faces)<0 or np.max(faces)>=len(vertices):raise ValueError('Vertici 3MF non validi.')
            out=vertices[faces]
        elif components is not None and mesh is None:
            parts=[];total=0
            for c in components.findall(NS+'component'):
                if any(k.endswith('}path') for k in c.attrib):raise ValueError('Componenti esterni 3MF non supportati.')
                part=resolve(c.attrib['objectid'],stack+(ident,));total+=len(part)
                if total>MAX_TRIANGLES:raise ValueError('Assemblaggio 3MF troppo complesso.')
                parts.append(_transform(part,_matrix(c.get('transform'))))
            if not parts:raise ValueError('Assemblaggio 3MF vuoto.')
            out=np.concatenate(parts)
        else:raise ValueError('Tipo di oggetto 3MF non supportato.')
        count+=len(out)
        if count>MAX_TRIANGLES:raise ValueError('Risorse 3MF troppo complesse.')
        cache[ident]=out;return out
    items=[x for x in build.findall(NS+'item') if x.get('printable','1') not in ('0','false')]
    if not 1<=len(items)<=MAX_OBJECTS:raise ValueError('Il 3MF deve contenere da 1 a 24 oggetti stampabili.')
    results=[];total=0
    for i,item in enumerate(items):
        if any(k.endswith('}path') for k in item.attrib):raise ValueError('Componenti 3MF esterni non supportati.')
        part=resolve(item.attrib['objectid']);total+=len(part)
        if total>MAX_TRIANGLES:raise ValueError('Piano 3MF troppo complesso.')
        coords=_transform(part,_matrix(item.get('transform')))*factor
        results.append(make_asset(f'{path.stem}-{i+1}.3mf',coords))
    return results
