"""Qt desktop application. Serial operations remain in the tested Controller."""
from __future__ import annotations
import sys,time,queue,threading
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
        super().__init__();self.controller=controller or Controller();self.state='disconnected';self.job=None;self.loading=False;self.homed=False;self.home_pending=False;self.temp=None;self._closing=False;self.pending_start=False
        self.print_started=False;self.elapsed=0.;self.running_since=None;self.print_done=0;self.print_total=0
        self.setWindowTitle('Blasfemia — Studio di stampa 3D');self.setWindowIcon(QIcon(str(ICON)));self.setMinimumSize(1100,700);self.resize(1440,840)
        central=QWidget();self.setCentralWidget(central);outer=QVBoxLayout(central);outer.setContentsMargins(0,0,0,0);outer.setSpacing(0)
        header,hl=panel('header',(16,10,16,10),0);outer.addWidget(header);r=row(9)
        logo=label();logo.setPixmap(QPixmap(str(ICON)).scaled(37,37,Qt.KeepAspectRatio,Qt.SmoothTransformation));r.addWidget(logo)
        brand=QWidget();b=QVBoxLayout(brand);b.setContentsMargins(0,0,0,0);b.setSpacing(0);b.addWidget(label('BLASFEMIA','brand'));b.addWidget(label('Studio di stampa 3D  ·  '+__version__,'small'));r.addWidget(brand);r.addSpacing(15)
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
            self.monitor.checked.setChecked(False);self.homed=self.home_pending=False;self.state='connecting';self.refresh();self.controller.request('connect',p)
        else:
            if (self.state in BUSY or self.pending_start or (self.temp and self.temp[1]>0)) and not self.confirm('Disconnetti','Disconnettere durante l’attività? Verrà richiesto l’arresto di emergenza.'):return
            self.controller.request('disconnect')
    def confirm(self,title,message):return QMessageBox.question(self,title,message,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes
    def manual(self,commands,verified=None):
        if self.state=='ready':self.controller.request('command',commands,self.monitor.checked.isChecked() if verified is None else verified)
    def heat(self):
        t=self.monitor.target.value()
        if t and not self.confirm('Riscaldamento',f'Impostare {t} °C? Controlla macchina e ventola dissipatore e rimani presente.'):return
        self.manual([f'M104 S{t}'])
    def home(self):
        if not self.confirm('Home XYZ','Hai verificato i finecorsa con M119 e che gli assi siano liberi? Tieni accessibile l’interruttore.'):return
        self.home_pending=True;self.homed=False;self.refresh();self.manual(['G90','G28','M400','M114'])
    def jog(self,axis,sign):
        if not self.homed or self.home_pending:return
        self.manual(['G91',f'G1 {axis}{self.monitor.step.currentData()*sign:g} F{120 if axis=="Z" else 600}','G90','M114'])
    def show_endstops(self):
        self.show_page(1);self.monitor.toggle.setChecked(True);self.monitor.toggle_log(True);self.manual(['M119'])
    def console(self):
        cmd=self.monitor.command.text().strip().upper()
        if cmd not in ALLOWED_CONSOLE:self.note('Comandi ammessi: '+', '.join(sorted(ALLOWED_CONSOLE)));return
        self.manual([cmd]);self.monitor.command.clear()
    def accept_job(self,job):
        self.job=job;self.loading=False;self.print_started=False;self.elapsed=0.;self.running_since=None;self.print_done=0;self.print_total=0;self.monitor.set_job(job);self.refresh()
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
        if self.state!='ready' or self.pending_start or not self.job or not self.monitor.checked.isChecked() or self.prepare.working or self.home_pending:return
        if not self.confirm('Avvia stampa',f'Stampare {self.job.path.name}?\nVerifica che il file sia per X1 0,4 mm, il piano sia libero e resta presente.'):return
        self.pending_start=True;self.homed=self.home_pending=False;self.elapsed=0.;self.running_since=None;self.print_started=False;self.print_done=0;self.print_total=len(self.job.lines);self.monitor.set_progress(0,self.print_total);self.refresh();self.controller.request('start',self.job,True)
    def cancel_print(self):
        if self.state in ('printing','paused') and self.confirm('Annulla stampa','Interrompere il lavoro? I movimenti già accodati possono terminare prima dello spegnimento dell’ugello. Per un arresto immediato usa M112.'):self.controller.request('cancel')
    def emergency(self):
        self.controller.request('stop');self.monitor.checked.setChecked(False);self.homed=self.home_pending=False;self.note('Richiesto M112. Se non risponde spegnere fisicamente.')
    def refresh(self,*_):
        if not hasattr(self,'monitor'):return
        ready=self.state=='ready' and not self.pending_start;busy=self.state in BUSY or self.pending_start;offline=self.state in OFFLINE;checked=self.monitor.checked.isChecked()
        states={'open':not busy and not self.loading and not self.prepare.working,'start':ready and checked and self.job is not None and not self.loading and not self.home_pending and not self.prepare.working,'pause':self.state=='printing','resume':self.state=='paused','cancel':self.state in ('printing','paused'),'heat':ready and checked,'cool':ready,'home':ready and checked and not self.home_pending,'endstops':ready,'console':ready}
        for axis in 'XYZ':
            for sign in (-1,1):states[f'jog{axis}{sign}']=ready and checked and self.homed and not self.home_pending
        for key,w in self.monitor.buttons.items():w.setEnabled(states[key] and not self._closing)
        self.monitor.checked.setEnabled(not busy and not self._closing);self.port.setEnabled(offline);self.connect_btn.setText('Connetti' if offline else 'Disconnetti');self.connect_btn.setEnabled(not self._closing)
        self.stop_btn.setEnabled(not offline);self.status.setText('●  '+STATES[self.state]);self.status.setStyleSheet('color:'+ (TEAL if ready else AMBER if busy or self.state=='connecting' else '#a1b3c5' if offline and self.state!='stopped' else '#ff8c91'))
        self.prepare.set_printing(busy or self.loading)
    @staticmethod
    def duration(s):
        h,m=divmod(max(0,int(s)),3600);m,s=divmod(m,60);return f'{h:02d}:{m:02d}:{s:02d}'
    def update_time(self):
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
                if data in OFFLINE:self.monitor.checked.setChecked(False);self.homed=self.home_pending=False;self.temp=None;self.monitor.set_temperature(None)
                self.refresh();self.update_time()
            elif kind=='connect_error':
                self.note(data);self.status.setText('●  Connessione non riuscita')
                if not self._closing:QMessageBox.warning(self,'Connessione USB',data)
            elif kind=='temp':self.temp=data;self.monitor.set_temperature(data)
            elif kind=='progress':self.print_done,self.print_total=data;self.monitor.set_progress(*data)
            elif kind=='cancelled':self.monitor.progress_text.setText('Annullata · target 0 °C')
            elif kind=='job':self.accept_job(data)
            elif kind=='job_error':
                self.accept_job(None);self.note(data)
                if not self._closing:QMessageBox.warning(self,'G-code non valido',data)
            else:
                self.note(('← ' if kind=='rx' else '→ ' if kind=='tx' else '⚠ ' if kind=='error' else '')+str(data))
                if kind=='rx' and self.home_pending and str(data).startswith('X:') and 'Y:' in data and 'Z:' in data:self.home_pending=False;self.homed=True;self.refresh()
                if kind=='error' and self.pending_start:self.pending_start=False;self.refresh()
        if self._closing and not self.controller.worker.is_alive():self.close()
    def closeEvent(self,event):
        if self._closing:
            if self.controller.worker.is_alive():event.ignore()
            else:self.timer.stop();self.port_timer.stop();self.time_timer.stop();event.accept()
            return
        if (self.state in BUSY or self.pending_start or (self.temp and self.temp[1]>0)) and not self.confirm('Chiudi Blasfemia','Stampante attiva. Chiudere richiede l’arresto di emergenza. Continuare?'):event.ignore();return
        self._closing=True;self.prepare.shutdown();self.controller.request('close');self.refresh();event.ignore()

def main():
    app=QApplication(sys.argv);app.setApplicationName('Blasfemia');app.setDesktopFileName('blasfemia');app.setOrganizationName('Blasfemia');app.setWindowIcon(QIcon(str(ICON)));apply_theme(app)
    window=MainWindow();window.show()
    if len(sys.argv)>1:QTimer.singleShot(0,lambda:window.prepare.drop_files(sys.argv[1:]))
    return app.exec()
