"""Qt orthographic mesh and actual G-code viewer.

CPU-backed renderer, no OpenGL context or GPU dependency. Depth sorting and
directional lighting use real mesh triangles; huge meshes use bounded sampling.
"""
from __future__ import annotations
import math
import numpy as np
from PySide6.QtCore import Qt,QPointF,QRectF,Signal
from PySide6.QtGui import QColor,QPainter,QPen,QBrush,QPolygonF,QLinearGradient,QPainterPath,QFont
from PySide6.QtWidgets import QWidget,QMenu
from .qt_theme import TEAL,AMBER,MUTED
from .toolpaths import COLORS

class Viewport(QWidget):
    selection=Signal(int)
    moved=Signal(int,float,float)
    face=Signal(int,int)
    imported=Signal(list)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setMinimumSize(320,270);self.setMouseTracking(True);self.setAcceptDrops(True)
        self.objects=[];self.selected=-1;self.preview=None;self.layer=0;self.mode='model';self.cumulative=True;self.show_travel=False
        self.yaw=-.73;self.pitch=.64;self.zoom=1.;self.pan=np.zeros(2);self.drag=None;self.drag_kind=None;self.editable=True;self.rendered=[];self.proj=None
        self.external_segments=[]
        self._geometry=None;self._geometry_key=None
    def set_objects(self,objects,selected=-1):
        self.objects=list(objects);self.selected=selected;self._geometry_key=None;self.update()
    def set_preview(self,preview):
        self.preview=preview;self.layer=0;self.update()
    def camera(self,top=False):
        self.yaw=0 if top else -.73;self.pitch=math.pi/2 if top else .64;self.zoom=1.;self.pan[:]=0;self.update()
    def fit(self):
        self.pan[:]=0;self.zoom=1.
        if self.objects:
            x0=min(o.box[0] for o in self.objects);x1=max(o.box[2] for o in self.objects)
            y0=min(o.box[1] for o in self.objects);y1=max(o.box[3] for o in self.objects)
            z=max(o.dimensions[2] for o in self.objects)
            self.zoom=min(3.4,max(1.,115/max(10,x1-x0,y1-y0,z)))
            matrix,_=self.camera_matrix()
            center=np.array([(x0+x1)/2-75,(y0+y1)/2-75,z/2])
            self.pan=-center@matrix*self.viewport_scale()
        self.update()
    def camera_matrix(self):
        cy,sy=math.cos(self.yaw),math.sin(self.yaw);cp,sp=math.cos(self.pitch),math.sin(self.pitch)
        return np.array([[cy,-sy*sp],[-sy,-cy*sp],[0,-cp]]),np.array([sy*cp,cy*cp,-sp])
    def viewport_scale(self):return max(.4,min((self.width()-95)/210,(self.height()-100)/170))*self.zoom
    def project(self,a):
        mat,depth=self.camera_matrix();a=np.asarray(a,dtype=np.float64)-np.array([75.,75.,0])
        return a@mat*self.viewport_scale()+np.array([self.width()/2,self.height()*.59])+self.pan,a@depth
    @staticmethod
    def poly(a):return QPolygonF([QPointF(float(x),float(y)) for x,y in a])
    def polygon(self,p,a,fill,pen=None):
        p.setBrush(QBrush(QColor(fill)));p.setPen(QPen(QColor(pen),1) if pen else Qt.NoPen);p.drawPolygon(self.poly(a))
    def path(self,p,points,color,width=1,style=Qt.SolidLine):
        p.setPen(QPen(QColor(color),width,style,Qt.RoundCap,Qt.RoundJoin));p.setBrush(Qt.NoBrush);p.drawPolyline(self.poly(points))
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing,True)
        grad=QLinearGradient(0,0,0,self.height());grad.setColorAt(0,QColor('#1b2a38'));grad.setColorAt(1,QColor('#0d151e'));p.fillRect(self.rect(),grad)
        corners=np.array([[0,0,0],[150,0,0],[150,150,0],[0,150,0]])
        plate,_=self.project(corners);lower,_=self.project(corners-np.array([0,0,3]))
        for i in range(4):self.polygon(p,[plate[i],plate[(i+1)%4],lower[(i+1)%4],lower[i]],'#202f3c','#364958')
        self.polygon(p,plate,'#263847','#6a8495')
        lines=[];major=[]
        for i in range(0,151,10):
            (major if i%50==0 else lines).extend([[[i,0,0],[i,150,0]],[[0,i,0],[150,i,0]]])
        for grid,color in ((lines,'#304655'),(major,'#4c6574')):
            coords,_=self.project(np.array(grid))
            for line in coords:self.path(p,line,color,.75)
        # XYZ build volume, unobtrusive.
        top=corners+np.array([0,0,150])
        tp,_=self.project(top)
        if self.pitch<1.53 and self.zoom<1.5:
            for i in (0,1,3):self.path(p,[plate[i],tp[i]],'#354b5b',.7,Qt.DashLine)
            self.path(p,[tp[1],tp[0],tp[3]],'#354b5b',.7,Qt.DashLine)
        self.rendered=[]
        if self.mode=='model':
            self.draw_models(p)
        elif self.mode=='paths':
            self.draw_paths(p)
        else:
            self.draw_external(p)
        p.setFont(QFont('Sans Serif',9))
        # Axis marker follows camera.
        o=np.array([42.,self.height()-45]);mat,_=self.camera_matrix()
        for v,name,color in ((np.array([1,0,0]),'X','#ef8284'),(np.array([0,1,0]),'Y','#6fdfad'),(np.array([0,0,1]),'Z','#77b6ed')):
            end=o+v@mat*26;self.path(p,[o,end],color,2.4);p.setPen(QColor(color));p.drawText(QPointF(*end+np.array([3,-3])),name)
        p.setPen(QColor('#9aafbd'));p.drawText(QRectF(16,12,self.width()-32,24),Qt.AlignRight|Qt.AlignVCenter,'150 × 150 × 150 mm')
        if self.mode=='model' and not self.objects:
            p.setFont(QFont('Sans Serif',12,QFont.DemiBold));p.setPen(QColor('#b9c9d6'))
            p.drawText(QRectF(12,26,self.width()-24,36),Qt.AlignCenter,'Trascina un modello sul piano')
            p.setFont(QFont('Sans Serif',10));p.setPen(QColor('#8399ac'));p.drawText(QRectF(12,62,self.width()-24,26),Qt.AlignCenter,'STL  ·  OBJ  ·  3MF')
        p.end()
    def geometry(self):
        key=tuple(id(o) for o in self.objects)
        cap=18000 if self.drag else 65000
        fullkey=(key,cap)
        if self._geometry_key==fullkey:return self._geometry
        total=sum(o.asset.count for o in self.objects)
        stride=max(1,math.ceil(total/cap));parts=[];ids=[];faces=[]
        for i,o in enumerate(self.objects):
            a=o.local[::stride]+np.array([o.x,o.y,0],dtype=np.float32);parts.append(a)
            ids.extend([i]*len(a));faces.extend(range(0,o.asset.count,stride))
        if not parts:return None
        a=np.concatenate(parts);n=np.cross(a[:,1]-a[:,0],a[:,2]-a[:,0]);den=np.linalg.norm(n,axis=1);den[den==0]=1;n=n/den[:,None]
        # Fixed directional lighting and ambient, smooth-looking solid faces.
        light=np.array([-.45,-.35,.82]);shade=np.clip(.52+.48*(n@light),.26,1.)
        self._geometry=(a,np.asarray(ids),np.asarray(faces),shade);self._geometry_key=fullkey
        return self._geometry
    def draw_models(self,p):
        data=self.geometry()
        if data is None:return
        a,ids,faces,shade=data;xy,depth=self.project(a)
        order=np.argsort(depth.mean(axis=1))[::-1]
        colors=[QColor('#79c5bb'),QColor('#74aac8'),QColor('#b6a2d8'),QColor('#8bc5a2')]
        # Shape silhouettes and face shading, not a wireframe.
        p.setPen(Qt.NoPen)
        for k in order:
            i=int(ids[k]);factor=float(shade[k]);base=QColor('#ffc271') if i==self.selected else colors[i%len(colors)]
            col=QColor(round(base.red()*factor),round(base.green()*factor),round(base.blue()*factor))
            polygon=self.poly(xy[k]);p.setBrush(col);p.drawPolygon(polygon)
            self.rendered.append((i,int(faces[k]),polygon))
        if self.selected in range(len(self.objects)):
            o=self.objects[self.selected];a,b,c,d=o.box
            box,_=self.project([[a,b,.1],[c,b,.1],[c,d,.1],[a,d,.1],[a,b,.1]])
            self.path(p,box,'#ffc271',1.8,Qt.DashLine)
    def draw_paths(self,p):
        if not self.preview or not self.preview.layers:return
        index=max(0,min(self.layer,len(self.preview.layers)-1))
        layers=self.preview.layers[:index+1] if self.cumulative else [self.preview.layers[index]]
        # Bound total draw work, preserving the selected (top) layer more densely.
        count=sum(sum(len(v)//4 for v in x.roles.values()) for x in layers)
        stride=max(1,math.ceil(count/40000))
        for layer in layers:
            current=layer is self.preview.layers[index]
            for role,arr in layer.roles.items():
                if role=='Viaggio' and not self.show_travel:continue
                values=np.frombuffer(arr,dtype=np.float32).reshape(-1,4)
                data=values[::max(1,math.ceil(len(values)/16000)) if current else stride]
                if not len(data):continue
                a=np.column_stack((data[:,:2],np.full(len(data),layer.z)));b=np.column_stack((data[:,2:],np.full(len(data),layer.z)))
                ap,_=self.project(a);bp,_=self.project(b);path=QPainterPath()
                for x,y in zip(ap,bp):path.moveTo(*x);path.lineTo(*y)
                col=QColor(COLORS.get(role,'#b3c0cc'));col.setAlpha(255 if current else 115)
                p.setPen(QPen(col,1.9 if current else 1.0,Qt.SolidLine,Qt.RoundCap));p.drawPath(path)
    def draw_external(self,p):
        if not self.external_segments:return
        a=np.asarray(self.external_segments)[::max(1,math.ceil(len(self.external_segments)/15000))]
        x,_=self.project(np.column_stack((a[:,:2],np.zeros(len(a)))));y,_=self.project(np.column_stack((a[:,2:],np.zeros(len(a)))))
        path=QPainterPath()
        for u,v in zip(x,y):path.moveTo(*u);path.lineTo(*v)
        p.setPen(QPen(QColor('#5ed8b2'),1.4));p.drawPath(path)
    def hit(self,position):
        for i,j,polygon in reversed(self.rendered):
            if polygon.containsPoint(position,Qt.OddEvenFill):return i,j
        return None
    def mousePressEvent(self,e):
        pos=e.position();self.drag=pos
        if e.button()==Qt.RightButton and self.mode=='model' and self.editable:
            hit=self.hit(pos)
            if hit:
                i,j=hit;self.selection.emit(i)
                menu=QMenu(self);action=menu.addAction('Appoggia questa faccia sul piano')
                if menu.exec(e.globalPosition().toPoint())==action:self.face.emit(i,j)
                self.drag=None;return
        if e.button()==Qt.MiddleButton or e.modifiers()&Qt.ShiftModifier:
            self.drag_kind='pan';return
        if e.button()!=Qt.LeftButton:return
        self.drag_kind='orbit'
        if self.mode=='model':
            hit=self.hit(pos)
            if hit:
                self.selection.emit(hit[0])
                if self.pitch>1.53 and abs(self.yaw)<.01 and self.editable:self.drag_kind='move'
    def mouseMoveEvent(self,e):
        if self.drag is None:return
        pos=e.position();dx=pos.x()-self.drag.x();dy=pos.y()-self.drag.y();self.drag=pos
        if self.drag_kind=='move' and self.selected in range(len(self.objects)) and self.editable:
            o=self.objects[self.selected];scale=self.viewport_scale();self.moved.emit(self.selected,o.x+dx/scale,o.y-dy/scale)
        elif self.drag_kind=='pan':self.pan+=np.array([dx,dy])
        elif self.drag_kind=='orbit':
            self.yaw+=dx*.009;self.pitch=max(.12,min(math.pi/2,self.pitch-dy*.009))
        self.update()
    def mouseReleaseEvent(self,e):
        self.drag=None;self.drag_kind=None;self.update()
    def wheelEvent(self,e):
        self.zoom=max(.25,min(8,self.zoom*(1.13 if e.angleDelta().y()>0 else 1/1.13)));self.update()
    def dragEnterEvent(self,e):
        if self.editable and e.mimeData().hasUrls() and all(u.isLocalFile() for u in e.mimeData().urls()):e.acceptProposedAction()
    def dropEvent(self,e):
        if self.editable:self.imported.emit([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]);e.acceptProposedAction()
