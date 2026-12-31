"""Portable native CPU rasterizer, compiled locally from the committed C source."""
from __future__ import annotations
import ctypes
import os
import subprocess
import tempfile
from pathlib import Path
import math
import numpy as np

ROOT=Path(__file__).resolve().parent.parent
SOURCE=ROOT/'native'/'raster.c'
BINARY=ROOT/'.build'/'heretic_renderer.so'

def build():
    BINARY.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(suffix='.so',dir=BINARY.parent);os.close(fd)
    try:
        subprocess.run([os.environ.get('CC','cc'),'-O3','-std=c11','-Wall','-Wextra','-shared','-fPIC',str(SOURCE),'-o',tmp,'-lm'],check=True,capture_output=True,text=True)
        os.replace(tmp,BINARY)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    return BINARY

def _ptr(arr):return arr.ctypes.data_as(ctypes.c_void_p)

_lib=None
def library():
    global _lib
    if _lib is None:
        if not BINARY.exists() or SOURCE.stat().st_mtime_ns>BINARY.stat().st_mtime_ns:build()
        dll=ctypes.CDLL(str(BINARY));i=ctypes.c_int;p=ctypes.c_void_p;f=ctypes.c_float
        dll.triangles.argtypes=[i,i,i,p,p,p,p,p,p];dll.triangles.restype=None
        dll.strokes.argtypes=[i,i,i,p,p,p,f,p,p];dll.strokes.restype=None
        dll.support_hits.argtypes=[i,p,i,f,i,f,p,p,p,p];dll.support_hits.restype=None
        _lib=dll
    return _lib

def packed(rgb):
    rgb=np.asarray(rgb,dtype=np.uint32)
    return np.ascontiguousarray(0xff000000|(rgb[...,0]<<16)|(rgb[...,1]<<8)|rgb[...,2],dtype=np.uint32)

class Frame:
    def __init__(self,width,height):
        self.w,self.h=max(1,int(width)),max(1,int(height))
        self.image=np.zeros((self.h,self.w),np.uint32)
        self.depth=np.full((self.h,self.w),np.inf,np.float32)
        self.pick=np.full((self.h,self.w),-1,np.int32)
    def triangles(self,vertices,colors,ids):
        a=np.ascontiguousarray(vertices,dtype=np.float32).reshape(-1,3,3)
        colors=np.ascontiguousarray(colors,dtype=np.uint32).reshape(-1);ids=np.ascontiguousarray(ids,dtype=np.int32).reshape(-1)
        if len(a)!=len(colors) or len(a)!=len(ids):raise ValueError('Dimensioni raster errate')
        if len(a):library().triangles(self.w,self.h,len(a),_ptr(a),_ptr(colors),_ptr(ids),_ptr(self.image),_ptr(self.depth),_ptr(self.pick))
    def strokes(self,vertices,colors,radii,scale):
        a=np.ascontiguousarray(vertices,dtype=np.float32).reshape(-1,2,3)
        colors=np.ascontiguousarray(colors,dtype=np.uint32).reshape(-1);radii=np.ascontiguousarray(radii,dtype=np.float32).reshape(-1)
        if len(a)!=len(colors) or len(a)!=len(radii) or not math.isfinite(scale) or scale<=0:raise ValueError('Dimensioni raster errate')
        if len(a):library().strokes(self.w,self.h,len(a),_ptr(a),_ptr(colors),_ptr(radii),scale,_ptr(self.image),_ptr(self.depth))

def normals(triangles):
    n=np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0])
    length=np.linalg.norm(n,axis=1);length[length<1e-12]=1
    return n/length[:,None]

def occluded_support_faces(obj,cancel=None):
    """Conservative candidate blockers for downward faces shielded from the bed.
    Require all interior probes (including near every vertex) to be at least
    0.8 mm above a lower surface of the same object. Four neighbouring depth
    samples must agree. Not a topology/printability or accessibility proof.
    """
    t=np.ascontiguousarray(obj.world(),np.float32)
    scale=4 # 0.25 mm cells
    dim=150*scale+2
    v=t.copy();v[:,:,:2]*=scale;v[:,:,:2]+=1
    frame=Frame(dim,dim)
    frame.triangles(v,np.zeros(len(v),np.uint32),np.arange(len(v),dtype=np.int32))
    candidates=np.flatnonzero((normals(t)[:,2]<-.05)&(t[:,:,2].min(axis=1)>.8))
    # Sample a triangular lattice near the corners and across the full face.
    probes=np.array([(a/6,b/6,1-(a+b)/6) for a in range(1,5) for b in range(1,6-a)],np.float32)
    probes=np.vstack((probes,[[.9,.05,.05],[.05,.9,.05],[.05,.05,.9]]))
    blocked=[]
    for start in range(0,len(candidates),8192):
        if cancel and cancel.is_set():raise ValueError('Slicing annullato.')
        ids=candidates[start:start+8192]
        xyz=np.einsum('pi,tij->tpj',probes,t[ids])
        pix=xyz[:,:,:2]*scale+.5
        ij=np.floor(pix).astype(np.int32)
        inside=np.all((ij>=0)&(ij<dim-1),axis=(1,2))
        xx=np.clip(ij[:,:,0],0,dim-2);yy=np.clip(ij[:,:,1],0,dim-2)
        depth=np.maximum.reduce([frame.depth[yy,xx],frame.depth[yy+1,xx],frame.depth[yy,xx+1],frame.depth[yy+1,xx+1]])
        # This is deliberately labelled a sampled heuristic, not a cavity proof.
        good=inside&np.all(depth<xyz[:,:,2]-.8,axis=1)
        blocked.extend(map(int,ids[good]))
    return frozenset(blocked)


def support_columns(objects,angle=45,spacing=2.5,gap=.2,only_bed=False):
    """Sample vertical free-space intervals under downward overhangs.
    Approximation only; not generated supports. Assumes watertight oriented mesh.
    """
    step=max(1.5,min(5.,float(spacing)));grid=math.ceil(150/step);step=150/grid;limit=32
    heights=np.zeros((grid,grid,limit),np.float32);flags=np.zeros_like(heights,dtype=np.int8);counts=np.zeros((grid,grid),np.uint8)
    threshold=math.cos(math.radians(angle or 45))
    for obj in objects:
        tri=np.ascontiguousarray(obj.world(),np.float32)
        blocked=np.zeros(len(tri),np.uint8)
        if obj.blocked:blocked[list(obj.blocked)]=1
        library().support_hits(len(tri),_ptr(tri),grid,step,limit,threshold,_ptr(heights),_ptr(flags),_ptr(counts),_ptr(blocked))
    out=[]
    for y,x in zip(*np.where((counts>0)&(counts<=limit))):
        k=int(counts[y,x]);z=heights[y,x,:k];f=flags[y,x,:k];order=np.argsort(z);base=0.;open_space=True;cell=[]
        for i in order:
            h,flag=float(z[i]),int(f[i])
            if flag<0:
                if not open_space:
                    cell=[];break
                if flag==-2 and h-base>gap+.3 and (not only_bed or base<.001):
                    cell.append(((x+.5)*step,(y+.5)*step,max(0,base+(.15 if base>0 else 0)),h-gap,min(step*.45,1.0)))
                open_space=False
            else:
                if open_space:
                    cell=[];break
                base=h;open_space=True
        if open_space:out.extend(cell)
    return np.asarray(out,dtype=np.float32).reshape(-1,5)

def column_mesh(columns):
    if not len(columns):return np.empty((0,3,3),np.float32)
    x,y,z0,z1,w=columns.T;w=w/2
    v=np.stack([np.column_stack((x+dx*w,y+dy*w,z)) for z in (z0,z1) for dx,dy in ((-1,-1),(1,-1),(1,1),(-1,1))],axis=1)
    f=np.array([[0,2,1],[0,3,2],[4,5,6],[4,6,7],[0,1,5],[0,5,4],[1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7]])
    return np.ascontiguousarray(v[:,f].reshape(-1,3,3),np.float32)

if __name__=='__main__':
    print(build())
