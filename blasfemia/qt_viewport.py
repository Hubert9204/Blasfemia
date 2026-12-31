"""Heretic 3D: native CPU depth buffer, opaque mesh and G-code preview."""
from __future__ import annotations
import math
import threading
import numpy as np
from PySide6.QtCore import Qt,QPointF,QRectF,Signal,QTimer
from PySide6.QtGui import QColor,QPainter,QPen,QBrush,QPolygonF,QLinearGradient,QPainterPath,QFont,QImage
from PySide6.QtWidgets import QWidget,QMenu
from .raster import Frame,packed,normals,support_columns,column_mesh
from .toolpaths import COLORS

class Viewport(QWidget):
    selection=Signal(int)
    moved=Signal(int,float,float)
    transformed=Signal(int,object)
    gesture_started=Signal()
    gesture_finished=Signal()
    face=Signal(int,int)
    imported=Signal(list)
    support_ready=Signal(object,object)
    support_painted=Signal(int,object,bool)
    support_status=Signal(str)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setMinimumSize(320,270);self.setMouseTracking(True);self.setAcceptDrops(True);self.setFocusPolicy(Qt.StrongFocus)
        self.objects=[];self.selected=-1;self.preview=None;self.layer=0;self.mode='model';self.cumulative=True;self.show_travel=False
        self.yaw=-.73;self.pitch=.68;self.zoom=1.;self.pan=np.zeros(2);self.drag=None;self.drag_kind=None;self.editable=True;self.tool='move';self.drag_axis=None
        self.external_segments=[];self.line_width=.45;self.hidden_roles=set()
        self._geometry=None;self._geometry_key=None;self._path_key=None;self._path_data=None;self._frame=None;self._factor=1;self._offsets=[];self._gizmos={}
        self.analysis_mode='solid';self.support_angle=40;self.support_spacing=3.5;self.support_gap=.25;self.only_bed=True;self.support_enabled=False
        self.paint_radius=18;self.paint_erase=False;self._paint_object=-1;self._paint_faces=set();self.show_support_model=True;self._cursor=None
        self._support_key=None;self._support_mesh=None;self._support_pending=False;self._support_running=False;self._support_count=0
        self.support_timer=QTimer(self);self.support_timer.setSingleShot(True);self.support_timer.timeout.connect(self.calculate_support);self.support_ready.connect(self.receive_support)
    def set_objects(self,objects,selected=-1):
        key=tuple(id(o) for o in objects)
        if key!=self._geometry_key:
            self._geometry_key=None;self._support_key=None;self._support_mesh=None
        self.objects=list(objects);self.selected=selected;self.schedule_support();self.update()
    def set_preview(self,preview):
        self.preview=preview;self.layer=0;self._path_key=None;self._path_data=None;self.update()
    def set_tool(self,tool):
        self.tool=tool
        if tool!='block' and self.pitch<.18:self.pitch=.18
        self.update()
    def set_analysis(self,mode):
        self.analysis_mode=mode;self.schedule_support();self.update()
    def support_options(self,settings):
        old=(self.support_angle,self.support_spacing,self.support_gap,self.only_bed,self.support_enabled)
        new=(settings.support_threshold or 45,settings.support_spacing,settings.support_gap,settings.support_buildplate_only,settings.support)
        if old!=new:
            self.support_angle,self.support_spacing,self.support_gap,self.only_bed,self.support_enabled=new;self._support_key=None;self._support_mesh=None;self.schedule_support();self.update()
        self.line_width=settings.extrusion_width
    def support_key(self):
        return (tuple(id(o) for o in self.objects),self.support_angle,self.support_spacing,self.support_gap,self.only_bed)
    def schedule_support(self):
        if self.analysis_mode=='solid' or not self.objects:
            self.support_timer.stop();self.support_status.emit('');return
        if self.analysis_mode=='overhang':
            self.support_timer.stop();self.support_status.emit(f'Sbalzi evidenziati in rosso · soglia {self.support_angle}°');return
        if self._support_key==self.support_key():return
        self.support_status.emit('Calcolo supporti stimati…')
        if not self.drag:self.support_timer.start(180)
    def calculate_support(self):
        if self.analysis_mode!='support' or not self.objects or self.drag:return
        if self._support_running:self._support_pending=True;return
        key=self.support_key();objs=tuple(self.objects);angle,spacing,gap,only=key[1:]
        self._support_running=True
        def compute():
            try:
                cols=support_columns(objs,angle,spacing,gap,only);result=(column_mesh(cols),len(cols))
            except Exception as exc:result=exc
            try:self.support_ready.emit(key,result)
            except RuntimeError:pass
        threading.Thread(target=compute,daemon=True).start()
    def receive_support(self,key,result):
        self._support_running=False
        if key==self.support_key() and self.analysis_mode=='support':
            if isinstance(result,Exception):self.support_status.emit('Stima supporti non disponibile: '+str(result))
            else:
                self._support_mesh,self._support_count=result;self._support_key=key
                mode='dal piano' if self.only_bed else 'ovunque'
                if not self.support_enabled:mode+=' (ipotetici, disattivati)'
                self.support_status.emit(f'Zone candidate · {mode} · {self._support_count} celle stimate; i supporti reali possono essere diversi')
                self.update()
        if self._support_pending:self._support_pending=False;self.schedule_support()
    def camera(self,top=False):
        self.yaw=0 if top else -.73;self.pitch=math.pi/2 if top else .68;self.zoom=1.;self.pan[:]=0;self.update()
    def orient(self,yaw,pitch):
        self.yaw=yaw;self.pitch=pitch;self.pan[:]=0;self.update()
    def fit(self):
        self.pan[:]=0;self.zoom=1.
        if self.objects:
            x0=min(o.box[0] for o in self.objects);x1=max(o.box[2] for o in self.objects)
            y0=min(o.box[1] for o in self.objects);y1=max(o.box[3] for o in self.objects);z=max(o.dimensions[2] for o in self.objects)
            self.zoom=min(8,max(.35,115/max(10,x1-x0,y1-y0,z)))
            mat,_=self.camera_matrix();center=np.array([(x0+x1)/2-75,(y0+y1)/2-75,z/2]);self.pan=-center@mat*self.viewport_scale()+np.array([0,-self.height()*.09])
        self.update()
    def camera_matrix(self):
        cy,sy=math.cos(self.yaw),math.sin(self.yaw);cp,sp=math.cos(self.pitch),math.sin(self.pitch)
        return np.array([[cy,-sy*sp],[-sy,-cy*sp],[0,-cp]]),np.array([sy*cp,cy*cp,-sp])
    def viewport_scale(self):
        if self.pitch>1.53:return max(.4,min((self.width()-65)/160,(self.height()-65)/160))*self.zoom
        return max(.4,min((self.width()-80)/210,(self.height()-80)/170))*self.zoom
    def origin(self):return np.array([self.width()/2,self.height()*(.5 if self.pitch>1.53 else .61)])+self.pan
    def project(self,a):
        mat,depth=self.camera_matrix();a=np.asarray(a,dtype=np.float64)-np.array([75.,75.,0])
        return a@mat*self.viewport_scale()+self.origin(),a@depth
    def project3(self,a,factor):
        mat,depth=self.camera_matrix();scale=self.viewport_scale()*factor
        matrix=np.ascontiguousarray(np.column_stack((mat*scale,depth)),np.float32)
        coords=np.asarray(a,dtype=np.float32)@matrix
        offset=np.array([*self.origin()*factor,0],np.float32)-np.array([75,75,0],np.float32)@matrix
        coords+=offset
        return coords
    @staticmethod
    def poly(a):return QPolygonF([QPointF(float(x),float(y)) for x,y in a])
    def polygon(self,p,a,fill,pen=None):
        p.setBrush(QBrush(QColor(fill)));p.setPen(QPen(QColor(pen),1) if pen else Qt.NoPen);p.drawPolygon(self.poly(a))
    def path(self,p,points,color,width=1,style=Qt.SolidLine):
        p.setPen(QPen(QColor(color),width,style,Qt.RoundCap,Qt.RoundJoin));p.setBrush(Qt.NoBrush);p.drawPolyline(self.poly(points))
    def paintEvent(self,event):
        p=QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing,True)
            grad=QLinearGradient(0,0,0,self.height());grad.setColorAt(0,QColor('#223240'));grad.setColorAt(1,QColor('#111b25'));p.fillRect(self.rect(),grad)
            corners=np.array([[0,0,0],[150,0,0],[150,150,0],[0,150,0]])
            plate,_=self.project(corners);lower,_=self.project(corners-np.array([0,0,3]))
            for i in range(4):self.polygon(p,[plate[i],plate[(i+1)%4],lower[(i+1)%4],lower[i]],'#202f3c','#364958')
            self.polygon(p,plate,'#293a48','#7d94a4')
            for i in range(0,151,10):
                coords,_=self.project([[[i,0,0],[i,150,0]],[[0,i,0],[150,i,0]]])
                for line in coords:self.path(p,line,'#536c7d' if i%50==0 else '#3a5060',.85)
            if self.mode=='model':
                self.draw_selection(p);self.draw_models(p);self.draw_gizmo(p)
                if self.tool=='block' and self.editable and self._cursor is not None:
                    p.setPen(QPen(QColor('#dba4ff' if not self.paint_erase else '#e5edf5'),1.8));p.setBrush(Qt.NoBrush);p.drawEllipse(self._cursor,self.paint_radius,self.paint_radius)
            elif self.mode=='paths':self.draw_paths(p)
            elif self.mode=='support_paths':self.draw_support_paths(p)
            else:self.draw_external(p)
            p.setFont(QFont('Sans Serif',9));o=np.array([42.,self.height()-45]);mat,_=self.camera_matrix()
            for v,name,color in ((np.array([1,0,0]),'X','#ef8284'),(np.array([0,1,0]),'Y','#6fdfad'),(np.array([0,0,1]),'Z','#77b6ed')):
                end=o+v@mat*26;self.path(p,[o,end],color,2.4);p.setPen(QColor(color));p.drawText(QPointF(*(end+np.array([3,-3]))),name)
            p.setPen(QColor('#c0d0dc'));p.drawText(QRectF(16,12,self.width()-32,24),Qt.AlignRight|Qt.AlignVCenter,'Tronxy X1  ·  150 × 150 × 150 mm')
            if self.mode=='model' and not self.objects:
                p.setFont(QFont('Sans Serif',12,QFont.DemiBold));p.setPen(QColor('#c1d0dd'));p.drawText(QRectF(12,26,self.width()-24,36),Qt.AlignCenter,'Trascina un modello sul piano')
                p.setFont(QFont('Sans Serif',10));p.setPen(QColor('#93a9bb'));p.drawText(QRectF(12,62,self.width()-24,26),Qt.AlignCenter,'STL  ·  OBJ  ·  3MF')
        except Exception as exc:
            self._frame=None;p.setPen(QColor('#f6a0a0'));p.drawText(QRectF(20,35,self.width()-40,60),Qt.TextWordWrap,'Anteprima non disponibile: '+str(exc))
        finally:p.end()
    def geometry(self):
        key=tuple(id(o) for o in self.objects)
        if self._geometry_key==key:return self._geometry
        if not self.objects:self._geometry=None;self._geometry_key=key;return None
        a=np.concatenate([o.world() for o in self.objects]);n=normals(a)
        self._offsets=np.cumsum([0]+[o.asset.count for o in self.objects]).tolist()
        ids=np.repeat(np.arange(len(self.objects)),np.diff(self._offsets))
        self._geometry=(a,n,ids);self._geometry_key=key;return self._geometry
    def shade(self,n,colors):
        mat,d=self.camera_matrix();light=-d*.77-mat[:,0]*.45-mat[:,1]*.4;light/=np.linalg.norm(light)
        view=-d
        intensity=.44+.48*np.maximum(0,n@light)+.16*np.maximum(0,n@view)
        return packed(np.clip(colors*intensity[:,None],0,255).astype(np.uint8))
    def frame(self):
        # Supersample static views. All triangles remain present even while dragging.
        factor=1.0 if self.drag is not None else min(1.6,max(1.,self.devicePixelRatioF()))
        if factor==1.0 and self.drag is None:factor=1.5
        self._factor=factor;return Frame(math.ceil(self.width()*factor),math.ceil(self.height()*factor))
    def blit(self,p,frame):
        self._frame=frame
        image=QImage(frame.image.data,frame.w,frame.h,frame.w*4,QImage.Format_ARGB32)
        p.setRenderHint(QPainter.SmoothPixmapTransform,True);p.drawImage(QRectF(self.rect()),image)
    def model_frame(self,analysis=True):
        data=self.geometry()
        if data is None:return None
        a,n,ids=data;frame=self.frame();palette=np.array([[109,187,190],[126,165,222],[185,160,222],[147,196,156]],np.float32)
        color=palette[ids%len(palette)];color[ids==self.selected]=[242,174,88]
        if analysis and self.analysis_mode!='solid':
            overhang=(n[:,2]<-math.cos(math.radians(self.support_angle))+.00001)&(a[:,:,2].mean(axis=1)>.25)
            color[overhang]=[242,84,86]
        if analysis and (self.tool=='block' or self.analysis_mode!='solid'):
            for i,o in enumerate(self.objects):
                marked=o.blocked
                if i==self._paint_object and self.drag_kind=='paint':
                    marked=marked.difference(self._paint_faces) if self.paint_erase else marked.union(self._paint_faces)
                if marked:color[np.asarray(tuple(marked),dtype=np.int64)+self._offsets[i]]=[198,120,246]
        frame.triangles(self.project3(a,self._factor),self.shade(n,color),np.arange(len(a),dtype=np.int32))
        if analysis and self.tool!='block' and self.analysis_mode=='support' and self._support_mesh is not None and len(self._support_mesh):
            s=self._support_mesh;frame.triangles(self.project3(s,self._factor),self.shade(normals(s),np.tile([104,221,158],(len(s),1))),np.full(len(s),-1,np.int32))
        return frame
    def draw_models(self,p):
        frame=self.model_frame()
        if frame is None:self._frame=None;return
        self.blit(p,frame)
    def draw_selection(self,p):
        if self.selected not in range(len(self.objects)):return
        o=self.objects[self.selected];a,b,c,d=o.box
        box,_=self.project([[a,b,.1],[c,b,.1],[c,d,.1],[a,d,.1],[a,b,.1]])
        self.path(p,box,'#f8bb70',2,Qt.DashLine)
    def draw_gizmo(self,p):
        self._gizmos={}
        if not self.editable or self.tool!='move' or self.selected not in range(len(self.objects)):return
        o=self.objects[self.selected];base,_=self.project([[o.x,o.y,0]])
        # Put the translation handles at the selected object's center on the
        # plate; the axes are overlay controls, not mesh surfaces.
        base=base[0];mat,_=self.camera_matrix()
        for i,name,color in ((0,'X','#ff828b'),(1,'Y','#75dfaf')):
            direction=mat[i];length=np.linalg.norm(direction)
            if length<.08:continue
            u=direction/length;end=base+u*52;perp=np.array([-u[1],u[0]])
            self.path(p,[base,end],color,3.8);self.polygon(p,[end,end-u*12+perp*5,end-u*12-perp*5],color)
            p.setPen(QColor(color));p.drawText(QPointF(*(end+u*9)),name);self._gizmos[name]=(base,end)
        p.setBrush(QColor('#f7d8a2'));p.setPen(QPen(QColor('#574627'),1));p.drawEllipse(QPointF(*base),5,5)
    def path_data(self):
        if not self.preview or not self.preview.layers:return None
        i=max(0,min(self.layer,len(self.preview.layers)-1))
        key=(id(self.preview),i,self.cumulative,self.show_travel,tuple(sorted(self.hidden_roles)),self.line_width,self.mode)
        if self._path_key==key:return self._path_data
        parts=[];colors=[];widths=[]
        for layer in (self.preview.layers[:i+1] if self.cumulative else [self.preview.layers[i]]):
            current=layer is self.preview.layers[i]
            for role,arr in layer.roles.items():
                if self.mode=='support_paths':
                    if role!='Supporti':continue
                elif role in self.hidden_roles or (role=='Viaggio' and not self.show_travel):continue
                a=np.frombuffer(arr,dtype=np.float32).reshape(-1,4);n=len(a)
                if not n:continue
                v=np.empty((n,2,3),np.float32);v[:,0,:2]=a[:,:2];v[:,1,:2]=a[:,2:];v[:,:,2]=layer.z
                c=QColor(COLORS.get(role,'#aab4bf'));rgb=np.array([c.red(),c.green(),c.blue()],np.float32)
                if not current:rgb*=.89
                parts.append(v);colors.append(np.full(n,packed(rgb.astype(np.uint8)),np.uint32));widths.append(np.full(n,.11 if role=='Viaggio' else self.line_width,np.float32))
        self._path_data=(np.concatenate(parts),np.concatenate(colors),np.concatenate(widths)) if parts else None;self._path_key=key
        return self._path_data
    def draw_paths(self,p):
        data=self.path_data()
        if data is None:self._frame=None;return
        v,colors,width=data;frame=self.frame();scale=self.viewport_scale()*self._factor
        frame.strokes(self.project3(v,self._factor),colors,np.maximum(.7,width*scale*.5),scale);self.blit(p,frame)
    def draw_support_paths(self,p):
        frame=self.model_frame(False) if self.show_support_model else None
        if frame is None:frame=self.frame()
        data=self.path_data()
        if data is not None:
            v,colors,width=data;scale=self.viewport_scale()*self._factor
            frame.strokes(self.project3(v,self._factor),colors,np.maximum(.7,width*scale*.5),scale)
        self.blit(p,frame)
    def draw_external(self,p):
        if not self.external_segments:return
        a=np.asarray(self.external_segments,np.float32);v=np.zeros((len(a),2,3),np.float32);v[:,0,:2]=a[:,:2];v[:,1,:2]=a[:,2:]
        frame=self.frame();scale=self.viewport_scale()*self._factor;frame.strokes(self.project3(v,self._factor),np.full(len(v),0xff5ed8b2,np.uint32),np.full(len(v),max(.65,.225*scale),np.float32),scale);self.blit(p,frame)
    def hit(self,position):
        if self._frame is None or self.mode!='model':return None
        x,y=int(position.x()*self._factor),int(position.y()*self._factor);frame=self._frame
        if not(0<=x<frame.w and 0<=y<frame.h):return None
        k=int(frame.pick[y,x])
        if k<0:return None
        i=int(np.searchsorted(self._offsets,k,side='right')-1)
        return (i,k-self._offsets[i]) if 0<=i<len(self.objects) else None
    def gizmo_at(self,pos):
        v=np.array([pos.x(),pos.y()])
        for name,(a,b) in self._gizmos.items():
            d=b-a;t=np.clip((v-a)@d/(d@d),0,1)
            if t>.2 and np.linalg.norm(v-a-d*t)<9:return name
        return None
    def paint_at(self,pos):
        if self._frame is None or self._paint_object not in range(len(self.objects)):return
        f=self._factor;r=max(1,int(self.paint_radius*f));x=int(pos.x()*f);y=int(pos.y()*f);frame=self._frame
        x0=max(0,x-r);x1=min(frame.w,x+r+1);y0=max(0,y-r);y1=min(frame.h,y+r+1)
        if x1<=x0 or y1<=y0:return
        yy,xx=np.ogrid[y0:y1,x0:x1]
        ids=np.unique(frame.pick[y0:y1,x0:x1][(xx-x)**2+(yy-y)**2<=r*r])
        lo,hi=self._offsets[self._paint_object:self._paint_object+2]
        self._paint_faces.update(map(int,ids[(ids>=lo)&(ids<hi)]-lo))
    def mousePressEvent(self,e):
        pos=e.position();self._cursor=pos;self.setFocus();self.drag=pos;self.drag_kind=None;self.drag_axis=None
        if e.button()==Qt.RightButton and self.mode=='model' and self.editable and self.tool=='block':self.drag_kind='orbit';return
        if e.button()==Qt.RightButton and self.mode=='model' and self.editable:
            hit=self.hit(pos)
            if hit:
                i,j=hit;self.selection.emit(i)
                menu=QMenu(self);action=menu.addAction('Appoggia questa faccia sul piano')
                if menu.exec(e.globalPosition().toPoint())==action:self.face.emit(i,j)
            self.drag=None;return
        if e.button()==Qt.MiddleButton or e.modifiers()&Qt.ShiftModifier:
            self.drag_kind='pan';return
        if e.button()!=Qt.LeftButton:self.drag=None;return
        self.drag_kind='orbit'
        if self.mode=='model' and self.editable:
            self.drag_axis=self.gizmo_at(pos) if self.tool=='move' else None
            hit=self.hit(pos)
            if self.drag_axis and self.selected in range(len(self.objects)):self.drag_kind='move'
            elif hit:
                self.selection.emit(hit[0]);self.drag_kind=self.tool
                if self.tool=='block':
                    self.drag_kind='paint';self._paint_object=hit[0];self._paint_faces=set();self.paint_at(pos);self.update()
            if self.drag_kind in ('move','rotate','scale'):self.gesture_started.emit()
    def mouseMoveEvent(self,e):
        pos=e.position();self._cursor=pos
        if self.drag is None:
            if self.tool=='block':self.update()
            return
        dx=pos.x()-self.drag.x();dy=pos.y()-self.drag.y();self.drag=pos
        if self.drag_kind=='paint':
            steps=max(1,math.ceil(math.hypot(dx,dy)/max(1,self.paint_radius/2)))
            for i in range(steps+1):self.paint_at(QPointF(pos.x()-dx*i/steps,pos.y()-dy*i/steps))
            self.update();return
        if self.drag_kind in ('move','rotate','scale') and self.selected in range(len(self.objects)) and self.editable:
            o=self.objects[self.selected]
            if self.drag_kind=='move':
                mat,_=self.camera_matrix();v=np.array([dx,dy])/self.viewport_scale()
                if self.drag_axis:
                    index=0 if self.drag_axis=='X' else 1;d=mat[index];delta=np.zeros(2);delta[index]=v@d/max(.01,d@d)
                else:delta=v@np.linalg.pinv(mat[:2])
                self.moved.emit(self.selected,o.x+delta[0],o.y+delta[1])
            elif self.drag_kind=='rotate':self.transformed.emit(self.selected,{'rz':(o.rz+dx*.6)%360})
            else:self.transformed.emit(self.selected,{'scale':max(.1,min(500,o.scale*math.exp(np.clip(-dy*.009,-2,2))))})
        elif self.drag_kind=='pan':self.pan+=np.array([dx,dy])
        elif self.drag_kind=='orbit':
            self.yaw+=dx*.009;self.pitch=max(-math.pi/2 if self.tool=='block' or self.mode=='support_paths' else .18,min(math.pi/2,self.pitch-dy*.009))
        self.update()
    def mouseReleaseEvent(self,e):
        if self.drag_kind=='paint':
            if self._paint_faces:self.support_painted.emit(self._paint_object,tuple(self._paint_faces),self.paint_erase)
            self._paint_faces=set();self._paint_object=-1
        if self.drag_kind in ('move','rotate','scale'):self.gesture_finished.emit()
        self.drag=None;self.drag_kind=None;self.drag_axis=None;self.schedule_support();self.update()
    def leaveEvent(self,e):
        self._cursor=None;self.update();super().leaveEvent(e)
    def keyPressEvent(self,e):
        delta={Qt.Key_Left:(-1,0),Qt.Key_Right:(1,0),Qt.Key_Up:(0,1),Qt.Key_Down:(0,-1)}.get(e.key())
        if delta and self.mode=='model' and self.editable and self.selected in range(len(self.objects)):
            o=self.objects[self.selected];step=5 if e.modifiers()&Qt.ShiftModifier else 1;self.gesture_started.emit();self.moved.emit(self.selected,o.x+step*delta[0],o.y+step*delta[1]);self.gesture_finished.emit();e.accept();return
        super().keyPressEvent(e)
    def wheelEvent(self,e):
        self.zoom=max(.25,min(8,self.zoom*(1.13 if e.angleDelta().y()>0 else 1/1.13)));self.update()
    def dragEnterEvent(self,e):
        if self.editable and e.mimeData().hasUrls() and all(u.isLocalFile() for u in e.mimeData().urls()):e.acceptProposedAction()
    def dropEvent(self,e):
        if self.editable:self.imported.emit([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]);e.acceptProposedAction()
