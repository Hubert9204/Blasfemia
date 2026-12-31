"""Bounded orientation comparison. Geometry only shortlists; real G-code ranks.
No orientation is applied automatically, and the original model is unchanged.
"""
from dataclasses import dataclass
import numpy as np
from .raster import support_columns
from .scene import lay_face,rotation_matrix,validate_scene
from .slicer import slice_scene

@dataclass
class Trial:
    label:str
    placed:object
    contact:float
    result:object
    def close(self):self.result.close()

def contact_area(obj):
    t=obj.local
    n=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
    bottom=(t[:,:,2].max(axis=1)<=.05)&(n[:,2]<0)
    return float(np.linalg.norm(n[bottom],axis=1).sum()/2)

def orientation_candidates(obj,settings,cancel):
    """Try large exterior faces and orthogonal turns; shortlist two feasible
    stable alternatives with the approximate support volume, never automatically
    change scale or assume a face is printable.
    """
    validate_scene([obj],settings)
    t=obj.local
    vectors=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
    a=np.linalg.norm(vectors,axis=1);valid=a>1e-8
    # Group near coplanar directions; area rather than triangle count avoids
    # favouring dense tessellation. Exact face-to-plane validation follows.
    indices=np.flatnonzero(valid)
    n=vectors[valid]/a[valid,None]
    groups=np.rint(n*16).astype(np.int16)
    _,inverse=np.unique(groups,axis=0,return_inverse=True)
    inverse=inverse.reshape(-1)
    weights=np.bincount(inverse,weights=a[valid])
    # Choose the largest triangle in each prominent direction.
    top=np.argsort(weights)[-8:][::-1]
    faces=[]
    for group in top:
        members=indices[inverse==group]
        if len(members):faces.append(int(members[np.argmax(a[members])]))
    del vectors,a,n,groups,inverse,indices,t
    def candidates():
        for i in faces:
            try:yield lay_face(obj,i)
            except ValueError:pass
        for axis in ('rx','ry'):
            for delta in (90,-90,180):
                yield obj.move(**{axis:getattr(obj,axis)+delta})
    def key(o):return tuple(np.round(rotation_matrix(o.rx,o.ry,o.rz)[2],3))
    visited={key(obj)}
    choices=[]
    for candidate in candidates():
        if cancel.is_set():raise ValueError('Confronto annullato.')
        k=key(candidate)
        if k in visited:continue
        visited.add(k)
        try:validate_scene([candidate],settings)
        except ValueError:
            candidate=candidate.move(x=75,y=75)
            try:validate_scene([candidate],settings)
            except ValueError:continue
        w,h,z=candidate.dimensions
        contact=contact_area(candidate)
        # Exclude point/rim-only poses from recommendations. This is a geometric
        # heuristic, not a proof of adhesion, material strength or stability.
        if contact<max(2.,.025*w*h):continue
        cols=support_columns([candidate],settings.support_threshold or 45,4.,settings.support_gap,settings.support_buildplate_only)
        volume=float((cols[:,3]-cols[:,2]).sum())*16 if len(cols) else 0.
        score=(volume, -contact, z)
        choices.append((score,candidate,contact))
        choices.sort(key=lambda c:c[0]);choices=choices[:2]
    return [('Attuale',obj,contact_area(obj))]+[(f'Alternativa {i}',c,contact) for i,(_,c,contact) in enumerate(choices,1)]

def compare_orientations(obj,settings,cancel,engine=None):
    if not settings.support:raise ValueError('Attiva la generazione dei supporti prima del confronto.')
    trials=[];errors=[]
    try:
        for label,placed,contact in orientation_candidates(obj,settings,cancel):
            if cancel.is_set():raise ValueError('Confronto annullato.')
            try:r=slice_scene([placed],settings,cancel,engine)
            except Exception as exc:
                if cancel.is_set():raise ValueError('Confronto annullato.')
                errors.append(f'{label}: {exc}');continue
            trials.append(Trial(label,placed,contact,r))
        if cancel.is_set():raise ValueError('Confronto annullato.')
        if not trials:raise ValueError('Nessun orientamento ha prodotto G-code valido. '+('; '.join(errors))[:500])
        return trials,errors
    except BaseException:
        for trial in trials:trial.close()
        raise
