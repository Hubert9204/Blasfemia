"""Desktop printer dashboard; device actions are delegated to MainWindow."""
from collections import deque
from PySide6.QtCore import Qt,QRectF,QPointF
from PySide6.QtGui import QPainter,QColor,QPen,QPainterPath,QFont
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QCheckBox,QComboBox,QSpinBox,QPlainTextEdit,QLineEdit,QProgressBar,QScrollArea,QTabWidget,QSizePolicy,QLayout)
from .qt_theme import panel,row,label,btn,divider,TEAL,AMBER
from .qt_viewport import Viewport
from .core import TEMP_LIMIT,ALLOWED_CONSOLE

class TemperaturePlot(QWidget):
    def __init__(self):
        super().__init__();self.history=deque(maxlen=150);self.setMinimumHeight(100)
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
        view=row();view.addWidget(btn('3D',lambda:self.viewport.camera(False),'compact'));view.addWidget(btn('XY',lambda:self.viewport.camera(True),'compact'));view.addWidget(btn('Inquadra',self.viewport.fit,'compact'));view.addStretch();ll.addLayout(view)
        r=row();self.percent=label('0%','value');r.addWidget(self.percent);r.addStretch();self.progress_text=label('0 / 0 comandi','muted');r.addWidget(self.progress_text);ll.addLayout(r)
        self.progress=QProgressBar();self.progress.setRange(0,1000);self.progress.setTextVisible(False);ll.addWidget(self.progress)
        self.time_info=label('Tempo attivo —  ·  Residuo —','muted');ll.addWidget(self.time_info)
        r=row();r.addWidget(self.button('Avvia stampa','start',app.start,'primary'),2)
        r.addWidget(self.button('Pausa','pause',lambda:app.controller.request('pause')),1)
        r.addWidget(self.button('Riprendi','resume',lambda:app.controller.request('resume')),1)
        r.addWidget(self.button('Annulla','cancel',app.cancel_print,'danger'),1);ll.addLayout(r)
        right=QWidget();rl=QVBoxLayout(right);rl.setContentsMargins(0,0,0,0);rl.setSpacing(10);rl.setSizeConstraint(QLayout.SetMinimumSize)
        self.machine_scroll=QScrollArea();self.machine_scroll.setWidgetResizable(True);self.machine_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);self.machine_scroll.setWidget(right);body.addWidget(self.machine_scroll,4)
        heat,hl=panel();rl.addWidget(heat,1)
        h=row();h.addWidget(label('Temperatura ugello','heading'));h.addStretch();h.addWidget(label('Limite 210 °C','small'));hl.addLayout(h)
        r=row();self.actual=label('— °C','value');self.goal=label('Target —','muted');r.addWidget(self.actual);r.addWidget(self.goal);r.addStretch();hl.addLayout(r)
        self.plot=TemperaturePlot();hl.addWidget(self.plot,1)
        r=row();r.addWidget(label('● Misurata','small'));r.itemAt(0).widget().setStyleSheet('color:'+TEAL);r.addWidget(label('● Target','small'));r.itemAt(1).widget().setStyleSheet('color:'+AMBER);r.addStretch();hl.addLayout(r)
        r=row();self.target=QSpinBox();self.target.setRange(0,TEMP_LIMIT);self.target.setValue(200);self.target.setSuffix(' °C');r.addWidget(self.target);r.addWidget(self.button('Riscalda','heat',app.heat,'primary'),1);r.addWidget(self.button('Spegni','cool',lambda:app.manual(['M104 S0'],True)),1);hl.addLayout(r)
        motion,ml=panel();rl.addWidget(motion)
        h=row();h.addWidget(label('Controllo macchina','heading'));h.addStretch();self.control_state=label('Non connessa','muted');h.addWidget(self.control_state);ml.addLayout(h)
        self.checked=QCheckBox('Ho verificato sicurezza, finecorsa e ventola dissipatore');self.checked.setToolTip('Finecorsa, direzioni, termistore, dissipatore e limite termico; macchina libera.');self.checked.toggled.connect(app.refresh);ml.addWidget(self.checked)
        self.control_hint=label('Collega la stampante per iniziare.','small',True);ml.addWidget(self.control_hint)
        self.tabs=QTabWidget();self.tabs.setObjectName('machineTabs');self.tabs.tabBar().setExpanding(True);self.tabs.tabBar().setDrawBase(False);ml.addWidget(self.tabs)
        self.tabs.setStyleSheet('QTabWidget#machineTabs::pane { background:#141d27; border:1px solid #2b3948; border-radius:7px; }')
        axes=QWidget();al=QVBoxLayout(axes);al.setContentsMargins(10,10,10,10);al.setSpacing(7);self.tabs.addTab(axes,'Movimenti')
        r=row();self.positions={}
        for axis in 'XYZ':
            box,b=panel('stat',(8,4,8,4),2);b.addWidget(label(axis+' mm','small'));v=label('—','heading');b.addWidget(v);self.positions[axis]=v;r.addWidget(box,1)
        r.addWidget(self.button('Leggi posizione','position',lambda:app.manual(['M114']),'compact'));al.addLayout(r)
        h=row();h.addWidget(label('Passo','muted'));self.step=QComboBox()
        for v in (.1,1,5,10,20):self.step.addItem(f'{v:g} mm',v)
        self.step.setCurrentIndex(1);h.addWidget(self.step);h.addStretch();h.addWidget(label('XY','muted'));self.jog_speed=QComboBox()
        for v in (5,10,20,30):self.jog_speed.addItem(f'{v} mm/s',v)
        self.jog_speed.setCurrentIndex(1);h.addWidget(self.jog_speed);al.addLayout(h)
        g=QGridLayout();g.setHorizontalSpacing(7);g.setVerticalSpacing(6)
        g.setColumnMinimumWidth(0,18)
        for col in (1,2,3):g.setColumnStretch(col,1)
        for i,axis in enumerate('XYZ'):
            g.addWidget(label(axis,'heading'),i,0)
            for j,sign in enumerate((-1,1)):
                w=self.button(('−' if sign<0 else '+')+' '+axis,f'jog{axis}{sign}',lambda checked=False,a=axis,s=sign:app.jog(a,s),'compact');g.addWidget(w,i,j+1)
        g.addWidget(self.button('Home XYZ','home',app.home,'compact'),0,3,2,1);g.addWidget(self.button('Sblocca motori','motors',app.release_motors,'compact'),2,3);al.addLayout(g)
        for key in ('home','motors',*(f'jog{a}{s}' for a in 'XYZ' for s in (-1,1))):self.buttons[key].setMinimumHeight(30)
        material=QWidget();ma=QVBoxLayout(material);ma.setContentsMargins(10,10,10,10);ma.setSpacing(7);self.tabs.addTab(material,'Filamento')
        ma.addWidget(label('Estrusore','heading'));self.extrude_hint=label('Disponibile solo con ugello caldo (≥ 170 °C), temperatura impostata e controlli confermati.','small',True);ma.addWidget(self.extrude_hint)
        r=row();self.extrude_amount=QComboBox()
        for amount in (1,5,10,20):self.extrude_amount.addItem(f'{amount} mm',amount)
        self.extrude_amount.setCurrentIndex(1);r.addWidget(self.extrude_amount);r.addWidget(self.button('Estrudi','extrude',lambda:app.extrude(1),'compact'),1);r.addWidget(self.button('Ritrai','retract',lambda:app.extrude(-1),'compact'),1);ma.addLayout(r)
        ma.addWidget(divider());ma.addWidget(label('Ventola del pezzo','heading'));r=row();self.fan=QSpinBox();self.fan.setRange(0,100);self.fan.setValue(50);self.fan.setSuffix(' %');r.addWidget(self.fan);r.addWidget(self.button('Imposta','fan',app.set_fan,'compact'),1);r.addWidget(self.button('Spegni','fan_off',lambda:app.set_fan(0),'compact'),1);ma.addLayout(r)
        ma.addWidget(label('Non controlla la ventola del dissipatore.','small',True));ma.addStretch()
        tune=QWidget();tu=QVBoxLayout(tune);tu.setContentsMargins(10,10,10,10);tu.setSpacing(7);self.tabs.addTab(tune,'Regolazioni')
        tu.addWidget(label('Modifica in tempo reale','heading'))
        for title,name,lo,hi in (('Velocità','speed',50,100),('Flusso','flow',80,110)):
            r=row();r.addWidget(label(title),1);w=QSpinBox();w.setRange(lo,hi);w.setValue(100);w.setSuffix(' %');setattr(self,name+'_override',w);r.addWidget(w);r.addWidget(self.button('Applica',name,lambda checked=False,k=name:app.tune(k),'compact'));tu.addLayout(r)
        tu.addWidget(label('Valori inviati al firmware; il G-code successivo può modificarli.','small',True));tu.addStretch()
        end=QWidget();el=QVBoxLayout(end);el.setContentsMargins(10,10,10,10);el.setSpacing(7);self.tabs.addTab(end,'Finecorsa')
        self.endstops={}
        for axis in 'XYZ':
            r=row();r.addWidget(label(axis+' min'),1);v=label('—','heading');self.endstops[axis]=v;r.addWidget(v);el.addLayout(r)
        el.addWidget(self.button('Leggi finecorsa','endstops',app.show_endstops,'compact'));el.addWidget(label('Premi manualmente ciascun finecorsa e leggi di nuovo: verifica il passaggio da aperto ad attivo.','small',True));el.addStretch()
        self.tabs.setMinimumHeight(self.tabs.sizeHint().height())
        # Reserve the actual contents width (including DPI/font-dependent controls).
        # On short windows the right column scrolls vertically instead of clipping.
        self.machine_scroll.setMinimumWidth(right.minimumSizeHint().width()+self.machine_scroll.verticalScrollBar().sizeHint().width())
        diag,dl=panel('toolbar',(12,8,12,8),8);diag.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Maximum);outer.addWidget(diag)
        h=row();h.addWidget(label('Diagnostica','heading'));h.addStretch();self.toggle=btn('Mostra console',self.toggle_log,'compact');self.toggle.setCheckable(True);h.addWidget(self.toggle);dl.addLayout(h)
        self.log_box=QWidget();lb=QVBoxLayout(self.log_box);lb.setContentsMargins(0,0,0,0);lb.setSpacing(7)
        self.log=QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumBlockCount(500);self.log.setMaximumHeight(125);self.log.setStyleSheet('font-family:monospace;font-size:12px');lb.addWidget(self.log)
        r=row();self.command=QLineEdit();self.command.setPlaceholderText('Comando diagnostico (M105, M115, M119…)');self.command.returnPressed.connect(app.console);r.addWidget(self.command,1);r.addWidget(self.button('Invia','console',app.console,'compact'));lb.addLayout(r);dl.addWidget(self.log_box);self.log_box.hide()
    def button(self,text,key,fn,role=None):
        w=btn(text,fn,role);self.buttons[key]=w;return w
    def toggle_log(self,checked):
        self.log_box.setVisible(checked);self.toggle.setText('Nascondi console' if checked else 'Mostra console')
    def set_job(self,job,preview=None):
        self.filename.setText(job.path.name if job else 'Nessun G-code caricato')
        self.details.setText(f'{len(job.lines):,} comandi verificati · '+('Anteprima percorsi 3D' if preview else 'Anteprima XY') if job else 'Prepara un modello oppure apri un file G-code.')
        self.viewport.external_segments=job.segments if job else [];self.viewport.set_preview(preview);self.viewport.mode='paths' if preview else 'external';self.viewport.layer=len(preview.layers)-1 if preview else 0;self.viewport.camera(not bool(preview));self.viewport.update();self.set_progress(0,len(job.lines) if job else 0);self.time_info.setText('Tempo attivo —  ·  Residuo —')
    def set_progress(self,done,total):
        pct=100*done/max(1,total);self.percent.setText(f'{pct:.1f}%');self.progress.setValue(int(pct*10));self.progress_text.setText(f'{done:,} / {total:,} comandi')
    def set_temperature(self,data):
        if data is None:self.actual.setText('— °C');self.goal.setText('Target —');self.plot.history.clear()
        else:self.actual.setText(f'{data[0]:.1f} °C');self.goal.setText(f'Target {data[1]:.0f} °C');self.plot.history.append(data)
        self.plot.update()

    def set_position(self,position):
        for axis,w in self.positions.items():w.setText(f'{position[axis]:.2f}' if position and axis in position else '—')
    def set_endstop(self,axis,value):
        if axis not in self.endstops:return
        w=self.endstops[axis];w.setText('ATTIVO' if value else 'Aperto');w.setStyleSheet('color:'+ (AMBER if value else TEAL))
    def reset_endstops(self):
        for w in self.endstops.values():w.setText('—');w.setStyleSheet('')
