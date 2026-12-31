"""Exact geometry and a single, multi-object 150 mm build plate.

STL and OBJ meshes are imported into immutable numeric arrays. Placement and
rotation apply to *all* triangles, not to the preview sample. We save a new STL
for the external slicer, preserving the original model and its chosen placement.
"""
from __future__ import annotations

import io
import json
import math
import os
import struct
import tempfile
import zipfile
from dataclasses import dataclass, replace, asdict
from functools import cached_property
from pathlib import Path

import numpy as np

BED=150.0
MAX_BYTES=100_000_000
MAX_TRIANGLES=2_000_000
MAX_OBJECTS=24
RECORD=np.dtype([('normal','<f4',(3,)),('vertices','<f4',(3,3)),('attr','<u2')])

@dataclass(frozen=True,eq=False)
class Asset:
    name: str
    triangles: np.ndarray

    @property
    def count(self):return len(self.triangles)

    @property
    def dimensions(self):
        a=self.triangles.reshape(-1,3)
        return tuple(float(x) for x in a.max(axis=0)-a.min(axis=0))


def make_asset(name,triangles):
    arr=np.ascontiguousarray(triangles,dtype=np.float32)
    if arr.ndim!=3 or arr.shape[1:]!=(3,3) or not 0<len(arr)<=MAX_TRIANGLES:
        raise ValueError('Mesh vuota o troppo complessa.')
    if not np.isfinite(arr).all() or np.max(np.abs(arr))>1_000_000:
        raise ValueError('Coordinate del modello non valide.')
    flat=arr.reshape(-1,3)
    if np.any(flat.max(axis=0)-flat.min(axis=0)<=0):raise ValueError('Modello senza volume tridimensionale.')
    arr.setflags(write=False)
    return Asset(Path(name).name,arr)


def stl_bytes(name,data):
    if not 15<=len(data)<=MAX_BYTES:raise ValueError('STL vuoto o troppo grande.')
    n=struct.unpack_from('<I',data,80)[0] if len(data)>=84 else 0
    if n and len(data)==84+50*n:
        if n>MAX_TRIANGLES:raise ValueError('STL troppo complesso.')
        return make_asset(name,np.frombuffer(data,dtype=RECORD,count=n,offset=84)['vertices'])
    if not data.lstrip().lower().startswith(b'solid'):raise ValueError('STL non valido.')
    vertices=[];ended=False
    for raw in io.BytesIO(data):
        if len(raw)>4096:raise ValueError('Riga STL non valida.')
        p=raw.split()
        if p and p[0].lower()==b'vertex':
            if len(p)!=4:raise ValueError('Vertice STL non valido.')
            vertices.append(tuple(float(v) for v in p[1:]))
            if len(vertices)>3*MAX_TRIANGLES:raise ValueError('STL troppo complesso.')
        elif p and p[0].lower()==b'endsolid':ended=True
    if not ended or not vertices or len(vertices)%3:raise ValueError('STL ASCII incompleto.')
    return make_asset(name,np.asarray(vertices,dtype=np.float32).reshape(-1,3,3))


def obj_bytes(name,data):
    vertices=[];faces=[]
    for raw in io.BytesIO(data):
        p=raw.split(b'#',1)[0].split()
        if not p:continue
        if p[0]==b'v':
            if len(p)<4:raise ValueError('Vertice OBJ non valido.')
            vertices.append(tuple(float(x) for x in p[1:4]))
            if len(vertices)>MAX_TRIANGLES*3:raise ValueError('OBJ troppo complesso.')
        elif p[0]==b'f':
            indices=[]
            for token in p[1:]:
                index=int(token.split(b'/',1)[0]);idx=index-1 if index>0 else len(vertices)+index
                if index==0 or not 0<=idx<len(vertices):raise ValueError('Indice OBJ non valido.')
                indices.append(idx)
            if len(indices)<3:raise ValueError('Faccia OBJ non valida.')
            # OBJ polygons may be concave; avoid silent incorrect triangulation.
            if len(indices)>4:raise ValueError('OBJ con poligoni oltre quattro vertici: triangolalo o esportalo in STL.')
            for i in range(1,len(indices)-1):faces.append((indices[0],indices[i],indices[i+1]))
            if len(faces)>MAX_TRIANGLES:raise ValueError('OBJ troppo complesso.')
    if not faces:raise ValueError('OBJ privo di facce.')
    return make_asset(name,np.asarray(vertices,dtype=np.float32)[np.asarray(faces)])


def read_asset(path):
    path=Path(path)
    if not 15<=path.stat().st_size<=MAX_BYTES:raise ValueError('Modello vuoto o troppo grande (100 MB).')
    data=path.read_bytes()
    if path.suffix.lower()=='.stl':return stl_bytes(path.name,data)
    if path.suffix.lower()=='.obj':return obj_bytes(path.name,data)
    raise ValueError('Formato modello non supportato: scegli STL oppure OBJ.')


def rotation_matrix(x,y,z):
    x,y,z=map(math.radians,(x,y,z));sx,cx=math.sin(x),math.cos(x);sy,cy=math.sin(y),math.cos(y);sz,cz=math.sin(z),math.cos(z)
    return np.array([[cz,-sz,0],[sz,cz,0],[0,0,1]])@np.array([[cy,0,sy],[0,1,0],[-sy,0,cy]])@np.array([[1,0,0],[0,cx,-sx],[0,sx,cx]])

@dataclass(frozen=True,eq=False)
class Placed:
    asset: Asset
    x: float=75
    y: float=75
    scale: float=100
    rx: float=0
    ry: float=0
    rz: float=0
    mirror_x: bool=False
    mirror_y: bool=False
    blocked: frozenset[int]=frozenset()

    def __post_init__(self):
        for v in (self.x,self.y,self.scale,self.rx,self.ry,self.rz):
            if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v):raise ValueError('Trasformazione non valida.')
        if not .1<=self.scale<=500 or not -300<=self.x<=450 or not -3600<=self.rx<=3600 or not -3600<=self.ry<=3600 or not -3600<=self.rz<=3600 or not -300<=self.y<=450:
            raise ValueError('Trasformazione fuori dai limiti.')
        if type(self.mirror_x)!=bool or type(self.mirror_y)!=bool:raise ValueError('Specchiatura non valida.')
        if not isinstance(self.blocked,frozenset) or any(type(i) is not int or not 0<=i<self.asset.count for i in self.blocked):
            raise ValueError('Superfici escluse non valide.')

    @cached_property
    def local(self):
        # Centre on the *true* transformed bounds and drop to Z=0.
        matrix=rotation_matrix(self.rx,self.ry,self.rz)@np.diag([-1 if self.mirror_x else 1,-1 if self.mirror_y else 1,1])*self.scale/100
        coords=np.asarray(self.asset.triangles@matrix.T,dtype=np.float32)
        if self.mirror_x!=self.mirror_y:coords=coords[:,[0,2,1],:]
        flat=coords.reshape(-1,3);low=flat.min(axis=0);high=flat.max(axis=0)
        coords-=np.array([(low[0]+high[0])/2,(low[1]+high[1])/2,low[2]],dtype=np.float32)
        coords.setflags(write=False)
        return coords

    @cached_property
    def dimensions(self):
        flat=self.local.reshape(-1,3);return tuple(float(v) for v in flat.max(axis=0)-flat.min(axis=0))

    @property
    def box(self):
        w,h,_=self.dimensions
        return self.x-w/2,self.y-h/2,self.x+w/2,self.y+h/2

    def world(self,sampled=False):
        a=self.local
        if sampled and len(a)>1800:a=a[::math.ceil(len(a)/1800)]
        return a+np.array((self.x,self.y,0),dtype=np.float32)

    def move(self,**changes):
        new=replace(self,**changes)
        if all(getattr(self,k)==getattr(new,k) for k in ('scale','rx','ry','rz','mirror_x','mirror_y')):
            for k in ('local','dimensions'):
                if k in self.__dict__:new.__dict__[k]=self.__dict__[k]
        return new


def margin_for(settings):
    # Reserve room for adhesion features, compensation and the actual toolpath.
    return settings.brim+(5 if settings.support else 1)+(settings.skirts*settings.extrusion_width+settings.skirt_distance if settings.skirts else 0)+max(0,settings.xy_comp)+settings.brim_gap


def validate_scene(objects,settings):
    settings.validate()
    if not 1<=len(objects)<=MAX_OBJECTS:raise ValueError('Aggiungi da 1 a 24 modelli.')
    if sum(o.asset.count for o in objects)>MAX_TRIANGLES:raise ValueError('Piano troppo complesso (2 milioni di triangoli).')
    margin=margin_for(settings);gap=max(2,2*margin)
    for i,o in enumerate(objects):
        a,b,c,d=o.box
        if a<margin-1e-4 or b<margin-1e-4 or c>BED-margin+1e-4 or d>BED-margin+1e-4 or o.dimensions[2]+settings.z_hop>BED+1e-4:
            raise ValueError(f'{o.asset.name}: modello o margine oltre il volume della X1.')
        for p in objects[:i]:
            e,f,g,h=p.box
            if not (c+gap<=e+1e-4 or g+gap<=a+1e-4 or d+gap<=f+1e-4 or h+gap<=b+1e-4):
                raise ValueError('Oggetti troppo vicini o sovrapposti. Usa Disponi o spostali.')
    return True


def arrange(objects,settings):
    if not objects:return []
    margin=margin_for(settings);gap=max(2,2*margin)
    if len(objects)>MAX_OBJECTS or sum(o.asset.count for o in objects)>MAX_TRIANGLES:raise ValueError('Piano troppo complesso.')
    positions={};left=margin;y=margin;row_h=0.;max_right=margin
    # Deterministic conservative shelf packing, taller first.
    for i in sorted(range(len(objects)),key=lambda i:(-objects[i].dimensions[1],-objects[i].dimensions[0],i)):
        o=objects[i];w,h,z=o.dimensions
        if w+2*margin>BED or h+2*margin>BED or z+settings.z_hop>BED:raise ValueError(f'{o.asset.name}: modello troppo grande.')
        if left+w>BED-margin+1e-5:left=margin;y+=row_h+gap;row_h=0
        if y+h>BED-margin+1e-5:raise ValueError('Non c’è spazio sul piano per tutti gli oggetti.')
        positions[i]=(left+w/2,y+h/2);max_right=max(max_right,left+w);left+=w+gap;row_h=max(row_h,h)
    dx=(BED-margin-max_right)/2;dy=(BED-margin-(y+row_h))/2
    result=[o.move(x=positions[i][0]+dx,y=positions[i][1]+dy) for i,o in enumerate(objects)]
    validate_scene(result,settings);return result


def stl_data(triangles):
    n=len(triangles);rec=np.zeros(n,dtype=RECORD);rec['vertices']=triangles
    return b'Blasfemia mesh'.ljust(80,b'\0')+struct.pack('<I',n)+rec.tobytes()


def write_plate(path,objects):
    with Path(path).open('wb') as f:
        f.write(b'Blasfemia plate'.ljust(80,b'\0')+struct.pack('<I',sum(o.asset.count for o in objects)))
        for o in objects:
            rec=np.zeros(o.asset.count,dtype=RECORD);rec['vertices']=o.world();f.write(rec.tobytes())


def write_painted_plate(path,objects,cancel=None):
    """Write geometry and native PrusaSlicer face-level support blockers.
    No imported 3MF metadata, scripts or profiles are copied. The 3MF
    unsplit BLOCKER state is 2 << 2 = hex 8 (Prusa painting format v1).
    """
    with zipfile.ZipFile(path,'w',compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr('_rels/.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        with z.open('3D/3dmodel.model','w') as stream:
            def write(t):stream.write(t.encode('ascii'))
            write('<model xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" xmlns:slic3rpe="http://schemas.slic3r.org/3mf/2017/06" unit="millimeter"><metadata name="slic3rpe:Version3mf">1</metadata><metadata name="slic3rpe:FdmSupportsPaintingVersion">1</metadata><resources>')
            for obj_id,o in enumerate(objects,1):
                if cancel and cancel.is_set():raise ValueError('Slicing annullato.')
                vertices,indices=np.unique(o.world().reshape(-1,3),axis=0,return_inverse=True)
                faces=indices.reshape(-1,3)
                write(f'<object id="{obj_id}" type="model"><mesh><vertices>')
                for at in range(0,len(vertices),4096):
                    if cancel and cancel.is_set():raise ValueError('Slicing annullato.')
                    write(''.join(f'<vertex x="{x:.9g}" y="{y:.9g}" z="{zz:.9g}"/>' for x,y,zz in vertices[at:at+4096]))
                write('</vertices><triangles>')
                for at in range(0,len(faces),4096):
                    if cancel and cancel.is_set():raise ValueError('Slicing annullato.')
                    write(''.join(f'<triangle v1="{a}" v2="{b}" v3="{c}"'+(' slic3rpe:custom_supports="8"' if i in o.blocked else '')+'/>' for i,(a,b,c) in enumerate(faces[at:at+4096],at)))
                write('</triangles></mesh></object>')
            write('</resources><build>'+''.join(f'<item objectid="{i}"/>' for i in range(1,len(objects)+1))+'</build></model>')


def save_project(path,objects,settings):
    """Portable native project; all geometry and settings, no external paths or scripts."""
    settings.validate()
    if not 1<=len(objects)<=MAX_OBJECTS or sum(o.asset.count for o in objects)>MAX_TRIANGLES:raise ValueError('Piano troppo complesso o vuoto.')
    dest=Path(path);fd,tmp=tempfile.mkstemp(prefix='.blasfemia-',dir=dest.parent);os.close(fd)
    try:
        with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED) as z:
            manifest={'version':1,'settings':asdict(settings),'objects':[]}
            asset_ids={}
            for object_index,o in enumerate(objects):
                aid=asset_ids.get(id(o.asset))
                if aid is None:
                    aid=f'models/{len(asset_ids)}.stl';asset_ids[id(o.asset)]=aid;z.writestr(aid,stl_data(o.asset.triangles))
                entry={'asset':aid,'name':o.asset.name,**{k:getattr(o,k) for k in ('x','y','scale','rx','ry','rz','mirror_x','mirror_y')}}
                if o.blocked:
                    mark=f'blockers/{object_index}.bin';z.writestr(mark,np.asarray(sorted(o.blocked),dtype='<u4').tobytes());entry['blockers']=mark
                manifest['objects'].append(entry)
            z.writestr('project.json',json.dumps(manifest,ensure_ascii=False))
        os.replace(tmp,dest)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def load_project(path,settings_type):
    if Path(path).stat().st_size>MAX_BYTES*2:raise ValueError('Progetto troppo grande.')
    with zipfile.ZipFile(path) as z:
        infos=z.infolist()
        if len(infos)>2*MAX_OBJECTS+1 or len({i.filename for i in infos})!=len(infos) or sum(i.file_size for i in infos)>MAX_BYTES*2:raise ValueError('Archivio progetto non valido o troppo grande.')
        if z.getinfo('project.json').file_size>100_000:raise ValueError('Metadati progetto troppo grandi.')
        doc=json.loads(z.read('project.json'))
        if doc.get('version')!=1 or not 1<=len(doc['objects'])<=MAX_OBJECTS:raise ValueError('Versione progetto non supportata.')
        settings=settings_type(**doc['settings']).validate();assets={};objects=[]
        for object_index,obj in enumerate(doc['objects']):
            obj=dict(obj);aid=obj.pop('asset');name=obj.pop('name');blockers=obj.pop('blockers',None)
            if not isinstance(aid,str) or not aid.startswith('models/') or not aid.endswith('.stl') or z.getinfo(aid).file_size>MAX_BYTES:raise ValueError('Modello del progetto non valido.')
            if aid not in assets:assets[aid]=stl_bytes(name,z.read(aid))
            if blockers is not None:
                if blockers!=f'blockers/{object_index}.bin' or z.getinfo(blockers).file_size%4 or z.getinfo(blockers).file_size>assets[aid].count*4:
                    raise ValueError('Superfici escluse del progetto non valide.')
                blocked=frozenset(map(int,np.frombuffer(z.read(blockers),dtype='<u4')))
            else:blocked=frozenset()
            objects.append(Placed(assets[aid],blocked=blocked,**obj))
        if sum(o.asset.count for o in objects)>MAX_TRIANGLES:raise ValueError('Piano troppo complesso.')
        # Unfinished/out-of-bounds projects remain editable; slicing validates again.
        return objects,settings

def _euler(matrix):
    """Inverse of Rz @ Ry @ Rx, including gimbal lock."""
    y=math.asin(float(np.clip(-matrix[2,0],-1,1)))
    if abs(math.cos(y))>1e-7:
        x=math.atan2(matrix[2,1],matrix[2,2]);z=math.atan2(matrix[1,0],matrix[0,0])
    else:x=0.;z=math.atan2(-matrix[0,1],matrix[1,1])
    return tuple(math.degrees(a) for a in (x,y,z))


def lay_face(obj,triangle_index):
    """Place a selected planar triangle against Z=0, if it is a support face."""
    t=obj.local[triangle_index].astype(np.float64)
    n=np.cross(t[1]-t[0],t[2]-t[0]);length=np.linalg.norm(n)
    if length<1e-9:raise ValueError('Faccia degenerata: selezionane un’altra.')
    a=n/length;b=np.array([0.,0.,-1.]);v=np.cross(a,b);c=float(np.clip(a@b,-1,1));sin=np.linalg.norm(v)
    if sin<1e-9:
        if c>0:m=np.eye(3)
        else:
            axis=np.cross(a,np.array([1.,0.,0.]) if abs(a[0])<.9 else np.array([0.,1.,0.]))
            axis/=np.linalg.norm(axis);m=2*np.outer(axis,axis)-np.eye(3)
    else:
        vx=np.array([[0,-v[2],v[1]],[v[2],0,-v[0]],[-v[1],v[0],0]])
        m=np.eye(3)+vx+vx@vx*((1-c)/(sin*sin))
    x,y,z=_euler(m@rotation_matrix(obj.rx,obj.ry,obj.rz))
    result=obj.move(rx=x,ry=y,rz=z)
    if np.max(np.abs(result.local[triangle_index,:,2]))>0.02:
        raise ValueError('La faccia scelta non può poggiare interamente sul piano. Seleziona un’altra faccia esterna.')
    return result


def fit_object(obj,settings):
    margin=margin_for(settings)
    w,h,z=obj.dimensions
    ratio=min(1.,(BED-2*margin)/w,(BED-2*margin)/h,(BED-settings.z_hop)/z)
    if ratio<=0:raise ValueError('Margini incompatibili con il volume.')
    return obj.move(x=75,y=75,scale=obj.scale*ratio*.99999 if ratio<1 else obj.scale)
