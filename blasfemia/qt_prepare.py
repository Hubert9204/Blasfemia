"""Qt preparation workspace. All geometry and slicing use the tested backend."""
from __future__ import annotations
import math
import queue
import threading
import unicodedata
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QSettings,QStandardPaths,QLocale,Signal,QSignalBlocker
from PySide6.QtGui import QKeySequence,QShortcut
from PySide6.QtWidgets import (QWidget,QFrame,QVBoxLayout,QHBoxLayout,QGridLayout,QSplitter,QScrollArea,QStackedWidget,QListWidget,QListWidgetItem,QLabel,QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox,QCheckBox,QPushButton,QSlider,QProgressBar,QTabWidget,QFileDialog,QInputDialog,QMessageBox,QSizePolicy,QMenu)
from .qt_theme import panel,row,label,btn,divider,TEAL,AMBER
from .qt_viewport import Viewport
from .settings_ui import GROUPS,FIELDS,TRANS
from .slicer import Settings,setting_ranges,slice_scene,find_engine
from .scene import Placed,read_asset,arrange,validate_scene,save_project,load_project,lay_face,fit_object,MAX_OBJECTS,MAX_TRIANGLES
from .three_mf import read_3mf
from .profiles import BUILTINS,load_profiles,save_profile
from .toolpaths import COLORS

BASIC={'layer','first_layer','walls','top_layers','bottom_layers','infill','infill_pattern','speed','travel','retraction','retract_speed','temperature','first_temperature','fan','flow','support','support_style','support_buildplate_only','support_threshold','support_gap','support_spacing','support_xy_gap','support_skip_bridges','support_protect_cavities','support_tree_distance','support_tree_density','brim','skirts'}
ENUM_LABELS={'gyroid':'Giroide','rectilinear':'Rettilineo','grid':'Griglia','honeycomb':'Nido d’ape','cubic':'Cubico','triangles':'Triangoli','concentric':'Concentrico','lightning':'Fulmine','adaptivecubic':'Cubico adattivo','arachne':'Arachne','classic':'Classico','aligned':'Allineata','nearest':'Più vicina','rear':'Posteriore','random':'Casuale','monotonic':'Monotona','monotoniclines':'Linee monotone','hilbertcurve':'Curva di Hilbert','snug':'Aderenti','organic':'Organici','outer_only':'Solo esterno','inner_only':'Solo interno','outer_and_inner':'Interno ed esterno'}
GROUP_DIVISIONS={
    'Qualità':{'layer':'Risoluzione','walls':'Struttura','infill':'Riempimento','wall_generator':'Pareti e finitura','top_pattern':'Superfici','xy_comp':'Compensazioni'},
    'Velocità':{'speed':'Velocità','retraction':'Retrazione','bridge_speed':'Ponti e spostamenti'},
    'Materiale':{'temperature':'Temperature','fan':'Raffreddamento e flusso','density':'Consumo materiale','bridge_flow':'Limiti materiale'},
    'Supporti':{'support':'Supporti automatici','support_gap':'Rimozione e distanze','support_tree_distance':'Ramificazioni organiche','brim':'Adesione al piano','support_interface_layers':'Interfaccia supporti','brim_type':'Finitura brim'},
}

def normalized(s):return ''.join(c for c in unicodedata.normalize('NFKD',s.lower()) if not unicodedata.combining(c))

def remember_dir(path):
    if path:QSettings('Blasfemia','Blasfemia').setValue('last_dir',str(Path(path).parent))
def start_dir():
    d=QSettings('Blasfemia','Blasfemia').value('last_dir','')
    if d and Path(d).is_dir():return d
    d=QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
    return d if d and Path(d).is_dir() else str(Path.home())

def spin(kind,lo,hi,value=0,step=None):
    if kind is int:
        w=QSpinBox();w.setRange(int(lo),int(hi));w.setSingleStep(int(step or 1));w.setValue(int(value))
    else:
        w=QDoubleSpinBox();w.setDecimals(3 if hi<=10 else 2);w.setRange(lo,hi);w.setSingleStep(step or (.05 if hi<=10 else 1));w.setValue(value)
        w.setLocale(QLocale.c())
    w.setKeyboardTracking(False);w.setMinimumWidth(84);return w

class SettingsPanel(QWidget):
    modified=Signal()
    def __init__(self,parent=None):
        super().__init__(parent);self.widgets={};self.rows={};self.sections={};self.pages=[];self.suppress=False
        box=QVBoxLayout(self);box.setContentsMargins(0,0,0,0);box.setSpacing(10)
        head=row();head.addWidget(label('Impostazioni','heading'));head.addStretch(1)
        self.advanced=btn('Avanzate',role='compact');self.advanced.setCheckable(True);self.advanced.toggled.connect(self.filter);head.addWidget(self.advanced);box.addLayout(head)
        self.preset=QComboBox();self.preset.setToolTip('Profilo di stampa PLA');self.preset.currentIndexChanged.connect(self.choose_profile)
        line=row();line.addWidget(self.preset,1);self.save=btn('Salva',self.save_current,'compact','Salva un preset personale');line.addWidget(self.save);box.addLayout(line)
        self.search=QLineEdit();self.search.setPlaceholderText('Cerca impostazione…');self.search.setClearButtonEnabled(True);self.search.textChanged.connect(self.filter);box.addWidget(self.search)
        self.tabs=QTabWidget();self.tabs.setDocumentMode(True);self.tabs.tabBar().setExpanding(True);self.tabs.tabBar().setDrawBase(False);box.addWidget(self.tabs,1)
        defaults=Settings();ranges=setting_ranges()
        for title,fields in GROUPS.items():
            scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            content=QWidget();content.setStyleSheet('background:#19212c');layout=QVBoxLayout(content);layout.setContentsMargins(0,9,7,9);layout.setSpacing(5)
            section=None;section_rows=[]
            for name,key,kind in fields:
                if key in GROUP_DIVISIONS[title]:
                    if section is not None:self.sections[section]=section_rows
                    section=label(GROUP_DIVISIONS[title][key].upper(),'section');layout.addWidget(section);section_rows=[]
                cell=QWidget();cell.setStyleSheet('background:transparent');r=row(7);r.setContentsMargins(0,2,0,2);cell.setLayout(r)
                text=label(name,wrap=True);text.setMinimumWidth(98);r.addWidget(text,1)
                default=getattr(defaults,key)
                if kind is bool:
                    w=QCheckBox();w.setChecked(default);w.toggled.connect(self.changed);r.addWidget(w,0,Qt.AlignRight)
                elif isinstance(kind,tuple):
                    w=QComboBox()
                    for value in kind:w.addItem(ENUM_LABELS.get(value,value),value)
                    w.setCurrentIndex(w.findData(default));w.currentIndexChanged.connect(self.changed);w.setMinimumWidth(116);w.setMaximumWidth(145);r.addWidget(w)
                else:
                    lo,hi,_=ranges[key];w=spin(kind,lo,hi,default);w.setFixedWidth(97);w.valueChanged.connect(self.changed);r.addWidget(w)
                if key in ('support_buildplate_only','support_skip_bridges','support_protect_cavities','support_xy_gap','support_gap','support_threshold','support_interface_spacing'):
                    tips={'support_buildplate_only':'Evita supporti che partono dal modello. Non garantisce che un condotto aperto resti libero.','support_protect_cavities':'Con Solo dal piano, esclude automaticamente le superfici verso il basso coperte da altra geometria. È una stima: disattivala se impedisce supporti necessari. Verifica i percorsi effettivi.','support_skip_bridges':'Non genera supporti sotto i ponti riconosciuti dal motore. Con ponti lunghi o senza ventola del pezzo controlla il risultato.','support_xy_gap':'Distanza laterale dal modello: più spazio facilita la rimozione.','support_gap':'Più distanza verticale facilita la rimozione ma può peggiorare la faccia inferiore.','support_threshold':'Angolo dalla superficie orizzontale: valori minori generano meno supporti. 0 = automatico.','support_interface_spacing':'Spazio tra linee dell’interfaccia: 0 crea un’interfaccia piena.'}
                    w.setToolTip(tips[key]);text.setToolTip(tips[key])
                self.widgets[key]=w;self.rows[key]=(cell,name,title);section_rows.append(key);layout.addWidget(cell)
            if section is not None:self.sections[section]=section_rows
            layout.addStretch();scroll.setWidget(content);self.tabs.addTab(scroll,title);self.pages.append(scroll)
        self.help=label('PLA · Ugello 0,4 mm · Piano freddo\nLimite termico configurato: 210 °C','small',True);box.addWidget(self.help)
        self.reload_profiles();self.filter()
    def reload_profiles(self):
        try:self.profiles=load_profiles()
        except Exception:self.profiles=dict(BUILTINS)
        current=self.preset.currentText();self.suppress=True;self.preset.clear();self.preset.addItem('Personalizzato',None)
        for name in self.profiles:self.preset.addItem(name,name)
        i=self.preset.findText(current or 'PLA • Equilibrato');self.preset.setCurrentIndex(max(0,i));self.suppress=False
    def choose_profile(self):
        if self.suppress:return
        key=self.preset.currentData()
        if key in self.profiles:self.apply(self.profiles[key],key);self.modified.emit()
    def changed(self,*_):
        if self.suppress:return
        with QSignalBlocker(self.preset):self.preset.setCurrentIndex(0)
        self.modified.emit()
    def filter(self,*_):
        query=normalized(self.search.text().strip());adv=self.advanced.isChecked();counts={k:0 for k in GROUPS}
        for key,(cell,name,title) in self.rows.items():
            visible=(adv or key in BASIC) if not query else query in normalized(name+' '+key+' '+title)
            cell.setVisible(visible);counts[title]+=int(visible)
        for section,keys in self.sections.items():section.setVisible(any(not self.rows[k][0].isHidden() for k in keys))
        for i,title in enumerate(GROUPS):self.tabs.setTabText(i,title);self.tabs.setTabEnabled(i,counts[title]>0)
        if query and counts[list(GROUPS)[self.tabs.currentIndex()]]==0:
            for i,title in enumerate(GROUPS):
                if counts[title]:self.tabs.setCurrentIndex(i);break
        self.help.setText('Nessuna impostazione corrispondente.' if query and not sum(counts.values()) else 'PLA · Ugello 0,4 mm · Piano freddo\nLimite termico configurato: 210 °C')
    def settings(self):
        values={}
        for _,key,kind in FIELDS:
            w=self.widgets[key]
            if kind is bool:values[key]=w.isChecked()
            elif isinstance(kind,tuple):values[key]=w.currentData()
            else:values[key]=kind(w.value())
        return Settings(**values).validate()
    def apply(self,settings,name=None):
        self.suppress=True
        try:
            for _,key,kind in FIELDS:
                w=self.widgets[key];value=getattr(settings,key)
                if kind is bool:w.setChecked(value)
                elif isinstance(kind,tuple):w.setCurrentIndex(w.findData(value))
                else:w.setValue(value)
            matched=name or next((key for key,v in self.profiles.items() if v==settings),'Personalizzato')
            self.preset.setCurrentIndex(max(0,self.preset.findText(matched)))
        finally:self.suppress=False
    def save_current(self):
        name,ok=QInputDialog.getText(self,'Salva profilo','Nome del preset PLA:')
        if not ok or not name.strip():return
        try:save_profile(name,self.settings());self.reload_profiles();self.preset.setCurrentIndex(self.preset.findText(name.strip()))
        except Exception as exc:QMessageBox.warning(self,'Profilo',str(exc))

class PrepareWorkspace(QWidget):
    changed=Signal()
    job_ready=Signal(object)
    invalidated=Signal(object)
    request_print=Signal(object)
    notice=Signal(str)
    external_job=Signal(str)
    def __init__(self,parent=None):
        super().__init__(parent);self.objects=[];self.selected=-1;self.result=None;self.working=False;self.printing=False;self.closed=False;self.cancel=threading.Event();self.events=queue.Queue();self.worker=None;self.work_kind=None;self._mute=False;self.project_path=None
        self.buttons={};self.transforms={};self.history=[];self.future=[];self.gesture_snapshot=None
        self.auto_generation=0;self.auto_cancel=threading.Event();self.auto_worker=None;self.auto_running_generation=None;self.auto_show=None;self.auto_state=''
        self.build()
        self.auto_timer=QTimer(self);self.auto_timer.setSingleShot(True);self.auto_timer.timeout.connect(self.start_auto_preview)
        self.timer=QTimer(self);self.timer.timeout.connect(self.drain);self.timer.start(50)
        self.refresh()
    def action(self,text,key,fn,role=None,tip=None):
        w=btn(text,fn,role,tip);self.buttons[key]=w;return w
    def build(self):
        outer=QVBoxLayout(self);outer.setContentsMargins(12,10,12,10);outer.setSpacing(10)
        split=QSplitter(Qt.Horizontal);split.setChildrenCollapsible(False);split.setHandleWidth(8);outer.addWidget(split,1)
        # Object browser / transforms
        left,l=panel('rail',(12,12,12,12),8);left.setMinimumWidth(202);left.setMinimumHeight(660)
        rail=QScrollArea();rail.setWidgetResizable(True);rail.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);rail.setMinimumWidth(216);rail.setMaximumWidth(340);rail.setWidget(left);split.addWidget(rail)
        h=row();h.addWidget(label('Modelli','heading'));h.addStretch(1);self.count=label('0','muted');h.addWidget(self.count);l.addLayout(h)
        l.addWidget(self.action('＋  Importa modelli','import',self.import_dialog,'primary','Ctrl+I · STL, OBJ e 3MF'))
        project=row(5);project.addWidget(self.action('Apri','open',self.open_dialog,'compact','Ctrl+O · Progetto Heretic 3D'),1);project.addWidget(self.action('Salva','save',self.save_dialog,'compact','Ctrl+S · Salva progetto'),1);l.addLayout(project)
        self.list=QListWidget();self.list.setMinimumHeight(90);self.list.setMaximumHeight(164);self.list.currentRowChanged.connect(self.select);l.addWidget(self.list,1)
        self.empty=label('Nessun modello importato.','muted',True);l.addWidget(self.empty)
        g=QGridLayout();g.setSpacing(5)
        for i,(name,key,fn) in enumerate((('Disponi','arrange',self.auto_arrange),('Duplica','duplicate',self.duplicate),('Adatta','fit',self.fit),('Elimina','delete',self.delete),('Centra','center',self.center),('Ruota 90°','rotate90',self.rotate90))):
            g.addWidget(self.action(name,key,fn,'compact'),i//2,i%2)
        l.addLayout(g);l.addWidget(divider());l.addWidget(label('Trasformazioni','heading'))
        self.dimensions=label('Seleziona un oggetto','muted',True);l.addWidget(self.dimensions)
        form=QGridLayout();form.setSpacing(5)
        for i,(name,key) in enumerate(TRANS):
            cell=QWidget();c=QVBoxLayout(cell);c.setContentsMargins(0,0,0,0);c.setSpacing(3);c.addWidget(label(name,'small'))
            lo,hi=(.1,500) if key=='scale' else (-300,450) if key in ('x','y') else (-3600,3600)
            w=spin(float,lo,hi,100 if key=='scale' else 0);w.setMinimumWidth(55);w.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed);w.valueChanged.connect(self.transform_changed)
            self.transforms[key]=w;c.addWidget(w);form.addWidget(cell,i//2,i%2)
        l.addLayout(form)
        mir=row(5)
        for key,txt in (('mirror_x','Specchio X'),('mirror_y','Specchio Y')):
            w=QCheckBox(txt);w.toggled.connect(self.transform_changed);self.transforms[key]=w;mir.addWidget(w)
        l.addLayout(mir);l.addWidget(self.action('Ripristina trasformazioni','reset',self.reset,'compact'));l.addStretch(1)
        # Central viewport, large and uncluttered
        center=QWidget();cl=QVBoxLayout(center);cl.setContentsMargins(0,0,0,0);cl.setSpacing(8);split.addWidget(center)
        tools,_t=panel('toolbar',(9,7,9,7),0);tools.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed);tl=row(5);_t.addLayout(tl)
        self.model_btn=self.action('Modello','model',lambda:self.set_view('model'),'compact');self.model_btn.setCheckable(True);tl.addWidget(self.model_btn)
        self.preview_btn=self.action('Percorsi','preview',lambda:self.set_view('paths'),'compact');self.preview_btn.setCheckable(True);tl.addWidget(self.preview_btn)
        self.actual_support_btn=self.action('Supporti reali','actual_support',lambda:self.set_view('support_paths'),'compact');self.actual_support_btn.setCheckable(True);tl.addWidget(self.actual_support_btn)
        tl.addStretch(1);tl.addWidget(self.action('3D','iso',lambda:self.viewport.camera(False),'compact','Vista ortografica orbitale'))
        tl.addWidget(self.action('XY','top',lambda:self.viewport.camera(True),'compact','Vista dall’alto'))
        tl.addWidget(self.action('Adatta vista','zoom',lambda:self.viewport.fit(),'compact','Inquadra modelli'))
        self.manipulation=QWidget();ml=QVBoxLayout(self.manipulation);ml.setContentsMargins(0,5,0,0);ml.setSpacing(5)
        modes=row(4)
        self.tool_buttons={}
        for name,key,tip in (('Sposta','move','Trascina direttamente il modello sul piatto, anche in 3D'),('Ruota','rotate','Trascina orizzontalmente per ruotare intorno a Z'),('Scala','scale','Trascina verso l’alto per ingrandire'),('Orbita','orbit','Trascina per ruotare la camera'),('Escludi','block','Dipingi le superfici che non devono ricevere supporti')):
            w=self.action(name,key,lambda checked=False,k=key:self.set_tool(k),'compact',tip);w.setCheckable(True);self.tool_buttons[key]=w;modes.addWidget(w)
        modes.addStretch(1);modes.addWidget(self.action('↶','undo',self.undo,'compact','Annulla modifica al piatto'));modes.addWidget(self.action('↷','redo',self.redo,'compact','Ripristina modifica al piatto'));ml.addLayout(modes)
        ar=row(6);ar.addWidget(label('Vista','small'));self.analysis=QComboBox()
        for name,key in (('Modello solido','solid'),('Sbalzi critici','overhang'),('Supporti effettivi','support')):self.analysis.addItem(name,key)
        self.analysis.setToolTip('Mostra gli sbalzi o i supporti calcolati automaticamente dal vero motore dopo ogni modifica');self.analysis.currentIndexChanged.connect(self.analysis_changed);ar.addWidget(self.analysis,1)
        self.analysis_info=label('','small',True);ml.addLayout(ar);ml.addWidget(self.analysis_info);self.analysis_info.hide()
        self.paint_controls=QWidget();pr=row(7);self.paint_controls.setLayout(pr)
        pr.addWidget(label('Pennello','small'));self.brush=QComboBox()
        for name,value in (('Piccolo',8),('Medio',18),('Grande',32)):self.brush.addItem(name,value)
        self.brush.setCurrentIndex(1);self.brush.currentIndexChanged.connect(self.paint_options);pr.addWidget(self.brush)
        self.paint_erase=QCheckBox('Gomma');self.paint_erase.toggled.connect(self.paint_options);pr.addWidget(self.paint_erase);pr.addStretch()
        pr.addWidget(self.action('Azzera zone','clear_blocks',self.clear_blocks,'compact','Cancella le esclusioni dell’oggetto selezionato'));ml.addWidget(self.paint_controls);self.paint_controls.hide();_t.addWidget(self.manipulation);cl.addWidget(tools)
        self.viewport=Viewport();self.viewport.selection.connect(self.select_from_view);self.viewport.moved.connect(self.move_from_view);self.viewport.transformed.connect(self.transform_from_view);self.viewport.gesture_started.connect(self.begin_gesture);self.viewport.gesture_finished.connect(self.end_gesture);self.viewport.face.connect(self.face_from_view);self.viewport.imported.connect(self.drop_files);self.viewport.support_painted.connect(self.paint_support);cl.addWidget(self.viewport,1);self.set_tool('move')
        self.layer_card,lc=panel('toolbar',(12,9,12,9),6);r=row();self.layer_name=label('Strato —','heading');r.addWidget(self.layer_name);r.addStretch()
        self.cumulative=QCheckBox('Strati precedenti');self.cumulative.setChecked(True);self.cumulative.toggled.connect(self.preview_options);r.addWidget(self.cumulative)
        self.show_support_model=QCheckBox('Mostra modello');self.show_support_model.setChecked(True);self.show_support_model.toggled.connect(self.preview_options);r.addWidget(self.show_support_model);self.show_support_model.hide()
        self.travels=QCheckBox('Viaggi');self.travels.toggled.connect(self.preview_options);r.addWidget(self.travels);lc.addLayout(r)
        self.slider=QSlider(Qt.Horizontal);self.slider.setRange(1,1);self.slider.valueChanged.connect(self.layer_changed);lc.addWidget(self.slider)
        legend=QGridLayout();legend.setHorizontalSpacing(8);legend.setVerticalSpacing(4);self.role_checks={}
        for i,key in enumerate(('Esterna','Parete','Riempimento','Solido','Supporti','Adesione')):
            w=QCheckBox(key);w.setChecked(True);w.setStyleSheet(f'color:{COLORS[key]};font-size:11px');w.toggled.connect(self.preview_options);self.role_checks[key]=w;legend.addWidget(w,i//3,i%3)
        lc.addLayout(legend);cl.addWidget(self.layer_card);self.layer_card.hide()
        self.hint=label('Trascina il modello per spostarlo · sfondo per orbitare · Maiusc + trascina per panoramica · frecce ±1 mm','small',True);cl.addWidget(self.hint)
        # Right inspector with persistent action footer
        right,rl=panel('inspector',(13,12,13,12),9);right.setMinimumWidth(320);right.setMaximumWidth(430);split.addWidget(right)
        self.settings_panel=SettingsPanel();self.settings_panel.modified.connect(self.settings_changed);rl.addWidget(self.settings_panel,1)
        rl.addWidget(divider());self.slice_btn=self.action('Esegui slicing','slice',self.start_slice,'primary','Ctrl+R');self.slice_btn.setMinimumHeight(37);rl.addWidget(self.slice_btn)
        rl.addWidget(self.action('Verifica supporti','check_support',self.check_support,'compact','Isola i supporti del G-code effettivo, senza avviare la stampa'))
        rl.addWidget(self.action('Confronta orientamenti','orientations',self.compare_orientations,'compact','Confronta fino a tre orientamenti con slicing reale e quantità di supporto'))
        self.progress=QProgressBar();self.progress.setRange(0,0);self.progress.setTextVisible(False);self.progress.hide();rl.addWidget(self.progress)
        self.cancel_btn=self.action('Annulla operazione','cancel',self.cancel_work,'compact');self.cancel_btn.hide();rl.addWidget(self.cancel_btn)
        split.setSizes([225,690,340]);split.setStretchFactor(0,0);split.setStretchFactor(1,1);split.setStretchFactor(2,0)
        footer,fl=panel('toolbar',(12,10,12,10),4);r=row(10)
        self.status=label('Importa un modello per iniziare.','muted',True);r.addWidget(self.status,1)
        self.stats={}
        for key,name in (('estimate','Tempo stimato'),('filament','Filamento'),('weight','Peso'),('cost','Costo')):
            box,b=panel('stat',(11,5,11,5),0);b.addWidget(label(name,'small'));v=label('—','heading');b.addWidget(v);self.stats[key]=v;r.addWidget(box)
        r.addWidget(self.action('Esporta G-code','export',self.export_dialog,'compact'))
        r.addWidget(self.action('Stampa USB','print',self.print_job,'amber'));fl.addLayout(r);outer.addWidget(footer)
        self.model_btn.setChecked(True)
    def set_status(self,s):
        self.status.setText(s);self.notice.emit(s)
    def error(self,err):
        self.set_status('Operazione non riuscita.');QMessageBox.warning(self,'Heretic 3D',str(err))
    def refresh(self):
        editing=not self.working and not self.printing and not self.closed
        selected=self.selected in range(len(self.objects));has=bool(self.objects);result=self.result is not None
        states={'import':editing,'open':editing,'save':editing and has,'arrange':editing and has,'duplicate':editing and selected,'fit':editing and selected,'delete':editing and selected,'reset':editing and selected,'center':editing and selected,'rotate90':editing and selected,'undo':editing and bool(self.history),'redo':editing and bool(self.future),'move':editing,'rotate':editing,'scale':editing,'orbit':True,'block':editing and has,'clear_blocks':editing and selected and bool(self.objects[self.selected].blocked),'check_support':editing and has and self.settings_panel.widgets['support'].isChecked(),'actual_support':result,'orientations':editing and len(self.objects)==1 and self.settings_panel.widgets['support'].isChecked(),'slice':editing and has,'cancel':(self.working and self.work_kind in ('slice','orientations')) or (not self.working and self.auto_state in ('pending','running')),'export':editing and result,'print':editing and result,'model':True,'preview':result,'iso':True,'top':True,'zoom':True}
        for key,b in self.buttons.items():b.setEnabled(states[key])
        self.settings_panel.setEnabled(editing);self.list.setEnabled(editing)
        self.viewport.editable=editing and self.viewport.mode=='model'
        self.analysis.setEnabled(editing and has and self.viewport.tool!='block')
        for w in self.transforms.values():w.setEnabled(editing and selected)
        auto_busy=not self.working and self.auto_state in ('pending','running')
        self.progress.setVisible(self.working or auto_busy);self.cancel_btn.setVisible((self.working and self.work_kind in ('slice','orientations')) or auto_busy)
        self.cancel_btn.setText('Annulla anteprima' if auto_busy else 'Annulla operazione')
        self.update_analysis_info()
        self.empty.setVisible(not has);self.count.setText(str(len(self.objects)))
        self.changed.emit()
    def set_printing(self,busy):
        if self.printing!=busy:
            self.printing=busy
            if busy:self.stop_auto_preview()
            else:self.schedule_auto_preview()
            self.refresh()
    def settings(self):return self.settings_panel.settings()
    def settings_changed(self):
        if not self.working and not self.printing:
            try:settings=self.settings()
            except ValueError as exc:self.invalidate(str(exc));return
            was=self.viewport.support_enabled;self.viewport.support_options(settings)
            if settings.support and not was and self.analysis.currentData()=='solid':self.analysis.setCurrentIndex(self.analysis.findData('support'))
            self.invalidate('Impostazioni modificate. Esegui lo slicing.')
    def invalidate(self,status=None):
        self.stop_auto_preview()
        if self.result:
            r=self.result;self.result=None;self.invalidated.emit(r.job);r.close()
        self.viewport.set_preview(None)
        for w in self.stats.values():w.setText('—')
        self.set_view('model')
        if status:self.set_status(status)
        self.schedule_auto_preview();self.refresh()
    def set_view(self,mode):
        if mode in ('paths','support_paths') and not self.result:return
        old=self.viewport.mode;self.viewport.mode=mode;self.model_btn.setChecked(mode=='model');self.preview_btn.setChecked(mode=='paths');self.actual_support_btn.setChecked(mode=='support_paths')
        self.layer_card.setVisible(mode in ('paths','support_paths'));self.manipulation.setVisible(mode=='model');self.show_support_model.setVisible(mode=='support_paths');self.travels.setVisible(mode=='paths');
        for control in self.role_checks.values():control.setVisible(mode=='paths')
        self.viewport.editable=mode=='model' and not self.working and not self.printing
        self.update_hint()
        if mode=='support_paths' and self.result:
            count=sum(len(l.roles.get('Supporti',()))//4 for l in self.result.preview.layers)
            self.hint.setText(f'Supporti: {self.support_summary(self.result)}'+(' · anteprima parziale' if self.result.preview.truncated else '')+' · Nascondi il modello per controllare le cavità')
        self.viewport.update()
    def sync(self,index=None):
        self._mute=True
        try:
            self.list.clear()
            for i,o in enumerate(self.objects):
                dims=o.dimensions;name=o.asset.name
                item=QListWidgetItem(f'{name}\n{dims[0]:.1f} × {dims[1]:.1f} × {dims[2]:.1f} mm');item.setToolTip(name);self.list.addItem(item)
            self.selected=min(index if index is not None else max(0,self.selected),len(self.objects)-1)
            self.list.setCurrentRow(self.selected);self.sync_transform()
        finally:self._mute=False
        self.viewport.set_objects(self.objects,self.selected)
        try:self.viewport.support_options(self.settings())
        except ValueError:pass
        self.refresh()
    def select(self,i):
        if self._mute:return
        self.selected=i;self.sync_transform();self.viewport.selected=i;self.viewport.update();self.refresh()
    def select_from_view(self,i):
        self.list.setCurrentRow(i)
    def sync_transform(self):
        if not self.selected in range(len(self.objects)):
            self.dimensions.setText('Seleziona un oggetto');return
        o=self.objects[self.selected];self.dimensions.setText(' × '.join(f'{v:.2f}' for v in o.dimensions)+' mm')
        for k,w in self.transforms.items():
            with QSignalBlocker(w):
                if isinstance(w,QCheckBox):w.setChecked(getattr(o,k))
                else:w.setValue(getattr(o,k))
    def record(self):
        if self.gesture_snapshot is not None:return
        self.history.append((tuple(self.objects),self.selected));self.history=self.history[-30:];self.future.clear()
    def begin_gesture(self):
        self.gesture_snapshot=(tuple(self.objects),self.selected);self.stop_auto_preview()
    def end_gesture(self):
        if self.gesture_snapshot is not None and tuple(self.objects)!=self.gesture_snapshot[0]:
            self.history.append(self.gesture_snapshot);self.history=self.history[-30:];self.future.clear()
        self.gesture_snapshot=None;self.sync(self.selected);self.schedule_auto_preview();self.refresh()
    def undo(self):
        if not self.history:return
        self.future.append((tuple(self.objects),self.selected));objs,index=self.history.pop();self.objects=list(objs);self.sync(index);self.invalidate('Modifica annullata.')
    def redo(self):
        if not self.future:return
        self.history.append((tuple(self.objects),self.selected));objs,index=self.future.pop();self.objects=list(objs);self.sync(index);self.invalidate('Modifica ripristinata.')
    def set_tool(self,key):
        previous=self.viewport.tool;self.viewport.set_tool(key);self.paint_controls.setVisible(key=='block')
        if key=='block':self.analysis.setCurrentIndex(self.analysis.findData('overhang'))
        elif previous=='block' and self.settings_panel.widgets['support'].isChecked():self.analysis.setCurrentIndex(self.analysis.findData('support'))
        self.analysis.setEnabled(key!='block' and bool(self.objects) and not self.working and not self.printing)
        for k,b in self.tool_buttons.items():b.setChecked(k==key)
        self.update_hint()
    def update_hint(self):
        if not hasattr(self,'hint'):return
        if self.viewport.mode=='support_paths':self.hint.setText('Percorsi effettivi · togli Mostra modello per vedere le zone interne · scorri gli strati');return
        if self.viewport.mode=='paths':self.hint.setText('Rotella: zoom · trascina: orbita · deseleziona un colore per isolare il percorso');return
        hints={'move':'Trascina modello o frecce X/Y per spostarlo · frecce tastiera ±1 mm (Maiusc ±5 mm)','rotate':'Trascina orizzontalmente per ruotare Z · rotazioni XYZ precise a sinistra','scale':'Trascina su/giù per scalare uniformemente · valore preciso a sinistra','orbit':'Trascina per orbitare · Maiusc + trascina per panoramica · rotella per zoom','block':'Dipingi con il tasto sinistro: viola = supporti esclusi. Tasto destro: orbita. Gomma: riabilita le superfici'}
        self.hint.setText(hints[self.viewport.tool]+('' if self.viewport.tool=='block' else ' · Clic destro: appoggia faccia'))
    def paint_options(self,*_):
        if hasattr(self,'viewport'):
            self.viewport.paint_radius=self.brush.currentData();self.viewport.paint_erase=self.paint_erase.isChecked();self.viewport.update()
    def paint_support(self,index,faces,erase):
        if self.working or self.printing or index not in range(len(self.objects)):return
        obj=self.objects[index];blocked=obj.blocked.difference(faces) if erase else obj.blocked.union(faces)
        if blocked==obj.blocked:return
        self.record();self.objects[index]=obj.move(blocked=frozenset(blocked));self.sync(index);self.invalidate(f'{len(blocked)} facce escluse · ricalcola i supporti.')
    def clear_blocks(self):
        if self.selected in range(len(self.objects)):
            self.paint_support(self.selected,tuple(self.objects[self.selected].blocked),True)
    def analysis_changed(self,*_):
        if not hasattr(self,'viewport'):return
        mode=self.analysis.currentData();self.viewport.set_analysis(mode)
        if mode=='support':self.schedule_auto_preview()
        elif self.auto_show is None:self.stop_auto_preview()
        self.refresh()
    def support_summary(self,result):
        mm=result.preview.support_filament_mm
        return f'{mm/1000:.2f} m · {mm*math.pi*(1.75/2)**2*self.settings().density/1000:.2f} g'
    def update_analysis_info(self):
        if not hasattr(self,'analysis_info') or not hasattr(self,'viewport'):return
        mode=self.analysis.currentData();message=''
        if mode=='overhang' and self.objects:message=f'Sbalzi evidenziati in rosso · soglia {self.viewport.support_angle}°'
        elif mode=='support' and self.objects:
            if not self.settings_panel.widgets['support'].isChecked():message='Supporti disattivati nelle impostazioni.'
            elif self.result:message='Supporti effettivi · '+self.support_summary(self.result)+(' · anteprima parziale' if self.result.preview.truncated else '')
            elif self.auto_state in ('pending','running'):message='Calcolo supporti effettivi in corso…'
            elif self.auto_state:message=self.auto_state
            else:message='Anteprima non calcolata. Premi Verifica supporti.'
        self.analysis_info.setToolTip(message)
        message=' '.join(message.split())
        self.analysis_info.setText(message[:147]+'…' if len(message)>148 else message);self.analysis_info.setVisible(bool(message))
    def stop_auto_preview(self):
        self.auto_generation+=1;self.auto_cancel.set();self.auto_running_generation=None;self.auto_show=None;self.auto_state=''
        if hasattr(self,'auto_timer'):self.auto_timer.stop()
    def schedule_auto_preview(self):
        if not hasattr(self,'auto_timer') or self.closed or self.working or self.printing or self.result or self.gesture_snapshot is not None:return
        if not self.objects or self.analysis.currentData()!='support' or not self.settings_panel.widgets['support'].isChecked():return
        if self.auto_running_generation==self.auto_generation:return
        self.auto_state='pending';self.auto_timer.start(950);self.update_analysis_info()
    def start_auto_preview(self):
        if self.closed or self.working or self.printing or self.result or self.gesture_snapshot is not None or not self.objects or self.analysis.currentData()!='support':return
        if self.auto_worker is not None and self.auto_worker.is_alive():
            self.auto_timer.start(180);return
        try:
            settings=self.settings()
            if not settings.support:return
            validate_scene(self.objects,settings)
            if not find_engine():raise ValueError('Motore CLI non disponibile.')
        except Exception as exc:
            self.auto_state=str(exc);self.refresh();return
        generation=self.auto_generation;objects=tuple(self.objects);cancel=threading.Event();self.auto_cancel=cancel
        self.auto_running_generation=generation;self.auto_state='running';self.refresh()
        def run():
            result=None;error=None
            try:result=slice_scene(objects,settings,cancel)
            except Exception as exc:error=str(exc)
            if cancel.is_set() or self.closed:
                if result:result.close()
                return
            self.events.put(('auto_slice',(generation,objects,settings,result,error)))
        self.auto_worker=threading.Thread(target=run,daemon=True);self.auto_worker.start()
    def accept_slice(self,data,view=None,announce=False):
        self.result=data;self.viewport.set_preview(data.preview)
        self.slider.setRange(1,max(1,len(data.preview.layers)));self.slider.setValue(self.slider.maximum());self.layer_changed(self.slider.value())
        for key in self.stats:self.stats[key].setText(str(getattr(data,key)))
        if announce:self.job_ready.emit(data.job)
        if view:self.set_view(view)
        self.set_status(('G-code pronto.' if announce else 'Supporti effettivi pronti · G-code aggiornato.')+(' Anteprima parziale.' if data.preview.truncated else ''));self.refresh()
    def transform_changed(self,*_):
        if self._mute or self.printing or self.working or self.selected not in range(len(self.objects)):return
        values={k:w.isChecked() if isinstance(w,QCheckBox) else w.value() for k,w in self.transforms.items()}
        try:
            new=self.objects[self.selected].move(**values);self.record();self.objects[self.selected]=new;self.sync(self.selected);self.invalidate('Trasformazione applicata.')
        except Exception as exc:self.error(exc)
    def transform_from_view(self,i,values):
        if self.working or self.printing or i not in range(len(self.objects)):return
        self.record();self.objects[i]=self.objects[i].move(**values);self.selected=i;self.sync_transform();self.viewport.set_objects(self.objects,i)
        self.invalidate('Trasformazione modificata.')
    def move_from_view(self,i,x,y):
        self.transform_from_view(i,{'x':max(-300,min(450,x)),'y':max(-300,min(450,y))})
    def face_from_view(self,i,j):
        if self.working or self.printing:return
        try:new=lay_face(self.objects[i],j);self.record();self.objects[i]=new;self.sync(i);self.invalidate('Faccia appoggiata al piano.')
        except Exception as exc:self.error(exc)
    def auto_arrange(self):
        try:new=arrange(self.objects,self.settings());self.record();self.objects=new;self.sync();self.invalidate('Oggetti disposti sul piano.')
        except Exception as exc:self.error(exc)
    def duplicate(self):
        if self.selected not in range(len(self.objects)):return
        try:new=arrange(self.objects+[self.objects[self.selected].move()],self.settings());self.record();self.objects=new;self.sync(len(self.objects)-1);self.invalidate('Oggetto duplicato.')
        except Exception as exc:self.error(exc)
    def delete(self):
        if self.selected in range(len(self.objects)):self.record();self.objects.pop(self.selected);self.sync();self.invalidate('Oggetto rimosso.')
    def fit(self):
        if self.selected in range(len(self.objects)):
            try:new=fit_object(self.objects[self.selected],self.settings());self.record();self.objects[self.selected]=new;self.sync();self.invalidate('Oggetto adattato al piano.')
            except Exception as exc:self.error(exc)
    def center(self):
        if self.selected in range(len(self.objects)):self.record();self.objects[self.selected]=self.objects[self.selected].move(x=75,y=75);self.sync();self.invalidate('Oggetto centrato sul piatto.')
    def rotate90(self):
        if self.selected in range(len(self.objects)):self.record();o=self.objects[self.selected];self.objects[self.selected]=o.move(rz=(o.rz+90)%360);self.sync();self.invalidate('Rotazione di 90° applicata.')
    def reset(self):
        if self.selected in range(len(self.objects)):self.record();self.objects[self.selected]=self.objects[self.selected].move(x=75,y=75,scale=100,rx=0,ry=0,rz=0,mirror_x=False,mirror_y=False);self.sync();self.invalidate('Trasformazioni ripristinate.')
    def import_dialog(self):
        paths,_=QFileDialog.getOpenFileNames(self,'Importa modelli 3D',start_dir(),'Modelli 3D (*.stl *.STL *.obj *.OBJ *.3mf *.3MF);;Tutti i file (*)')
        if paths:remember_dir(paths[0]);self.import_paths(paths)
    def drop_files(self,paths):
        if len(paths)==1 and Path(paths[0]).suffix.lower() in ('.heretic3d','.blasfemia'):self.open_path(paths[0])
        elif len(paths)==1 and Path(paths[0]).suffix.lower() in ('.gcode','.gco','.g'):self.external_job.emit(paths[0])
        else:self.import_paths(paths)
    def import_paths(self,paths):
        if self.working or self.printing:return
        try:settings=self.settings()
        except Exception as exc:self.error(exc);return
        prior=list(self.objects)
        def run():
            new=list(prior)
            for path in paths:
                assets=read_3mf(path) if Path(path).suffix.lower()=='.3mf' else [read_asset(path)]
                new.extend(Placed(asset) for asset in assets)
                if len(new)>MAX_OBJECTS or sum(o.asset.count for o in new)>MAX_TRIANGLES:raise ValueError('Piano troppo complesso.')
            try:return arrange(new,settings),True
            except ValueError:return new,False
        self.work('import',run,'Importazione modelli…')
    def open_dialog(self):
        path,_=QFileDialog.getOpenFileName(self,'Apri progetto',start_dir(),'Progetto Heretic 3D (*.heretic3d *.blasfemia)')
        if path:remember_dir(path);self.open_path(path)
    def open_path(self,path):
        if self.working or self.printing:return
        self.work('project',lambda:(load_project(path,Settings),path),'Apertura progetto…')
    def save_dialog(self):
        path,_=QFileDialog.getSaveFileName(self,'Salva progetto',self.project_path or str(Path(start_dir())/'Progetto.heretic3d'),'Progetto Heretic 3D (*.heretic3d *.blasfemia)')
        if not path:return
        if Path(path).suffix.lower() not in ('.heretic3d','.blasfemia'):path+='.heretic3d'
        remember_dir(path);self.save_to(path)
    def save_to(self,path):
        if not self.objects or self.working or self.printing:return
        try:settings=self.settings()
        except Exception as exc:self.error(exc);return
        objs=tuple(self.objects);self.work('saved',lambda:(save_project(path,objs,settings),path)[1],'Salvataggio progetto…')
    def compare_orientations(self):
        if self.working or self.printing or len(self.objects)!=1:return
        try:settings=self.settings();validate_scene(self.objects,settings)
        except Exception as exc:self.error(exc);return
        from .orientation import compare_orientations
        obj=self.objects[0]
        self.work('orientations',lambda:compare_orientations(obj,settings,self.cancel),'Confronto supporti e appoggio · fino a tre slicing…')
    def show_orientation_trials(self,trials,errors):
        try:
            ranked=sorted(trials,key=lambda t:(t.result.preview.support_filament_mm,-t.contact))
            metric=lambda trial:f'{trial.label} · {self.support_summary(trial.result)} supporti · appoggio {trial.contact:.0f} mm² · {trial.result.estimate}'
            labels=[metric(t)+(' · meno supporti' if i==0 else '') for i,t in enumerate(ranked)]
            title='Confronto orientamenti'
            message='Slicing reale: scegli un orientamento per esaminarne i supporti.\nIl primo usa meno filamento di supporto tra quelli provati.\nVerifica appoggio, resistenza e cavità prima di stampare.'
            if errors:message+=f' ({len(errors)} prove non riuscite.)'
            choice,ok=QInputDialog.getItem(self,title,message,labels,0,False)
            if not ok:
                self.set_status('Orientamento invariato.');self.schedule_auto_preview();return
            trial=ranked[labels.index(choice)]
            if trial.placed is not self.objects[0]:
                self.record();self.objects=[trial.placed];self.sync(0)
            self.invalidate('Orientamento selezionato.');self.stop_auto_preview()
            self.accept_slice(trial.result,'support_paths',announce=True);self.viewport.fit()
            trials=[t for t in trials if t is not trial]
        finally:
            for t in trials:t.close()
    def check_support(self):
        self.start_slice(support_only=True)
    def start_slice(self,support_only=False):
        if self.working or self.printing or not self.objects:return
        view='support_paths' if support_only else 'paths'
        if self.result:
            self.job_ready.emit(self.result.job);self.set_view(view);self.set_status('G-code pronto.');return
        if self.auto_running_generation==self.auto_generation and self.auto_state=='running':
            self.auto_show=view;self.set_status('Attendi il calcolo già in corso…');return
        try:settings=self.settings();validate_scene(self.objects,settings)
        except Exception as exc:self.error(exc);return
        if not find_engine():self.error('Motore di slicing non installato. Completa l’installazione.');return
        self.invalidate();self._support_only=bool(support_only);objs=tuple(self.objects);self.work('slice',lambda:slice_scene(objs,settings,self.cancel),'Generazione percorsi…')
    def work(self,kind,fn,status):
        self.stop_auto_preview();prior=self.auto_worker
        self.working=True;self.work_kind=kind;self.cancel=threading.Event();self.set_status(status);self.refresh()
        def run():
            try:
                if prior is not None and prior.is_alive():prior.join()
                value=fn()
                if (self.cancel.is_set() or self.closed) and kind in ('slice','orientations'):
                    if kind=='slice':value.close()
                    else:
                        for trial in value[0]:trial.close()
                    raise ValueError('Operazione annullata.')
                self.events.put((kind,value))
            except Exception as exc:self.events.put(('error',str(exc)))
        self.worker=threading.Thread(target=run,daemon=True);self.worker.start()
    def cancel_work(self):
        if not self.working:
            self.stop_auto_preview();self.analysis.setCurrentIndex(self.analysis.findData('overhang'));self.refresh();return
        self.cancel.set();self.cancel_btn.setEnabled(False);self.set_status('Annullamento…')
    def drain(self):
        while True:
            try:kind,data=self.events.get_nowait()
            except queue.Empty:break
            if kind=='auto_slice':
                generation,objects,settings,result,error=data
                valid=not self.closed and not self.working and not self.printing and generation==self.auto_generation and tuple(self.objects)==objects
                if valid:
                    try:valid=self.settings()==settings
                    except ValueError:valid=False
                if not valid:
                    if result:result.close()
                    continue
                view=self.auto_show;self.auto_running_generation=None;self.auto_show=None;self.auto_state=error or ''
                if result:self.accept_slice(result,view,announce=bool(view))
                else:self.set_status('Anteprima supporti non riuscita.');self.refresh()
                continue
            self.working=False;self.work_kind=None
            if self.closed:
                if kind=='slice':data.close()
                elif kind=='orientations':
                    for trial in data[0]:trial.close()
                continue
            if kind=='import':
                self.record();self.objects,arranged=data;self.sync(len(self.objects)-1);self.invalidate('Modelli importati.' if arranged else 'Disponi manualmente gli oggetti: spazio insufficiente.')
            elif kind=='project':
                (self.objects,settings),self.project_path=data;self.history.clear();self.future.clear();self.settings_panel.apply(settings);self.sync(0)
                if settings.support and self.viewport.tool!='block':self.analysis.setCurrentIndex(self.analysis.findData('support'))
                self.invalidate('Progetto caricato.')
            elif kind=='saved':self.project_path=data;self.set_status('Progetto salvato: '+Path(data).name);self.schedule_auto_preview()
            elif kind=='orientations' and not self.cancel.is_set():
                self.show_orientation_trials(*data)
            elif kind=='slice' and not self.cancel.is_set():
                self.accept_slice(data,'support_paths' if self._support_only else 'paths',announce=True)
            else:
                if kind=='slice':data.close();data='Slicing annullato.'
                elif kind=='orientations':
                    for trial in data[0]:trial.close()
                    data='Confronto annullato.'
                if 'annullat' in str(data).lower():self.set_status(str(data))
                else:self.error(data)
            self.refresh()
    def layer_changed(self,n):
        if self.result and self.result.preview.layers:
            n=max(1,min(n,len(self.result.preview.layers)));self.viewport.layer=n-1
            self.layer_name.setText(f'Strato {n} / {len(self.result.preview.layers)}  ·  Z {self.result.preview.layers[n-1].z:.2f} mm');self.viewport.update()
    def preview_options(self,*_):
        self.viewport.show_support_model=self.show_support_model.isChecked();self.viewport.cumulative=self.cumulative.isChecked();self.viewport.show_travel=self.travels.isChecked();self.viewport.hidden_roles={key for key,w in self.role_checks.items() if not w.isChecked()};self.viewport.update()
    def export_dialog(self):
        if not self.result:return
        path,_=QFileDialog.getSaveFileName(self,'Esporta G-code',str(Path(start_dir())/self.result.job.path.name),'G-code (*.gcode *.gco)')
        if path:
            if Path(path).suffix.lower() not in ('.gcode','.gco','.g'):path+='.gcode'
            remember_dir(path);self.export_to(path)
    def export_to(self,path):
        if self.result:
            try:self.result.export(path);self.set_status('G-code esportato: '+Path(path).name)
            except Exception as exc:self.error(exc)
    def print_job(self):
        if self.result and not self.printing:self.request_print.emit(self.result.job)
    def shutdown(self):
        self.closed=True;self.cancel.set();self.stop_auto_preview()
        if self.result:self.result.close();self.result=None
        self.drain()
