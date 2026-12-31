"""Qt desktop application. Serial operations remain in the tested Controller."""
from __future__ import annotations
import sys,time,queue,threading,re,math
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QSettings,QSignalBlocker
from PySide6.QtGui import QIcon,QPixmap,QShortcut,QKeySequence
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QFrame,QVBoxLayout,QStackedWidget,QComboBox,QFileDialog,QMessageBox)
from . import __version__
from .core import Controller,ports,choose_port,load_job,ALLOWED_CONSOLE
from .qt_theme import apply_theme,panel,row,label,btn,TEAL,AMBER
from .qt_prepare import PrepareWorkspace,start_dir,remember_dir
from .qt_monitor import Monitor

BUSY={'printing','paused','finishing','cancelling'}
OFFLINE={'disconnected','stopped'}
STATES={'disconnected':'Non connessa','connecting':'Connessione…','ready':'Pronta','printing':'In stampa','paused':'In pausa','finishing':'Verifica fine stampa','cancelling':'Annullamento…','stopped':'Arrestata · riavvio richiesto'}
ICON=Path(__file__).parent/'assets'/'blasfemia.png'

class MainWindow(QMainWindow):
    def __init__(self,controller=None):
        super().__init__();self.controller=controller or Controller();self.state='disconnected';self.job=None;self.loading=False;self.homed=False;self.home_pending=False;self.temp=None;self._closing=False;self.pending_start=False;self.position=None;self.motion_pending=False;self.motion_since=0.;self.motion_stage=0;self.motion_marker=None;self.last_motion=0.;self.after_cancel=False
        self.print_started=False;self.elapsed=0.;self.running_since=None;self.print_done=0;self.print_total=0
        self.setWindowTitle('Heretic 3D — Studio di stampa 3D');self.setWindowIcon(QIcon(str(ICON)));self.setMinimumSize(1100,700);self.resize(1440,840)
        central=QWidget();self.setCentralWidget(central);outer=QVBoxLayout(central);outer.setContentsMargins(0,0,0,0);outer.setSpacing(0)
        header,hl=panel('header',(16,10,16,10),0);outer.addWidget(header);r=row(9)
        logo=label();logo.setPixmap(QPixmap(str(ICON)).scaled(37,37,Qt.KeepAspectRatio,Qt.SmoothTransformation));r.addWidget(logo)
        brand=QWidget();b=QVBoxLayout(brand);b.setContentsMargins(0,0,0,0);b.setSpacing(0);b.addWidget(label('HERETIC 3D','brand'));b.addWidget(label('Studio di stampa 3D  ·  '+__version__,'small'));r.addWidget(brand);r.addSpacing(15)
        self.nav_prepare=btn('Preparazione',lambda:self.show_page(0),'nav');self.nav_monitor=btn('Stampante',lambda:self.show_page(1),'nav')
        for w in (self.nav_prepare,self.nav_monitor):w.setCheckable(True);r.addWidget(w)
        r.addStretch(1);self.status=label('●  Non connessa','muted');r.addWidget(self.status)
        self.port=QComboBox();self.port.setMinimumWidth(128);self.port.setToolTip('Porta USB · rilevamento automatico CH340 · 250000 baud');r.addWidget(self.port)
        self.connect_btn=btn('Connetti',self.connect_toggle,'primary');r.addWidget(self.connect_btn);self.stop_btn=btn('Arresto M112',self.emergency,'danger');r.addWidget(self.stop_btn);hl.addLayout(r)
        self.stack=QStackedWidget();outer.addWidget(self.stack,1)
        self.prepare=PrepareWorkspace();self.stack.addWidget(self.prepare)
        self.monitor=Monitor(self);self.stack.addWidget(self.monitor)
        self.prepare.changed.connect(self.refresh);self.prepare.job_ready.connect(self.accept_job);self.prepare.invalidated.connect(self.invalidate_sliced);self.prepare.request_print.connect(self.start_sliced);self.prepare.external_job.connect(self.load_path)
        self.show_page(0);self.refresh_ports();self.refresh()
        self.timer=QTimer(self);self.timer.timeout.connect(self.drain);self.timer.start(70)
        self.port_timer=QTimer(self);self.port_timer.timeout.connect(self.refresh_ports);self.port_timer.start(1500)
        self.time_timer=QTimer(self);self.time_timer.timeout.connect(self.update_time);self.time_timer.start(1000)
        self.shortcuts=[]
        for seq,key in (('Ctrl+I','import'),('Ctrl+O','open'),('Ctrl+S','save'),('Ctrl+R','slice')):
            s=QShortcut(QKeySequence(seq),self);s.activated.connect(lambda k=key:self.prepare.buttons[k].click() if self.stack.currentIndex()==0 and self.prepare.buttons[k].isEnabled() else None);self.shortcuts.append(s)
    def show_page(self,i):
        self.stack.setCurrentIndex(i);self.nav_prepare.setChecked(i==0);self.nav_monitor.setChecked(i==1)
    def note(self,line):self.monitor.log.appendPlainText(str(line))
    def refresh_ports(self):
        if self.state not in OFFLINE:return
        try:found=ports()
        except Exception as exc:self.note(exc);return
        selected=self.port.currentData()
        with QSignalBlocker(self.port):
            self.port.clear()
            for p in found:self.port.addItem(p,p)
            if found:self.port.setCurrentIndex(found.index(choose_port(found,selected)))
            else:self.port.addItem('Nessuna USB',None)
    def connect_toggle(self):
        if self.state in OFFLINE:
            self.refresh_ports();p=self.port.currentData()
            if not p:QMessageBox.information(self,'USB','Collega la stampante via USB e riprova.');return
            self.monitor.checked.setChecked(False);self.reset_motion();self.after_cancel=False;self.state='connecting';self.refresh();self.controller.request('connect',p)
        else:
            if (self.state in BUSY or self.pending_start or self.motion_pending or (self.temp and self.temp[1]>0)) and not self.confirm('Disconnetti','Disconnettere durante l’attività? Verrà richiesto l’arresto di emergenza.'):return
            self.controller.request('stop' if self.motion_pending else 'disconnect')
    def confirm(self,title,message):return QMessageBox.question(self,title,message,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes
    def manual(self,commands,verified=None):
        if self.state=='ready':self.controller.request('command',commands,self.monitor.checked.isChecked() if verified is None else verified)
    def heat(self):
        t=self.monitor.target.value()
        if t and not self.confirm('Riscaldamento',f'Impostare {t} °C? Controlla macchina e ventola dissipatore e rimani presente.'):return
        self.manual([f'M104 S{t}'])
    def home(self):
        if self.state!='ready' or self.pending_start or self.motion_pending or not self.monitor.checked.isChecked():return
        if not self.confirm('Home XYZ','Hai verificato i finecorsa con M119 e che gli assi siano liberi? Rimuovi eventuali pezzi dal piano; tieni accessibile l’interruttore.'):return
        self.after_cancel=False;self.home_pending=True;self.homed=False;self.begin_motion('G28');self.position=None;self.refresh();self.manual(['G90','G28','M400','M114'])
    def reset_motion(self):
        self.home_pending=self.homed=self.motion_pending=False;self.position=None;self.motion_stage=0;self.motion_marker=None
        if hasattr(self,'monitor'):self.monitor.set_position(None)
    def begin_motion(self,marker):
        self.motion_pending=True;self.motion_since=time.monotonic();self.motion_stage=0;self.motion_marker=marker
    def jog(self,axis,sign):
        if self.state!='ready' or self.pending_start or not self.homed or self.home_pending or self.motion_pending or not self.position or not self.monitor.checked.isChecked():return
        target=self.position[axis]+self.monitor.step.currentData()*sign
        if not 0<=target<=150:
            self.note('Movimento bloccato: limite 0–150 mm.');self.monitor.control_hint.setText('Movimento oltre il piatto: riduci il passo.');return
        speed=120 if axis=='Z' else self.monitor.jog_speed.currentData()*60
        move=f'G1 {axis}{target:.3f} F{speed}';self.begin_motion(move);self.refresh()
        self.manual(['G90',move,'M400','M114'])
    def release_motors(self):
        if self.state!='ready' or self.motion_pending or not self.monitor.checked.isChecked():return
        if not self.confirm('Sblocca motori','Gli assi potranno muoversi liberamente. Sostieni Z se necessario; prima dei prossimi movimenti dovrai rifare Home XYZ.'):return
        self.manual(['M84']);self.reset_motion();self.refresh()
    def extrude(self,sign):
        if self.state!='ready' or self.motion_pending or not self.monitor.checked.isChecked() or not self.temp or self.temp[0]<170 or self.temp[1]<170:return
        amount=self.monitor.extrude_amount.currentData()*sign
        move=f'G1 E{amount:g} F120';self.begin_motion(move);self.refresh()
        self.manual(['M83',move,'M82','M400','M114'])
    def set_fan(self,value=None):
        if value is None or isinstance(value,bool):value=self.monitor.fan.value()
        if self.monitor.checked.isChecked():self.controller.request('tune','fan',int(value),True)
    def tune(self,key):
        if self.monitor.checked.isChecked():self.controller.request('tune',key,int(getattr(self.monitor,key+'_override').value()),True)
    def show_endstops(self):
        self.show_page(1);self.monitor.tabs.setCurrentIndex(3);self.manual(['M119'])
    def console(self):
        cmd=self.monitor.command.text().strip().upper()
        if self.motion_pending:return
        if cmd not in ALLOWED_CONSOLE:self.note('Comandi ammessi: '+', '.join(sorted(ALLOWED_CONSOLE)));return
        self.manual([cmd]);self.monitor.command.clear()
    def accept_job(self,job):
        self.job=job;self.loading=False;self.print_started=False;self.elapsed=0.;self.running_since=None;self.print_done=0;self.print_total=0
        internal=bool(job and self.prepare.result and self.prepare.result.job is job)
        self.monitor.viewport.set_objects(self.prepare.objects if internal else [],-1);self.monitor.set_job(job,self.prepare.result.preview if internal else None);self.refresh()
    def invalidate_sliced(self,job):
        if self.job is job:self.accept_job(None)
    def start_sliced(self,job):
        if self.state in BUSY or self.pending_start:return
        self.accept_job(job);self.show_page(1)
        if self.state=='ready' and self.monitor.checked.isChecked():self.start()
        else:QMessageBox.information(self,'Stampa USB','G-code pronto. Connetti la stampante e conferma i controlli fisici per avviare.')
    def open_job(self):
        if self.prepare.working or self.loading or self.state in BUSY:return
        p,_=QFileDialog.getOpenFileName(self,'Apri G-code',start_dir(),'G-code (*.gcode *.gco *.g);;Tutti i file (*)')
        if p:remember_dir(p);self.load_path(p)
    def load_path(self,p):
        if self.state in BUSY or self.pending_start or self.loading or self.prepare.working:return
        self.loading=True;self.show_page(1);self.monitor.filename.setText('Verifica G-code…');self.refresh()
        def work():
            try:self.controller.emit('job',load_job(p))
            except Exception as exc:self.controller.emit('job_error',str(exc))
        threading.Thread(target=work,daemon=True).start()
    def start(self):
        if self.state!='ready' or self.pending_start or not self.job or not self.monitor.checked.isChecked() or self.prepare.working or self.home_pending or self.motion_pending:return
        if not self.confirm('Avvia stampa',f'Stampare {self.job.path.name}?\nVerifica che il file sia per X1 0,4 mm, il piano sia libero e resta presente.'):return
        self.pending_start=True;self.after_cancel=False;self.reset_motion();self.elapsed=0.;self.running_since=None;self.print_started=False;self.print_done=0;self.print_total=len(self.job.lines);self.monitor.set_progress(0,self.print_total);self.monitor.progress_text.setToolTip('');self.refresh();self.controller.request('start',self.job,True)
    def choose_cancel_action(self):
        box=QMessageBox(self);box.setIcon(QMessageBox.Question);box.setWindowTitle('Annulla stampa')
        box.setText('Interrompere la stampa e liberare il pezzo?')
        box.setInformativeText('Il riscaldamento viene spento. Se la posizione è verificabile, Z sale di circa 5 mm (entro il limite) e X/Y tornano ai finecorsa. Controlla che il percorso sia libero da pezzi sollevati, clip e ostacoli. Nessun Home Z. I movimenti già accodati possono terminare; in emergenza usa M112.')
        park=box.addButton('Annulla e parcheggia',QMessageBox.AcceptRole)
        still=box.addButton('Annulla senza movimento',QMessageBox.DestructiveRole)
        keep=box.addButton('Continua stampa',QMessageBox.RejectRole)
        box.setDefaultButton(park);box.setEscapeButton(keep);box.exec()
        chosen=box.clickedButton()
        return True if chosen is park else False if chosen is still else None
    def cancel_print(self):
        if self.state not in ('printing','paused'):return
        park=self.choose_cancel_action()
        if park is not None and self.state in ('printing','paused'):self.controller.request('cancel',park)
    def emergency(self):
        self.controller.request('stop');self.monitor.checked.setChecked(False);self.reset_motion();self.note('Richiesto M112. Se non risponde spegnere fisicamente.')
    def refresh(self,*_):
        if not hasattr(self,'monitor'):return
        ready=self.state=='ready' and not self.pending_start;busy=self.state in BUSY or self.pending_start;offline=self.state in OFFLINE;checked=self.monitor.checked.isChecked()
        states={'open':not busy and not self.loading and not self.prepare.working,'start':ready and checked and self.job is not None and not self.loading and not self.motion_pending and not self.home_pending and not self.prepare.working,'pause':self.state=='printing','resume':self.state=='paused','cancel':self.state in ('printing','paused'),'heat':ready and checked,'cool':ready,'home':ready and checked and not self.motion_pending,'endstops':ready and not self.motion_pending,'console':ready and not self.motion_pending,'position':ready and not self.motion_pending,'motors':ready and checked and not self.motion_pending and (not self.temp or self.temp[1]==0),'extrude':ready and checked and not self.motion_pending and bool(self.temp and self.temp[0]>=170 and self.temp[1]>=170),'retract':ready and checked and not self.motion_pending and bool(self.temp and self.temp[0]>=170 and self.temp[1]>=170)}
        for name in ('fan','fan_off','speed','flow'):states[name]=self.state in ('ready','printing','paused') and checked and not self.pending_start
        for axis in 'XYZ':
            for sign in (-1,1):states[f'jog{axis}{sign}']=ready and checked and self.homed and not self.motion_pending and self.position is not None
        for key,w in self.monitor.buttons.items():w.setEnabled(states[key] and not self._closing)
        self.monitor.checked.setEnabled(ready and not busy and not self._closing and not self.motion_pending);self.port.setEnabled(offline);self.connect_btn.setText('Connetti' if offline else 'Disconnetti');self.connect_btn.setEnabled(not self._closing)
        self.stop_btn.setEnabled(not offline);self.status.setText('●  '+STATES[self.state]);self.status.setStyleSheet('color:'+ (TEAL if ready else AMBER if busy or self.state=='connecting' else '#a1b3c5' if offline and self.state!='stopped' else '#ff8c91'))
        self.prepare.set_printing(busy or self.loading)
        if self.state in OFFLINE:hint='Collega la stampante per iniziare.';status='Non connessa'
        elif not checked:hint='1. Verifica fisicamente la macchina e spunta la casella per sbloccare i comandi.';status='Verifica richiesta'
        elif self.motion_pending:hint='Attendi conferma posizione dalla stampante.';status='Movimento…'
        elif self.after_cancel:hint='Rimuovi il pezzo quando è freddo, prima di eseguire Home XYZ o avviare un nuovo lavoro.';status='Libera il piano'
        elif not self.homed:hint='2. Esegui Home XYZ prima dei movimenti manuali.';status='Home richiesto'
        else:hint='Assi referenziati. Usa i tasti X/Y/Z; passo e velocità sono configurabili.';status='Movimenti pronti'
        if busy:hint='Stampa in corso: movimenti manuali bloccati.';status=STATES[self.state]
        elif self.state=='connecting':hint='Attendi la risposta di Marlin.';status='Connessione…'
        self.monitor.control_hint.setText(hint);self.monitor.control_state.setText(status)
        self.monitor.control_state.setStyleSheet('color:'+ (TEAL if self.homed and not self.motion_pending and ready else AMBER if ready else '#a1b3c5'))
    @staticmethod
    def duration(s):
        h,m=divmod(max(0,int(s)),3600);m,s=divmod(m,60);return f'{h:02d}:{m:02d}:{s:02d}'
    def update_time(self):
        if self.motion_pending and time.monotonic()-self.motion_since>90:
            self.emergency();self.note('Conferma movimento non ricevuta: arresto richiesto. Verifica la macchina e riavvia la stampante prima di riconnetterti.');self.refresh()
        if self.homed and not self.motion_pending and time.monotonic()-self.last_motion>55:
            self.reset_motion();self.note('Riferimento assi scaduto dopo inattività. Rifai Home.');self.refresh()
        if not self.print_started:return
        elapsed=self.elapsed+(time.monotonic()-self.running_since if self.running_since is not None else 0)
        eta='—'
        if self.state in BUSY and self.print_total and elapsed>30 and self.print_done>=.05*self.print_total:eta=self.duration(elapsed*max(0,self.print_total-self.print_done)/self.print_done)
        self.monitor.time_info.setText(f'Tempo attivo {self.duration(elapsed)}  ·  Residuo indicativo {eta}')
    def drain(self):
        for i in range(250):
            try:kind,data=self.controller.events.get_nowait()
            except queue.Empty:break
            if kind=='state':
                now=time.monotonic()
                if self.running_since is not None and data!='printing':self.elapsed+=now-self.running_since;self.running_since=None
                if data=='printing' and self.running_since is None:self.print_started=True;self.running_since=now
                self.state=data;self.pending_start=False
                if data in OFFLINE:self.monitor.checked.setChecked(False);self.reset_motion();self.monitor.reset_endstops();self.temp=None;self.monitor.set_temperature(None)
                self.refresh();self.update_time()
            elif kind=='connect_error':
                self.note(data);self.status.setText('●  Connessione non riuscita')
                if not self._closing:QMessageBox.warning(self,'Connessione USB',data)
            elif kind=='temp':self.temp=data;self.monitor.set_temperature(data);self.refresh()
            elif kind=='progress':self.print_done,self.print_total=data;self.monitor.set_progress(*data)
            elif kind=='cancel_status':self.monitor.progress_text.setText(str(data))
            elif kind=='cancelled':
                _,_,parked,reason=data
                last=self.position
                self.reset_motion();self.after_cancel=True
                if parked and last:self.position=last;self.monitor.set_position(last)
                self.monitor.progress_text.setText('Annullata · parcheggiata' if parked else 'Annullata · non parcheggiata')
                self.monitor.progress_text.setToolTip('Home XY confermato; Z resta sollevato.' if parked else reason)
                if not parked and reason:self.note(reason)
                self.refresh()
            elif kind=='job':self.accept_job(data)
            elif kind=='job_error':
                self.accept_job(None);self.note(data)
                if not self._closing:QMessageBox.warning(self,'G-code non valido',data)
            else:
                self.note(('← ' if kind=='rx' else '→ ' if kind=='tx' else '⚠ ' if kind=='error' else '')+str(data))
                if kind=='tx' and self.motion_pending:
                    cmd=str(data).strip()
                    if self.motion_stage==0 and cmd==self.motion_marker:self.motion_stage=1
                    elif self.motion_stage==1 and cmd=='M400':self.motion_stage=2
                    elif self.motion_stage==2 and cmd=='M114':self.motion_stage=3
                if kind=='rx':
                    m=re.search(r'(?:^|\s)X:\s*(-?\d+(?:\.\d+)?)\s+Y:\s*(-?\d+(?:\.\d+)?)\s+Z:\s*(-?\d+(?:\.\d+)?)',str(data))
                    if m:
                        position=dict(zip('XYZ',map(float,m.groups())))
                        if all(math.isfinite(v) for v in position.values()):
                            self.position=position;self.monitor.set_position(position)
                            if self.motion_pending and self.motion_stage==3:
                                if self.home_pending:self.homed=all(-.01<=v<=150.01 for v in position.values());self.home_pending=False
                                self.motion_pending=False;self.motion_stage=0;self.last_motion=time.monotonic()
                            self.refresh()
                    m=re.search(r'([xyz])_min:\s*(open|TRIGGERED)',str(data),re.I)
                    if m:self.monitor.set_endstop(m.group(1).upper(),m.group(2).upper()=='TRIGGERED')
                if kind=='error':
                    if self.pending_start:self.pending_start=False
                    if self.motion_pending:self.reset_motion()
                    self.refresh()
        if self._closing and not self.controller.worker.is_alive():self.close()
    def closeEvent(self,event):
        if self._closing:
            if self.controller.worker.is_alive():event.ignore()
            else:self.timer.stop();self.port_timer.stop();self.time_timer.stop();event.accept()
            return
        if (self.state in BUSY or self.pending_start or self.motion_pending or (self.temp and self.temp[1]>0)) and not self.confirm('Chiudi Heretic 3D','Stampante attiva. Chiudere richiede l’arresto di emergenza. Continuare?'):event.ignore();return
        self._closing=True;self.prepare.shutdown();
        if self.motion_pending:self.controller.request('stop')
        self.controller.request('close');self.refresh();event.ignore()

def main():
    app=QApplication(sys.argv);app.setApplicationName('Heretic 3D');app.setDesktopFileName('heretic3d');app.setOrganizationName('Heretic3D');app.setWindowIcon(QIcon(str(ICON)));apply_theme(app)
    from .raster import library
    try:library()
    except Exception as exc:
        QMessageBox.critical(None,'Heretic 3D','Renderer non disponibile. Riesegui install.sh.\n'+str(exc));return 1
    window=MainWindow();window.show()
    if len(sys.argv)>1:QTimer.singleShot(0,lambda:window.prepare.drop_files(sys.argv[1:]))
    return app.exec()
