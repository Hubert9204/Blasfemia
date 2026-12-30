"""Multi-object preparation, native projects, advanced profiles and layer preview."""
from __future__ import annotations
import math
import queue
import threading
import tkinter as tk
from tkinter import ttk,filedialog,messagebox,simpledialog
from pathlib import Path
import numpy as np
from .slicer import Settings,slice_scene,find_engine,BED
from .scene import Placed,read_asset,arrange,validate_scene,save_project,load_project,lay_face,fit_object,MAX_OBJECTS,MAX_TRIANGLES
from .three_mf import read_3mf
from .profiles import BUILTINS,load_profiles,save_profile
from .toolpaths import COLORS

BG='#161a21';PANEL='#202630';INK='#11161d';TEXT='#e9edf4';MUTED='#a8b4c3';ORANGE='#f5a657'
# (label, key, conversion or enum choices). All options are wired into the engine.
GROUPS={
'Qualità':[
 ('Altezza strato (mm)','layer',float),('Primo strato (mm)','first_layer',float),
 ('Pareti','walls',int),('Strati superiori','top_layers',int),('Strati inferiori','bottom_layers',int),
 ('Riempimento (%)','infill',int),('Motivo riempimento','infill_pattern',('gyroid','rectilinear','grid','honeycomb','cubic','triangles','concentric','lightning','adaptivecubic')),
 ('Generatore pareti','wall_generator',('arachne','classic')),('Posizione cucitura','seam',('aligned','nearest','rear','random')),
 ('Larghezza linea (mm)','extrusion_width',float),('Stiratura superfici','ironing',bool),
 ('Trama superficie sopra','top_pattern',('monotonic','monotoniclines','rectilinear','concentric','hilbertcurve')),
 ('Trama superficie sotto','bottom_pattern',('monotonic','monotoniclines','rectilinear','concentric','hilbertcurve')),
 ('Angolo riempimento (°)','fill_angle',int),('Sovrapposizione infill (%)','infill_overlap',int),
 ('Compensazione XY (mm)','xy_comp',float),('Comp. primo strato (mm)','elephant_foot',float),
 ('Parete esterna prima','outer_first',bool),('Pareti extra','extra_perimeters',bool)],
'Velocità':[
 ('Stampa max (mm/s)','speed',float),('Parete esterna (mm/s)','outer_speed',float),
 ('Riempimento (mm/s)','infill_speed',float),('Primo strato (mm/s)','first_speed',float),
 ('Spostamenti (mm/s)','travel',float),('Retrazione (mm)','retraction',float),('Retrazione (mm/s)','retract_speed',float),('Z-hop (mm)','z_hop',float),('Pulizia in retrazione','wipe',bool),
 ('Velocità ponti (mm/s)','bridge_speed',float),('Evita passaggi su pareti','avoid_crossing',bool),
 ('Retrazione: viaggio minimo','retract_min_travel',float),('Retrai solo oltre pareti','retract_crossing_only',bool)],
'Materiale':[
 ('Ugello (°C)','temperature',int),('Primo strato (°C)','first_temperature',int),('Ventola pezzo (%)','fan',int),('Flusso (%)','flow',float),('Densità (g/cm³)','density',float),('Prezzo (€/kg)','price_kg',float),('Flusso ponti (%)','bridge_flow',int),('Tempo minimo strato (s)','min_layer_time',int),('Limite portata (mm³/s)','volumetric_limit',float)],
'Supporti':[
 ('Genera supporti','support',bool),('Tipo supporti','support_style',('grid','snug','organic')),('Solo dal piano','support_buildplate_only',bool),('Angolo (0 = auto)','support_threshold',int),('Distanza Z (mm)','support_gap',float),('Spaziatura (mm)','support_spacing',float),('Brim (mm)','brim',float),('Linee skirt','skirts',int),('Distanza skirt (mm)','skirt_distance',float),
 ('Strati interfaccia','support_interface_layers',int),('Spaziatura interfaccia (mm)','support_interface_spacing',float),
 ('Tipo brim','brim_type',('outer_only','inner_only','outer_and_inner')),('Distanza brim (mm)','brim_gap',float)]
}
FIELDS=[x for fields in GROUPS.values() for x in fields]
TRANS=(('X','x'),('Y','y'),('Scala %','scale'),('Rot. X°','rx'),('Rot. Y°','ry'),('Rot. Z°','rz'))

class PreparePanel(ttk.Frame):
    def __init__(self,parent,on_job,on_invalidate,on_print,on_monitor,on_log):
        super().__init__(parent,padding=10)
        self.on_job=on_job;self.on_invalidate=on_invalidate;self.on_print=on_print;self.on_monitor=on_monitor;self.on_log=on_log
        self.objects=[];self.selected=None;self.result=None;self.working=False;self.printing=False
        self.work_thread=None;self.work_kind=None;self.closed=False;self.events=queue.Queue();self.cancel=threading.Event()
        self.vars={};self.buttons={};self.widgets=[];self.transform_widgets=[];self.transform={};self.muted=False
        self.view=tk.StringVar(value='model');self.status=tk.StringVar(value='Importa uno o più modelli STL / OBJ / 3MF.')
        self.model_info=tk.StringVar(value='Nessun modello');self.result_info=tk.StringVar(value='Nessun G-code generato')
        self.preset=tk.StringVar(value='PLA • Equilibrato');self.layer_number=tk.DoubleVar(value=1);self.layer_info=tk.StringVar(value='—')
        self.show_travel=tk.BooleanVar(value=False);self.yaw=math.radians(-38);self.pitch=math.radians(33);self.zoom=1.;self.drag=None;self.drag_kind=None;self.top_mapping=None
        self.build();self.refresh();self.after(80,self.drain)

    def button(self,parent,text,key,fn,primary=False):
        b=ttk.Button(parent,text=text,command=fn,style='PrepPrimary.TButton' if primary else 'Prep.TButton');self.buttons[key]=b;return b
    def build(self):
        style=ttk.Style(self)
        style.configure('Prep.TButton',padding=(7,4),width=0)
        style.configure('PrepPrimary.TButton',padding=(7,4),width=0,background='#357d69',foreground='white')
        style.map('PrepPrimary.TButton',background=[('active','#449981'),('disabled','#282e38')])
        style.configure('Prep.TNotebook.Tab',padding=(8,5))
        self.columnconfigure(0,weight=1);self.columnconfigure(1,weight=0);self.rowconfigure(0,weight=1)
        left=ttk.Frame(self,style='Card.TFrame',padding=9);left.grid(row=0,column=0,sticky='nsew',padx=(0,8))
        r=ttk.Frame(left,style='Card.TFrame');r.pack(fill='x')
        for label,key,fn in [('Importa modelli','import',self.import_stl),('Apri progetto','open_project',self.open_project),('Salva','save_project',self.save_project)]:
            self.button(r,label,key,fn,key=='import').pack(side='left',padx=(0,4))
        ttk.Label(left,textvariable=self.model_info,style='Card.TLabel').pack(anchor='w',pady=4)
        self.preview=tk.Canvas(left,bg=INK,highlightthickness=0,height=160,width=350);self.preview.pack(fill='both',expand=True)
        self.preview.bind('<Configure>',lambda _:self.draw());self.preview.bind('<ButtonPress-1>',self.press);self.preview.bind('<B1-Motion>',self.orbit);self.preview.bind('<ButtonRelease-1>',self.release);self.preview.bind('<Button-3>',self.face_menu)
        self.preview.bind('<MouseWheel>',lambda e:self.zoom_by(1.15 if e.delta>0 else 1/1.15));self.preview.bind('<Button-4>',lambda _:self.zoom_by(1.15));self.preview.bind('<Button-5>',lambda _:self.zoom_by(1/1.15))
        r=ttk.Frame(left,style='Card.TFrame');r.pack(fill='x',pady=4)
        for label,key,fn in [('Modello','model',lambda:self.set_view('model')),('Strati','paths',lambda:self.set_view('paths')),('Dall’alto','top',lambda:self.camera(0,90)),('3D','iso',lambda:self.camera(-38,33)),('−','zoom_out',lambda:self.zoom_by(1/1.15)),('+','zoom_in',lambda:self.zoom_by(1.15))]:
            self.button(r,label,key,fn).pack(side='left',padx=(0,3))
        self.layer_box=ttk.Frame(left,style='Card.TFrame')
        self.layer_box.pack(fill='x')
        line=ttk.Frame(self.layer_box,style='Card.TFrame');line.pack(fill='x')
        ttk.Label(line,textvariable=self.layer_info,style='Card.TLabel').pack(side='left')
        self.layer_slider=ttk.Scale(line,from_=1,to=1,variable=self.layer_number,command=lambda _:self.draw());self.layer_slider.pack(side='left',fill='x',expand=True,padx=8)
        tk.Checkbutton(line,text='Viaggi',variable=self.show_travel,command=self.draw,bg=PANEL,fg=TEXT,selectcolor=INK,activebackground=PANEL,activeforeground=TEXT,highlightthickness=0).pack(side='right')
        legend=ttk.Frame(self.layer_box,style='Card.TFrame');legend.pack(fill='x')
        for key in ('Esterna','Parete','Riempimento','Solido','Supporti','Adesione'):
            tk.Label(legend,text=key,bg=PANEL,fg=COLORS[key],font=('Sans',8)).pack(side='left',padx=3)
        self.layer_box.pack_forget()
        r=ttk.Frame(left,style='Card.TFrame');r.pack(fill='x',pady=3);self.object_bar=r
        for label,key,fn in [('Disponi','arrange',self.auto_arrange),('Duplica','duplicate',self.duplicate),('Elimina','delete',self.delete),('Adatta','fit',self.fit),('Reset','reset',self.reset)]:
            self.button(r,label,key,fn).pack(side='left',padx=(0,4))
        editor=ttk.Frame(left,style='Card.TFrame');editor.pack(fill='x');self.editor=editor
        self.listbox=tk.Listbox(editor,bg=INK,fg=TEXT,selectbackground='#376d61',selectforeground=TEXT,height=3,width=21,exportselection=False,highlightthickness=0)
        self.listbox.pack(side='left',fill='both',expand=True,padx=(0,6));self.listbox.bind('<<ListboxSelect>>',self.select_object)
        form=ttk.Frame(editor,style='Card.TFrame');form.pack(side='right')
        for i,(label,key) in enumerate(TRANS):
            v=tk.StringVar();self.transform[key]=v
            cell=ttk.Frame(form,style='Card.TFrame');cell.grid(row=i//3,column=i%3,sticky='w',padx=2,pady=2)
            ttk.Label(cell,text=label,style='Card.TLabel').pack(anchor='w')
            e=ttk.Entry(cell,textvariable=v,width=6);e.pack();e.bind('<Return>',lambda _:self.apply_transform());self.transform_widgets.append(e)
        for i,key in enumerate(('mirror_x','mirror_y')):
            v=tk.BooleanVar();self.transform[key]=v
            e=ttk.Checkbutton(form,text='Spec. '+key[-1].upper(),variable=v);e.grid(row=2,column=i);self.transform_widgets.append(e)
        self.button(form,'Applica','apply',self.apply_transform,True).grid(row=2,column=2)
        self.result_label=ttk.Label(left,textvariable=self.result_info,style='Card.TLabel',wraplength=590);self.result_label.pack(anchor='w',pady=4)
        right=ttk.Frame(self,style='Card.TFrame',padding=10);right.grid(row=0,column=1,sticky='nsew')
        ttk.Label(right,text='Impostazioni di stampa',style='Heading.TLabel').pack(anchor='w')
        ttk.Label(right,text='Tronxy X1 • PLA • 0,4 mm • Piano freddo',style='Card.TLabel').pack(anchor='w',pady=(4,8))
        r=ttk.Frame(right,style='Card.TFrame');r.pack(fill='x')
        self.preset_combo=ttk.Combobox(r,textvariable=self.preset,state='readonly',width=22);self.preset_combo.pack(side='left',fill='x',expand=True);self.preset_combo.bind('<<ComboboxSelected>>',lambda _:self.choose_profile());self.widgets.append((self.preset_combo,'readonly'))
        self.button(r,'Salva preset','save_preset',self.store_profile).pack(side='right',padx=(4,0));self.update_profiles()
        # Reserve the action controls before allowing settings to expand.
        self.bar=ttk.Progressbar(right,mode='indeterminate');self.bar.pack(side='bottom',fill='x',pady=4)
        r=ttk.Frame(right,style='Card.TFrame');r.pack(side='bottom',fill='x')
        self.button(r,'Esegui slicing','slice',self.start_slice,True).pack(side='left',fill='x',expand=True)
        self.button(r,'Annulla','cancel',self.cancel_slice).pack(side='right',padx=(4,0))
        ttk.Label(right,text='Ventola pezzo ≠ dissipatore. Max 210 °C.',style='Card.TLabel',wraplength=360).pack(side='bottom',anchor='w',pady=3)
        tabs=ttk.Notebook(right,style='Prep.TNotebook');tabs.pack(fill='both',expand=True,pady=5)
        defaults=Settings()
        for title,fields in GROUPS.items():
            page=ttk.Frame(tabs,style='Card.TFrame');tabs.add(page,text=title)
            canvas=tk.Canvas(page,bg=PANEL,highlightthickness=0,width=330,height=255)
            scroll=ttk.Scrollbar(page,orient='vertical',command=canvas.yview);scroll.pack(side='right',fill='y')
            canvas.pack(side='left',fill='both',expand=True);canvas.configure(yscrollcommand=scroll.set)
            form=ttk.Frame(canvas,padding=6,style='Card.TFrame');window=canvas.create_window(0,0,anchor='nw',window=form)
            form.bind('<Configure>',lambda e,c=canvas:c.configure(scrollregion=c.bbox('all')))
            canvas.bind('<Configure>',lambda e,c=canvas,i=window:c.itemconfigure(i,width=e.width))
            def wheel(e,c=canvas):
                c.yview_scroll(-1 if getattr(e,'num',0)==4 or getattr(e,'delta',0)>0 else 1,'units');return 'break'
            for widget in (canvas,form):
                for event in ('<MouseWheel>','<Button-4>','<Button-5>'):widget.bind(event,wheel)
            form.columnconfigure(1,weight=1)
            for i,(label,key,kind) in enumerate(fields):
                value=getattr(defaults,key);v=tk.BooleanVar(value=value) if kind is bool else tk.StringVar(value=str(value));self.vars[key]=v
                label_widget=ttk.Label(form,text=label,style='Card.TLabel');label_widget.grid(row=i,column=0,sticky='w',pady=1,padx=(0,8))
                if kind is bool:e=ttk.Checkbutton(form,variable=v);state='normal'
                elif isinstance(kind,tuple):e=ttk.Combobox(form,textvariable=v,values=kind,width=13,state='readonly');state='readonly'
                else:e=ttk.Entry(form,textvariable=v,width=10);state='normal'
                e.grid(row=i,column=1,sticky='ew',pady=1);self.widgets.append((e,state));v.trace_add('write',lambda *args:self.settings_changed())
                for widget in (label_widget,e):
                    for event in ('<MouseWheel>','<Button-4>','<Button-5>'):widget.bind(event,wheel)
        bottom=ttk.Frame(self);bottom.grid(row=1,column=0,columnspan=2,sticky='ew',pady=(8,0))
        ttk.Label(bottom,textvariable=self.status,wraplength=450).pack(side='left',fill='x',expand=True)
        for label,key,fn in [('Stampa via USB','print',self.print_result),('Esporta G-code','export',self.export),('Controllo stampa','monitor',self.on_monitor)]:
            self.button(bottom,label,key,fn,key=='print').pack(side='right',padx=4)
    def get_settings(self):
        values={}
        for label,key,kind in FIELDS:
            raw=self.vars[key].get()
            try:values[key]=raw if kind is bool or isinstance(kind,tuple) else kind(raw.strip().replace(',','.'))
            except ValueError:raise ValueError(f'{label}: inserisci un numero valido.') from None
        return Settings(**values).validate()
    def apply_settings(self,settings):
        self.muted=True
        try:
            for k,v in self.vars.items():v.set(getattr(settings,k))
        finally:self.muted=False
    def update_profiles(self):
        try:self.profiles=load_profiles()
        except Exception as exc:self.profiles=dict(BUILTINS);self.on_log(str(exc))
        self.preset_combo.configure(values=tuple(self.profiles))
    def choose_profile(self):
        if self.preset.get() not in self.profiles:return
        self.apply_settings(self.profiles[self.preset.get()]);self.changed('Profilo applicato.')
    def store_profile(self):
        name=simpledialog.askstring('Salva preset','Nome del nuovo preset PLA:',parent=self)
        if not name:return
        try:save_profile(name,self.get_settings());self.update_profiles();self.preset.set(name.strip());self.status.set('Preset salvato.')
        except Exception as exc:self.error(exc)
    def refresh(self):
        editable=not self.working and not self.printing;has=bool(self.objects);selected=self.selected is not None
        for w,state in self.widgets:w.configure(state=state if editable else 'disabled')
        for w in self.transform_widgets:w.configure(state='normal' if editable and selected else 'disabled')
        states={'import':editable,'open_project':editable,'save_project':editable and has,'save_preset':editable,'slice':editable and has,'cancel':self.working and self.work_kind=='slice' and not self.cancel.is_set(),'model':has,'paths':self.result is not None,'export':editable and self.result is not None,'print':editable and self.result is not None,'monitor':True,'arrange':editable and has,'duplicate':editable and selected,'delete':editable and selected,'reset':editable and selected,'fit':editable and selected,'apply':editable and selected,'top':True,'iso':True,'zoom_in':True,'zoom_out':True}
        for key,b in self.buttons.items():b.configure(state='normal' if states[key] else 'disabled')
    def set_printing(self,busy):self.printing=busy;self.refresh()
    def settings_changed(self):
        if not self.muted and not self.working and not self.printing:
            self.preset.set('Personalizzato');self.changed('Impostazioni modificate. Esegui lo slicing.')
    def invalidate(self):
        if self.result:
            r=self.result;self.result=None;self.on_invalidate(r.job);r.close()
        self.result_info.set('Nessun G-code generato');self.view.set('model');self.layer_box.pack_forget();self.restore_editor()
    def changed(self,status):
        self.invalidate();self.status.set(status);self.draw();self.refresh()
    def error(self,exc):
        self.on_log(str(exc));messagebox.showerror('Preparazione',str(exc).splitlines()[0],parent=self)
    def sync_objects(self,selected=None):
        self.listbox.delete(0,'end')
        for i,o in enumerate(self.objects):self.listbox.insert('end',f'{i+1}. {o.asset.name}')
        self.selected=min(selected if selected is not None else 0,len(self.objects)-1) if self.objects else None
        if self.selected is not None:self.listbox.selection_set(self.selected);self.listbox.see(self.selected)
        self.sync_transform()
    def select_object(self,_=None):
        indices=self.listbox.curselection()
        if indices:self.selected=indices[0];self.sync_transform();self.draw();self.refresh()
    def sync_transform(self):
        if self.selected is None:
            self.model_info.set('Nessun modello')
            for k,v in self.transform.items():v.set(False if isinstance(v,tk.BooleanVar) else '')
            return
        o=self.objects[self.selected]
        for k,v in self.transform.items():v.set(getattr(o,k) if isinstance(v,tk.BooleanVar) else f'{getattr(o,k):.5g}')
        self.model_info.set(f'{len(self.objects)} oggetti • Selezionato: '+ ' × '.join(f'{x:.2f}' for x in o.dimensions)+' mm')
    def apply_transform(self):
        if self.selected is None or self.working or self.printing:return
        try:
            changes={k:v.get() if isinstance(v,tk.BooleanVar) else float(v.get().replace(',','.')) for k,v in self.transform.items()}
            self.objects[self.selected]=self.objects[self.selected].move(**changes);self.sync_transform();self.changed('Trasformazione applicata.')
        except Exception as exc:self.error(exc)
    def auto_arrange(self):
        try:self.objects=arrange(self.objects,self.get_settings());self.sync_objects(self.selected);self.changed('Oggetti disposti sul piano.')
        except Exception as exc:self.error(exc)
    def duplicate(self):
        if self.selected is None:return
        try:
            self.objects=arrange(self.objects+[self.objects[self.selected].move()],self.get_settings());self.sync_objects(len(self.objects)-1);self.changed('Oggetto duplicato.')
        except Exception as exc:self.error(exc)
    def delete(self):
        if self.selected is not None:self.objects.pop(self.selected);self.sync_objects(self.selected);self.changed('Oggetto eliminato.')
    def fit(self):
        if self.selected is None or self.working or self.printing:return
        try:
            self.objects[self.selected]=fit_object(self.objects[self.selected],self.get_settings())
            self.sync_transform();self.changed('Oggetto centrato e adattato al piano. Usa Disponi con più oggetti.')
        except Exception as exc:self.error(exc)
    def reset(self):
        if self.selected is not None:
            self.objects[self.selected]=Placed(self.objects[self.selected].asset);self.sync_transform();self.changed('Trasformazioni azzerate. Usa Disponi se necessario.')
    def work(self,kind,fn):
        self.working=True;self.work_kind=kind;self.cancel=threading.Event();self.bar.start(14);self.refresh()
        def run():
            try:
                value=fn()
                if kind=='slice' and (self.cancel.is_set() or self.closed):value.close();raise ValueError('Slicing annullato.')
                self.events.put((kind,value))
            except Exception as exc:self.events.put(('error',str(exc)))
        self.work_thread=threading.Thread(target=run,daemon=True);self.work_thread.start()
    def import_stl(self):
        paths=filedialog.askopenfilenames(filetypes=[('Modelli 3D','*.stl *.STL *.obj *.OBJ *.3mf *.3MF'),('Tutti i file','*')],parent=self)
        if not paths:return
        if len(paths)+len(self.objects)>MAX_OBJECTS:self.error(ValueError('Massimo 24 oggetti.'));return
        try:settings=self.get_settings()
        except Exception as exc:self.error(exc);return
        prior=list(self.objects)
        def run():
            new=list(prior)
            for p in paths:
                assets=read_3mf(p) if Path(p).suffix.lower()=='.3mf' else [read_asset(p)]
                new.extend(Placed(asset) for asset in assets)
                if len(new)>MAX_OBJECTS:raise ValueError('Massimo 24 oggetti.')
            if sum(o.asset.count for o in new)>MAX_TRIANGLES:raise ValueError('Piano troppo complesso.')
            try:return arrange(new,settings),True
            except ValueError:return new,False
        self.status.set('Importazione modelli…');self.work('import',run)
    def open_project(self):
        p=filedialog.askopenfilename(filetypes=[('Progetto Blasfemia','*.blasfemia')],parent=self)
        if p:self.status.set('Apertura progetto…');self.work('project',lambda:load_project(p,Settings))
    def save_project(self):
        try:settings=self.get_settings()
        except Exception as exc:self.error(exc);return
        p=filedialog.asksaveasfilename(defaultextension='.blasfemia',filetypes=[('Progetto Blasfemia','*.blasfemia')],parent=self)
        if p:
            objs=tuple(self.objects);self.status.set('Salvataggio progetto…');self.work('saved',lambda:(save_project(p,objs,settings),Path(p).name)[1])
    def start_slice(self):
        if self.working or self.printing or not self.objects:return
        try:settings=self.get_settings();validate_scene(self.objects,settings)
        except Exception as exc:self.error(exc);return
        if not find_engine():self.error(ValueError('Motore di slicing non installato. Esegui install.sh.'));return
        self.invalidate();objs=tuple(self.objects);self.status.set('Slicing in corso…');self.work('slice',lambda:slice_scene(objs,settings,self.cancel))
    def cancel_slice(self):self.cancel.set();self.status.set('Annullamento…');self.refresh()
    def drain(self):
        if self.closed:return
        while True:
            try:kind,data=self.events.get_nowait()
            except queue.Empty:break
            self.working=False;self.work_thread=None;self.work_kind=None;self.bar.stop();self.bar.configure(value=0)
            if kind=='import':
                self.objects,arranged=data;self.sync_objects(len(self.objects)-1);self.changed('Modelli importati.' if arranged else 'Modelli importati: disponili manualmente, spazio insufficiente.')
            elif kind=='project':
                self.objects,settings=data;self.apply_settings(settings);self.preset.set('Progetto');self.sync_objects();self.changed('Progetto caricato.')
            elif kind=='saved':self.status.set('Progetto salvato: '+data)
            elif kind=='slice' and not self.cancel.is_set():
                self.result=data;self.on_job(data.job);self.layer_slider.configure(to=max(1,len(data.preview.layers)));self.layer_number.set(1)
                self.result_info.set(f'{data.layers} strati • {data.estimate} • {data.filament} • {data.weight} • costo {data.cost}')
                self.set_view('paths');self.status.set('G-code pronto.'+(' Anteprima parziale (limite memoria).' if data.preview.truncated else ' Esporta o stampa.'))
            else:
                if kind=='slice':data.close();data='Slicing annullato.'
                self.status.set('Operazione interrotta.')
                if 'annullato' not in str(data).lower():self.error(data)
            self.draw();self.refresh()
        self.after(80,self.drain)
    def export(self):
        if not self.result:return
        path=filedialog.asksaveasfilename(defaultextension='.gcode',initialfile=self.result.job.path.name,filetypes=[('G-code','*.gcode'),('G-code breve','*.gco')],parent=self)
        if path:
            try:self.result.export(path);self.status.set('G-code esportato: '+Path(path).name)
            except Exception as exc:self.error(exc)
    def print_result(self):
        if self.result and not self.printing:self.on_print(self.result.job)
    def restore_editor(self):
        if not self.object_bar.winfo_manager():self.object_bar.pack(fill='x',pady=3,before=self.result_label)
        if not self.editor.winfo_manager():self.editor.pack(fill='x',before=self.result_label)
    def set_view(self,view):
        self.view.set(view);self.zoom=1.
        if view=='paths':
            self.object_bar.pack_forget();self.editor.pack_forget()
            self.layer_box.pack(fill='x',before=self.result_label)
        else:self.layer_box.pack_forget();self.restore_editor()
        self.draw()
    def camera(self,yaw,pitch):self.set_view('model');self.yaw=math.radians(yaw);self.pitch=math.radians(pitch);self.draw()
    def zoom_by(self,factor):self.zoom=max(.6,min(5,self.zoom*factor));self.draw()
    def pick(self,index):
        self.selected=index;self.listbox.selection_clear(0,'end');self.listbox.selection_set(index);self.listbox.see(index)
        self.sync_transform();self.refresh()
    def press(self,e):
        self.drag=(e.x,e.y);self.drag_kind='orbit'
        if self.view.get()!='model' or self.working or self.printing:return
        if self.top_mapping:
            ox,oy,f=self.top_mapping;wx=(e.x-ox)/f;wy=(oy-e.y)/f
            hits=[i for i,o in enumerate(self.objects) if o.box[0]<=wx<=o.box[2] and o.box[1]<=wy<=o.box[3]]
            if hits:
                i=min(hits,key=lambda i:(self.objects[i].x-wx)**2+(self.objects[i].y-wy)**2);self.pick(i)
                self.drag_kind='move';self.drag_scale=f;self.draw()
        else:
            for tag in self.preview.gettags('current'):
                if tag.startswith('face:'):
                    self.pick(int(tag.split(':')[1]));self.draw();break
    def orbit(self,e):
        if self.view.get()!='model' or not self.drag:return
        x,y=self.drag;self.drag=(e.x,e.y)
        if self.drag_kind=='move' and not self.working and not self.printing and self.selected is not None:
            o=self.objects[self.selected]
            self.objects[self.selected]=o.move(x=max(-300,min(450,o.x+(e.x-x)/self.drag_scale)),y=max(-300,min(450,o.y-(e.y-y)/self.drag_scale)))
            self.sync_transform();self.changed('Posizione modificata. Esegui lo slicing.');return
        self.yaw+=(e.x-x)*.012;self.pitch=max(.1,min(math.pi/2,self.pitch-(e.y-y)*.012));self.draw()
    def release(self,e):self.drag=None;self.drag_kind=None
    def face_menu(self,e):
        if self.view.get()!='model' or self.working or self.printing:return
        for tag in self.preview.gettags('current'):
            if tag.startswith('face:'):
                _,i,j=tag.split(':');i,j=int(i),int(j)
                menu=tk.Menu(self,tearoff=False);menu.add_command(label='Appoggia questa faccia sul piano',command=lambda:self.apply_face(i,j))
                menu.tk_popup(e.x_root,e.y_root);menu.grab_release();return
    def apply_face(self,i,j):
        try:
            self.objects[i]=lay_face(self.objects[i],j);self.pick(i);self.changed('Faccia appoggiata al piano.')
        except Exception as exc:self.error(exc)
    def draw(self):
        c=self.preview;c.delete('all');self.top_mapping=None;w=max(10,c.winfo_width());h=max(10,c.winfo_height())
        if self.view.get()=='paths' and self.result and self.result.preview.layers:
            layers=self.result.preview.layers;i=max(0,min(len(layers)-1,round(self.layer_number.get())-1));layer=layers[i]
            self.layer_info.set(f'Strato {i+1}/{len(layers)} • Z {layer.z:.2f} mm')
            size=max(10,min(w,h)-30)*self.zoom;sc=size/BED;x=(w-size)/2;y=(h+size)/2
            for n in range(0,151,15):
                c.create_line(x+n*sc,y,x+n*sc,y-size,fill='#28333e');c.create_line(x,y-n*sc,x+size,y-n*sc,fill='#28333e')
            c.create_rectangle(x,y-size,x+size,y,outline='#778799')
            for role,data in sorted(layer.roles.items(),key=lambda pair:pair[0]!='Viaggio'):
                if role=='Viaggio' and not self.show_travel.get():continue
                stride=max(1,math.ceil(len(data)/4/5000))*4
                for j in range(0,len(data),stride):
                    a,b,d,e=data[j:j+4];c.create_line(x+a*sc,y-b*sc,x+d*sc,y-e*sc,fill=COLORS[role])
            if not layer.roles and self.result.preview.truncated:c.create_text(w/2,h/2,text='Strato non disponibile (limite anteprima)',fill=MUTED)
            return
        cy,sy=math.cos(self.yaw),math.sin(self.yaw);cp,sp=math.cos(self.pitch),math.sin(self.pitch)
        def project(p):
            x,y,z=p;v=x*sy+y*cy;return x*cy-y*sy,-v*sp-z*cp,v*cp+z*sp
        plate=[(0,0,0),(150,0,0),(150,150,0),(0,150,0)]
        points=[project(p) for p in plate];triangles=[]
        for i,o in enumerate(self.objects):
            stride=max(1,math.ceil(o.asset.count/1800));stride*=max(1,math.ceil(math.ceil(o.asset.count/stride)*len(self.objects)/4500))
            a=o.local[::stride]+np.array((o.x,o.y,0),dtype=np.float32)
            for k,t in enumerate(a):
                q=[project(p) for p in t];triangles.append((sum(v[2] for v in q),i,k*stride,q));points.extend(q)
        lo_x=min(p[0] for p in points);hi_x=max(p[0] for p in points);lo_y=min(p[1] for p in points);hi_y=max(p[1] for p in points)
        f=max(.001,min((w-26)/max(1,hi_x-lo_x),(h-30)/max(1,hi_y-lo_y)))*self.zoom
        def screen(p):return w/2+(p[0]-(lo_x+hi_x)/2)*f,h/2+(p[1]-(lo_y+hi_y)/2)*f
        if abs(self.pitch-math.pi/2)<.0001 and abs(self.yaw)<.0001:
            ox,oy=screen(project((0,0,0)));self.top_mapping=(ox,oy,f)
        c.create_polygon(*(u for p in plate for u in screen(project(p))),fill='#202b35',outline='#68788a')
        for n in range(0,151,15):
            for a,b in (((n,0,0),(n,150,0)),((0,n,0),(150,n,0))):c.create_line(*screen(project(a)),*screen(project(b)),fill='#394652')
        for _,i,j,t in sorted(triangles,key=lambda t:t[0]):
            c.create_polygon(*(u for p in t for u in screen(p)),fill='#ba7534' if i==self.selected else '#538d93',outline='#efac61' if i==self.selected else '#76b4ba',tags=(f'face:{i}:{j}',))
        c.create_text(w-8,h-8,text='Dall’alto: trascina oggetto • Click destro: appoggia faccia • Rotella: zoom',fill=MUTED,anchor='se',font=('Sans',9))
    def shutdown(self):
        self.closed=True;self.cancel.set();self.invalidate()
        while not self.events.empty():
            try:kind,data=self.events.get_nowait()
            except queue.Empty:break
            if kind=='slice':data.close()
