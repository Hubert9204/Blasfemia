"""Desktop printer dashboard; device actions are delegated to MainWindow."""
from collections import deque
from PySide6.QtCore import Qt,QRectF,QPointF
from PySide6.QtGui import QPainter,QColor,QPen,QPainterPath,QFont
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QCheckBox,QComboBox,QSpinBox,QPlainTextEdit,QLineEdit,QProgressBar,QScrollArea)
from .qt_theme import panel,row,label,btn,divider,TEAL,AMBER
from .qt_viewport import Viewport
from .core import TEMP_LIMIT,ALLOWED_CONSOLE

class TemperaturePlot(QWidget):
    def __init__(self):
        super().__init__();self.history=deque(maxlen=150);self.setMinimumHeight(130)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);p.fillRect(self.rect(),QColor('#111a24'))
        r=QRectF(39,10,max(1,self.width()-49),max(1,self.height()-30))
        p.setFont(QFont('Sans Serif',8))
        for t in (0,50,100,150,200):
            y=r.bottom()-t/240*r.height();p.setPen(QColor('#344455'));p.drawLine(QPointF(r.left(),y),QPointF(r.right(),y));p.setPen(QColor('#a1b3c5'));p.drawText(QRectF(1,y-8,34,16),Qt.AlignRight|Qt.AlignVCenter,str(t))
        for col,color in ((1,AMBER),(0,TEAL)):
            path=QPainterPath()
            for i,rec in enumerate(self.history):
                pt=QPointF(r.left()+i*r.width()/149,r.bottom()-max(0,min(240,rec[col]))/240*r.height())
                if i:path.lineTo(pt)
                else:path.moveTo(pt)
            p.setPen(QPen(QColor(color),2));p.drawPath(path)
        if not self.history:
            p.setPen(QColor('#9aabbd'));p.drawText(r,Qt.AlignCenter,'In attesa della stampante')
        p.end()

class Monitor(QWidget):
    def __init__(self,app):
        super().__init__();self.app=app;self.buttons={}
        outer=QVBoxLayout(self);outer.setContentsMargins(12,10,12,10);outer.setSpacing(10)
        body=QHBoxLayout();body.setSpacing(12);outer.addLayout(body,1)
        left,ll=panel();body.addWidget(left,5)
        h=row();h.addWidget(label('Lavoro di stampa','heading'));h.addStretch(1);h.addWidget(self.button('Apri G-code','open',app.open_job,'compact'));ll.addLayout(h)
        self.filename=label('Nessun G-code caricato','title',True);ll.addWidget(self.filename)
        self.details=label('Prepara un modello oppure apri un file G-code.','muted',True);ll.addWidget(self.details)
        self.viewport=Viewport();self.viewport.editable=False;self.viewport.mode='external';self.viewport.camera(True);self.viewport.setMinimumSize(300,220);self.viewport.imported.connect(app.prepare.drop_files);ll.addWidget(self.viewport,1)
        r=row();self.percent=label('0%','value');r.addWidget(self.percent);r.addStretch();self.progress_text=label('0 / 0 comandi','muted');r.addWidget(self.progress_text);ll.addLayout(r)
        self.progress=QProgressBar();self.progress.setRange(0,1000);self.progress.setTextVisible(False);ll.addWidget(self.progress)
        self.time_info=label('Tempo attivo —  ·  Residuo —','muted');ll.addWidget(self.time_info)
        r=row();r.addWidget(self.button('Avvia stampa','start',app.start,'primary'),2)
        r.addWidget(self.button('Pausa','pause',lambda:app.controller.request('pause')),1)
        r.addWidget(self.button('Riprendi','resume',lambda:app.controller.request('resume')),1)
        r.addWidget(self.button('Annulla','cancel',app.cancel_print,'danger'),1);ll.addLayout(r)
        right=QWidget();rl=QVBoxLayout(right);rl.setContentsMargins(0,0,0,0);rl.setSpacing(10);body.addWidget(right,4)
        heat,hl=panel();rl.addWidget(heat,1)
        h=row();h.addWidget(label('Temperatura ugello','heading'));h.addStretch();h.addWidget(label('Limite 210 °C','small'));hl.addLayout(h)
        r=row();self.actual=label('— °C','value');self.goal=label('Target —','muted');r.addWidget(self.actual);r.addWidget(self.goal);r.addStretch();hl.addLayout(r)
        self.plot=TemperaturePlot();hl.addWidget(self.plot,1)
        r=row();r.addWidget(label('● Misurata','small'));r.itemAt(0).widget().setStyleSheet('color:'+TEAL);r.addWidget(label('● Target','small'));r.itemAt(1).widget().setStyleSheet('color:'+AMBER);r.addStretch();hl.addLayout(r)
        r=row();self.target=QSpinBox();self.target.setRange(0,TEMP_LIMIT);self.target.setValue(200);self.target.setSuffix(' °C');r.addWidget(self.target);r.addWidget(self.button('Riscalda','heat',app.heat,'primary'),1);r.addWidget(self.button('Spegni','cool',lambda:app.manual(['M104 S0'],True)),1);hl.addLayout(r)
        motion,ml=panel();rl.addWidget(motion)
        h=row();h.addWidget(label('Movimenti','heading'));h.addStretch();h.addWidget(label('Passo','muted'));self.step=QComboBox()
        for v in (.1,1,10):self.step.addItem(f'{v:g} mm',v)
        self.step.setCurrentIndex(1);h.addWidget(self.step);ml.addLayout(h)
        g=QGridLayout();g.setSpacing(6)
        for i,axis in enumerate('XYZ'):
            g.addWidget(label(axis,'heading'),i,0)
            for j,sign in enumerate((-1,1)):
                w=self.button(('−' if sign<0 else '+')+' '+axis,f'jog{axis}{sign}',lambda checked=False,a=axis,s=sign:app.jog(a,s));g.addWidget(w,i,j+1)
        g.addWidget(self.button('Home XYZ','home',app.home,'compact'),0,3,2,1);g.addWidget(self.button('Finecorsa','endstops',app.show_endstops,'compact'),2,3);ml.addLayout(g)
        ml.addWidget(divider());self.checked=QCheckBox('Controlli fisici verificati');self.checked.setToolTip('Finecorsa, direzioni, termistore, dissipatore e limite termico; macchina libera.');self.checked.toggled.connect(app.refresh);ml.addWidget(self.checked)
        ml.addWidget(label('Verifica finecorsa, direzioni, termistore e ventola dissipatore. Mantieni libera la macchina.','small',True))
        diag,dl=panel('toolbar',(12,8,12,8),8);outer.addWidget(diag)
        h=row();h.addWidget(label('Diagnostica','heading'));h.addStretch();self.toggle=btn('Mostra console',self.toggle_log,'compact');self.toggle.setCheckable(True);h.addWidget(self.toggle);dl.addLayout(h)
        self.log_box=QWidget();lb=QVBoxLayout(self.log_box);lb.setContentsMargins(0,0,0,0);lb.setSpacing(7)
        self.log=QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumBlockCount(500);self.log.setMaximumHeight(125);self.log.setStyleSheet('font-family:monospace;font-size:12px');lb.addWidget(self.log)
        r=row();self.command=QLineEdit();self.command.setPlaceholderText('Comando diagnostico (M105, M115, M119…)');self.command.returnPressed.connect(app.console);r.addWidget(self.command,1);r.addWidget(self.button('Invia','console',app.console,'compact'));lb.addLayout(r);dl.addWidget(self.log_box);self.log_box.hide()
    def button(self,text,key,fn,role=None):
        w=btn(text,fn,role);self.buttons[key]=w;return w
    def toggle_log(self,checked):
        self.log_box.setVisible(checked);self.toggle.setText('Nascondi console' if checked else 'Mostra console')
    def set_job(self,job):
        self.filename.setText(job.path.name if job else 'Nessun G-code caricato')
        self.details.setText(f'{len(job.lines):,} comandi verificati · Anteprima XY' if job else 'Prepara un modello oppure apri un file G-code.')
        self.viewport.external_segments=job.segments if job else [];self.viewport.update();self.set_progress(0,len(job.lines) if job else 0);self.time_info.setText('Tempo attivo —  ·  Residuo —')
    def set_progress(self,done,total):
        pct=100*done/max(1,total);self.percent.setText(f'{pct:.1f}%');self.progress.setValue(int(pct*10));self.progress_text.setText(f'{done:,} / {total:,} comandi')
    def set_temperature(self,data):
        if data is None:self.actual.setText('— °C');self.goal.setText('Target —');self.plot.history.clear()
        else:self.actual.setText(f'{data[0]:.1f} °C');self.goal.setText(f'Target {data[1]:.0f} °C');self.plot.history.append(data)
        self.plot.update()
