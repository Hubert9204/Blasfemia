"""Native Tk preparation tab, with offline slicing and G-code export."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path

from .slicer import Settings, read_stl, slice_model, find_engine, BED

BG='#161a21'; PANEL='#202630'; INK='#11161d'; TEXT='#e9edf4'; MUTED='#a8b4c3'; ORANGE='#f5a657'; GREEN='#67c9a2'

# Label, settings key, type. Two compact columns keep all common controls visible.
FIELDS=(('Strato (mm)','layer',float),('Primo strato (mm)','first_layer',float),
        ('Riempimento (%)','infill',int),('Pareti','walls',int),
        ('Strati superiori','top_layers',int),('Strati inferiori','bottom_layers',int),
        ('Ugello (°C)','temperature',int),('Primo strato (°C)','first_temperature',int),
        ('Stampa (mm/s)','speed',float),('Spostamenti (mm/s)','travel',float),
        ('Retrazione (mm)','retraction',float),('Retrazione (mm/s)','retract_speed',float),
        ('Ventola pezzo (%)','fan',int),('Brim (mm)','brim',float),
        ('Scala (%)','scale',float))


class PreparePanel(ttk.Frame):
    def __init__(self,parent,on_job,on_invalidate,on_print,on_monitor,on_log):
        super().__init__(parent,padding=10)
        self.on_job=on_job;self.on_invalidate=on_invalidate;self.on_print=on_print;self.on_monitor=on_monitor;self.on_log=on_log
        self.mesh=None;self.result=None;self.working=False;self.printing=False
        self.work_thread=None;self.work_kind=None;self.closed=False;self.events=queue.Queue();self.cancel=threading.Event()
        self.vars={};self.buttons={};self.widgets=[];self.view=tk.StringVar(value='model')
        self.status=tk.StringVar(value='Importa un modello STL per iniziare.')
        self.model_info=tk.StringVar(value='Nessun modello')
        self.result_info=tk.StringVar(value='Nessun G-code generato')
        self.support=tk.BooleanVar(value=False)
        self.build()
        self.refresh()
        self.after(80,self.drain)

    def button(self,parent,text,key,fn,primary=False):
        b=ttk.Button(parent,text=text,command=fn,style='Primary.TButton' if primary else 'TButton')
        self.buttons[key]=b
        return b

    def build(self):
        self.columnconfigure(0,weight=1);self.columnconfigure(1,weight=0);self.rowconfigure(0,weight=1)
        left=ttk.Frame(self,style='Card.TFrame',padding=12);left.grid(row=0,column=0,sticky='nsew',padx=(0,8))
        lbar=ttk.Frame(left,style='Card.TFrame');lbar.pack(fill='x')
        ttk.Label(lbar,text='Modello',style='Heading.TLabel').pack(side='left')
        self.button(lbar,'Importa STL','import',self.import_stl,True).pack(side='right')
        ttk.Label(left,textvariable=self.model_info,style='Card.TLabel',wraplength=430).pack(anchor='w',pady=(8,6))
        self.preview=tk.Canvas(left,bg=INK,highlightthickness=0,height=180,width=330)
        self.preview.pack(fill='both',expand=True)
        self.preview.bind('<Configure>',lambda _:self.draw())
        viewrow=ttk.Frame(left,style='Card.TFrame');viewrow.pack(fill='x',pady=(7,0))
        self.button(viewrow,'Modello','model',lambda:self.set_view('model')).pack(side='left')
        self.button(viewrow,'Percorsi XY','paths',lambda:self.set_view('paths')).pack(side='left',padx=4)
        ttk.Label(left,textvariable=self.result_info,style='Card.TLabel',wraplength=430).pack(anchor='w',pady=(8,2))
        right=ttk.Frame(self,style='Card.TFrame',padding=12);right.grid(row=0,column=1,sticky='nsew')
        ttk.Label(right,text='Impostazioni di stampa',style='Heading.TLabel').pack(anchor='w')
        ttk.Label(right,text='Tronxy X1 • PLA • 0,4 mm • Piano freddo',style='Card.TLabel').pack(anchor='w',pady=(3,8))
        form=ttk.Frame(right,style='Card.TFrame');form.pack(fill='x')
        for col in (0,1):form.columnconfigure(col,weight=1)
        defaults=Settings()
        for index,(label,key,kind) in enumerate(FIELDS):
            v=tk.StringVar(value=f'{getattr(defaults,key):g}');self.vars[key]=v
            cell=ttk.Frame(form,style='Card.TFrame');cell.grid(row=index//2,column=index%2,sticky='ew',padx=(0,10),pady=(0,6))
            ttk.Label(cell,text=label,style='Card.TLabel').pack(side='left',padx=(0,5))
            e=ttk.Entry(cell,textvariable=v,width=6);e.pack(side='right',pady=(1,2));self.widgets.append(e)
            v.trace_add('write',lambda *args:self.settings_changed())
        support=ttk.Checkbutton(form,text='Genera supporti',variable=self.support,command=self.settings_changed)
        support.grid(row=(len(FIELDS)-1)//2,column=1,sticky='w',padx=(0,8));self.widgets.append(support)
        ttk.Label(right,text='Ventola pezzo: non quella del dissipatore.',style='Card.TLabel',wraplength=440).pack(anchor='w',pady=(2,7))
        action=ttk.Frame(right,style='Card.TFrame');action.pack(fill='x')
        self.button(action,'Esegui slicing','slice',self.start_slice,True).pack(side='left',fill='x',expand=True)
        self.button(action,'Annulla','cancel',self.cancel_slice).pack(side='right',padx=(5,0))
        self.bar=ttk.Progressbar(right,mode='indeterminate');self.bar.pack(fill='x',pady=(7,4))
        self.rowconfigure(1,weight=0)
        bottom=ttk.Frame(self);bottom.grid(row=1,column=0,columnspan=2,sticky='ew',pady=(8,0))
        ttk.Label(bottom,textvariable=self.status,wraplength=490).pack(side='left',fill='x',expand=True)
        self.button(bottom,'Esporta G-code','export',self.export).pack(side='right',padx=(4,0))
        self.button(bottom,'Controllo stampa','monitor',self.on_monitor).pack(side='right',padx=4)
        self.button(bottom,'Stampa via USB','print',self.print_result,True).pack(side='right',padx=4)

    def get_settings(self):
        values={}
        for label,key,kind in FIELDS:
            raw=self.vars[key].get().strip().replace(',','.')
            try:values[key]=kind(raw)
            except ValueError: raise ValueError(f'{label}: inserisci un numero valido.') from None
        values['support']=self.support.get()
        return Settings(**values).validate(self.mesh)

    def refresh(self):
        editable=not self.working and not self.printing
        for w in self.widgets:w.configure(state='normal' if editable else 'disabled')
        result=self.result is not None
        states={'import':editable,'slice':editable and self.mesh is not None,'cancel':self.working and self.work_kind=='slice' and not self.cancel.is_set(),
                'model':self.mesh is not None,'paths':result,'export':editable and result,'print':editable and result,'monitor':True}
        for key,b in self.buttons.items():b.configure(state='normal' if states[key] else 'disabled')

    def set_printing(self,busy):
        self.printing=busy;self.refresh()

    def settings_changed(self):
        if self.working or self.printing:return
        self.invalidate()
        if self.mesh:
            self.status.set('Impostazioni modificate. Esegui lo slicing.')
            try:
                scale=float(self.vars['scale'].get().replace(',','.'))/100
                if 0.01<=scale<=5:
                    dim=' × '.join(f'{v*scale:.1f}' for v in self.mesh.dimensions)
                    self.model_info.set(f'{self.mesh.path.name} • {dim} mm')
            except ValueError:pass
        self.after_idle(self.draw)
        self.refresh()

    def invalidate(self):
        if self.result:
            r=self.result;self.result=None
            self.on_invalidate(r.job)
            r.close()
            self.result_info.set('Nessun G-code generato')
        self.view.set('model')

    def import_stl(self):
        path=filedialog.askopenfilename(filetypes=[('Modelli STL','*.stl *.STL'),('Tutti i file','*')])
        if not path:return
        self.invalidate();self.mesh=None;self.model_info.set('Lettura del modello…');self.draw()
        self.status.set('Importazione STL…');self.working=True;self.work_kind='import';self.cancel=threading.Event();self.bar.start(12)
        def work():
            try:self.events.put(('mesh',read_stl(path)))
            except Exception as exc:self.events.put(('error',str(exc)))
        self.work_thread=threading.Thread(target=work,daemon=True);self.work_thread.start();self.refresh()
        self.buttons['cancel'].configure(state='disabled')

    def start_slice(self):
        if self.working or self.printing or self.mesh is None:return
        try:settings=self.get_settings()
        except ValueError as exc:messagebox.showerror('Impostazioni',str(exc),parent=self);return
        if not find_engine():
            messagebox.showerror('Motore di slicing','Il motore non è installato. Completa l’installazione di Blasfemia.',parent=self);return
        self.invalidate();self.working=True;self.work_kind='slice';self.cancel=threading.Event();self.bar.start(14)
        self.status.set('Slicing in corso…');self.result_info.set('Generazione dei percorsi…');self.refresh()
        mesh=self.mesh;cancel=self.cancel
        def work():
            try:
                result=slice_model(mesh,settings,cancel)
                if cancel.is_set() or self.closed: result.close();self.events.put(('error','Slicing annullato.'))
                else:self.events.put(('slice',result))
            except Exception as exc:self.events.put(('error',str(exc)))
        self.work_thread=threading.Thread(target=work,daemon=True);self.work_thread.start();self.refresh()

    def cancel_slice(self):
        self.cancel.set();self.status.set('Annullamento…');self.buttons['cancel'].configure(state='disabled')

    def drain(self):
        if self.closed:return
        while True:
            try:kind,data=self.events.get_nowait()
            except queue.Empty:break
            self.working=False;self.work_thread=None;self.work_kind=None;self.bar.stop()
            if kind=='mesh':
                self.mesh=data;self.model_info.set(f'{data.path.name} • '+ ' × '.join(f'{x:.1f}' for x in data.dimensions)+' mm')
                self.status.set('Modello importato. Regola le impostazioni e avvia lo slicing.');self.settings_changed()
            elif kind=='slice' and not self.cancel.is_set():
                self.result=data;self.view.set('paths');self.on_job(data.job)
                self.result_info.set(f'{data.layers or "—"} strati • Stima {data.estimate} • {data.filament} filamento')
                self.status.set('G-code pronto: esporta oppure stampa via USB.')
            else:
                if kind=='slice':data.close();data='Slicing annullato.'
                self.result_info.set('Nessun G-code generato');self.status.set('Operazione interrotta.')
                if self.mesh is None:self.model_info.set('Nessun modello')
                if 'annullato' not in str(data).lower():
                    self.on_log(str(data))
                    messagebox.showerror('Preparazione modello',str(data).splitlines()[0],parent=self)
            self.draw();self.refresh()
        self.after(80,self.drain)

    def export(self):
        if not self.result:return
        path=filedialog.asksaveasfilename(defaultextension='.gcode',initialfile=self.result.job.path.name,filetypes=[('G-code','*.gcode'),('G-code breve','*.gco')],parent=self)
        if not path:return
        try:self.result.export(path);self.status.set(f'G-code esportato: {Path(path).name}')
        except Exception as exc:messagebox.showerror('Esportazione',str(exc),parent=self)

    def print_result(self):
        if self.result and not self.printing:self.on_print(self.result.job)

    def set_view(self,view):self.view.set(view);self.draw()

    def draw(self):
        c=self.preview;c.delete('all');w=max(c.winfo_width(),10);h=max(c.winfo_height(),10)
        if self.view.get()=='paths' and self.result:
            size=max(10,min(w,h)-36);sc=size/BED;x=(w-size)/2;y=(h+size)/2
            for i in range(0,151,30):
                c.create_line(x+i*sc,y,x+i*sc,y-size,fill='#28333e');c.create_line(x,y-i*sc,x+size,y-i*sc,fill='#28333e')
            c.create_rectangle(x,y-size,x+size,y,outline='#778799')
            seg=self.result.job.segments
            for a,b,d,e in seg[::max(1,len(seg)//6000)]:
                c.create_line(x+a*sc,y-b*sc,x+d*sc,y-e*sc,fill=ORANGE)
            c.create_text(w-8,h-8,text='Percorsi estrusi • XY',fill=MUTED,anchor='se');return
        if not self.mesh:
            c.create_text(w/2,h/2,text='Importa un modello STL',fill=MUTED);return
        # Isometric schematic with the model centred on a 150 mm plate.
        try:scale=float(self.vars['scale'].get().replace(',','.'))/100
        except ValueError:scale=1
        if not .01<=scale<=5:scale=1
        mesh=self.mesh;center=[(a+b)/2 for a,b in zip(mesh.minimum,mesh.maximum)]
        def iso(x,y,z):return ((x-y)*.866,(x+y)*.5-z)
        def world(vertex):return (75+(vertex[0]-center[0])*scale,75+(vertex[1]-center[1])*scale,(vertex[2]-mesh.minimum[2])*scale)
        vertices=[iso(*world(v)) for t in mesh.triangles for v in t]
        plate=[iso(*k) for k in ((0,0,0),(150,0,0),(150,150,0),(0,150,0))]
        pts=vertices+plate;a=min(x for x,y in pts);b=max(x for x,y in pts);d=min(y for x,y in pts);e=max(y for x,y in pts)
        factor=max(.001,min((w-26)/max(b-a,1),(h-34)/max(e-d,1)))
        def screen(point):return (w/2+(point[0]-(a+b)/2)*factor,h/2+(point[1]-(d+e)/2)*factor)
        c.create_polygon(*(u for p in plate for u in screen(p)),fill='#202b35',outline='#68788a')
        for k in range(0,151,30):
            for p,q in (((k,0,0),(k,150,0)),((0,k,0),(150,k,0))):c.create_line(*screen(iso(*p)),*screen(iso(*q)),fill='#394652')
        # Bounded sampled, depth-sorted triangles: preview only, not a mesh repair tool.
        for triangle in sorted(mesh.triangles,key=lambda t:sum(v[0]+v[1]+v[2] for v in t),reverse=True):
            projected=[screen(iso(*world(v))) for v in triangle]
            c.create_polygon(*(u for p in projected for u in p),fill='#b77334',outline='#efac61',width=1)
        c.create_text(w-8,h-8,text='Vista modello • piano 150 × 150',fill=MUTED,anchor='se')

    def shutdown(self):
        self.closed=True;self.cancel.set()
        self.invalidate()
        while not self.events.empty():
            try:kind,data=self.events.get_nowait()
            except queue.Empty:break
            if kind=='slice':data.close()
