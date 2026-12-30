"""Blasfemia graphical desktop interface (Tk, no browser or server)."""
import collections
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from .core import Controller, ports, choose_port, load_job, BAUD, TEMP_LIMIT, ALLOWED_CONSOLE
from .prepare import PreparePanel

BG="#161a21"; PANEL="#202630"; TEXT="#e9edf4"; MUTED="#a8b4c3"; ORANGE="#f5a657"; GREEN="#67c9a2"

class App:
    def __init__(self, root):
        self.root=root
        self.root.title("Blasfemia — Tronxy X1")
        self.icon = tk.PhotoImage(file=str(Path(__file__).parent / "assets" / "blasfemia.png"))
        self.root.iconphoto(True, self.icon)
        self.root.geometry("1180x820")
        self.root.minsize(1020,760)
        self.root.configure(bg=BG)
        self.controller=Controller()
        self.state="disconnected"
        self.job=None
        self.loading=False
        self.home_pending=False
        self.homed=False
        self.temp=(None,None)
        self.history=collections.deque(maxlen=150)
        self.checked=tk.BooleanVar(value=False)
        self.port=tk.StringVar()
        self.status=tk.StringVar(value="Disconnessa")
        self.filename=tk.StringVar(value="Nessun file G-code")
        self.temperature=tk.StringVar(value="— / — °C")
        self.progress=tk.StringVar(value="0 / 0")
        self.progress_value=tk.DoubleVar(value=0)
        self.time_info=tk.StringVar(value="Tempo —")
        self.elapsed=0.;self.running_since=None;self.print_started=False
        self.print_done=0;self.print_total=0
        self.target=tk.StringVar(value="200")
        self.step=tk.StringVar(value="1")
        self.command=tk.StringVar()
        self.diagnostics_visible=False
        self.buttons={}
        self.style()
        self.build()
        self.refresh_ports()
        self.update_buttons()
        self.root.after(70,self.drain)
        self.root.after(1000,self.update_time)
        self.root.after(1500,self.watch_ports)
        self.root.protocol("WM_DELETE_WINDOW",self.close)

    def style(self):
        s=ttk.Style(self.root)
        s.theme_use("clam")
        s.configure(".",background=BG,foreground=TEXT,font=("Sans",10))
        s.configure("TFrame", background=BG)
        s.configure("Card.TFrame",background=PANEL)
        s.configure("TLabel",background=BG,foreground=TEXT)
        s.configure("Card.TLabel",background=PANEL,foreground=TEXT)
        s.configure("Muted.TLabel",background=BG,foreground=MUTED)
        s.configure("Title.TLabel",font=("Sans",22,"bold"),foreground=ORANGE)
        s.configure("Heading.TLabel",font=("Sans",12,"bold"),background=PANEL)
        s.configure("Temp.TLabel",font=("Sans",24,"bold"),background=PANEL,foreground=GREEN)
        s.configure("TButton",background="#354150",foreground=TEXT,padding=(11,6),borderwidth=0)
        s.map("TButton",background=[("active","#46566a"),("disabled","#282e38")],foreground=[("disabled","#73808e")])
        s.configure("Jog.TButton",padding=(5,4),width=0)
        s.configure("Primary.TButton",background="#357d69",foreground="white")
        s.map("Primary.TButton",background=[("active","#449981"),("disabled","#282e38")])
        s.configure("Stop.TButton",background="#a83c49",foreground="white")
        s.map("Stop.TButton",background=[("active","#c24554"),("disabled","#282e38")])
        s.configure("TEntry",fieldbackground="#10151b",foreground=TEXT,insertcolor=TEXT)
        s.configure("TCombobox",fieldbackground="#10151b",foreground=TEXT,selectbackground="#10151b",selectforeground=TEXT,arrowcolor=TEXT)
        s.map("TCombobox",fieldbackground=[("readonly","#10151b")],foreground=[("readonly",TEXT)])
        s.configure("TCheckbutton",background=BG,foreground=TEXT)
        s.configure("TNotebook",background=BG,borderwidth=0)
        s.configure("TNotebook.Tab",background="#293440",foreground=TEXT,padding=(18,7))
        s.map("TNotebook.Tab",background=[("selected",PANEL)],foreground=[("selected",ORANGE)])
        s.configure("Horizontal.TProgressbar",troughcolor="#11161d",background=GREEN,thickness=9)

    def btn(self,parent,text,action,key=None,style="TButton"):
        b=ttk.Button(parent,text=text,command=action,style=style)
        if key: self.buttons[key]=b
        return b

    def build(self):
        top=ttk.Frame(self.root,padding=(20,14)); top.pack(fill="x")
        ttk.Label(top,text="BLASFEMIA",style="Title.TLabel").pack(side="left")
        ttk.Label(top,text="Tronxy X1 • Marlin Custom R1",style="Muted.TLabel").pack(side="left",padx=20)
        ttk.Label(top,textvariable=self.status).pack(side="right")
        bar=ttk.Frame(self.root,padding=(20,0,20,10));bar.pack(fill="x")
        self.port_combo=ttk.Combobox(bar,textvariable=self.port,width=21,state="readonly")
        self.port_combo.pack(side="left")
        self.btn(bar,"Rileva USB",self.refresh_ports,"refresh").pack(side="left",padx=5)
        self.btn(bar,"Diagnostica",self.toggle_diagnostics).pack(side="right",padx=5)
        self.btn(bar,"Connetti",self.connect,"connect","Primary.TButton").pack(side="left",padx=4)
        self.btn(bar,"Disconnetti",lambda:self.controller.request("disconnect"),"disconnect").pack(side="left",padx=4)
        self.btn(bar,"ARRESTO M112",self.emergency,"stop","Stop.TButton").pack(side="right")
        ttk.Checkbutton(self.root,text="Ho verificato finecorsa, direzioni, termistore, dissipatore e limite termico; macchina libera",variable=self.checked,command=self.update_buttons).pack(anchor="w",padx=20,pady=(0,8))
        self.notebook=ttk.Notebook(self.root);self.notebook.pack(fill="both",expand=True,padx=12,pady=(0,12))
        self.monitor_tab=ttk.Frame(self.notebook)
        self.prepare_panel=PreparePanel(self.notebook,self.accept_job,self.invalidate_sliced,self.start_sliced,self.show_monitor,self.note)
        self.notebook.add(self.prepare_panel,text="Preparazione e slicing")
        self.notebook.add(self.monitor_tab,text="Controllo e stampa")
        main=ttk.Frame(self.monitor_tab,padding=(10,8,10,10));main.pack(fill="both",expand=True)
        main.columnconfigure(0,weight=3);main.columnconfigure(1,weight=2);main.rowconfigure(0,weight=1);main.rowconfigure(1,weight=0)
        self.main=main
        left=ttk.Frame(main,style="Card.TFrame",padding=14);left.grid(row=0,column=0,sticky="nsew",padx=(0,8),pady=(0,8))
        lhead=ttk.Frame(left,style="Card.TFrame");lhead.pack(fill="x")
        ttk.Label(lhead,text="Stampa",style="Heading.TLabel").pack(side="left")
        self.btn(lhead,"Apri G-code",self.open_job,"open").pack(side="right")
        ttk.Label(left,textvariable=self.filename,style="Card.TLabel",wraplength=460).pack(anchor="w",pady=8)
        self.preview=tk.Canvas(left,bg="#11161d",highlightthickness=0,height=200)
        self.preview.pack(fill="both",expand=True)
        self.preview.bind("<Configure>",lambda _:self.draw_preview())
        ttk.Progressbar(left,variable=self.progress_value,maximum=100).pack(fill="x",pady=(12,3))
        ttk.Label(left,textvariable=self.progress,style="Card.TLabel").pack(anchor="w")
        ttk.Label(left,textvariable=self.time_info,style="Card.TLabel").pack(anchor="w")
        row=ttk.Frame(left,style="Card.TFrame");row.pack(fill="x",pady=(8,0))
        row.columnconfigure(0,weight=1);row.columnconfigure(1,weight=1)
        self.btn(row,"Stampa via USB",self.start,"start","Primary.TButton").grid(row=0,column=0,sticky="ew",padx=(0,3),pady=2)
        self.btn(row,"Annulla stampa",self.cancel_print,"cancel_print").grid(row=0,column=1,sticky="ew",padx=(3,0),pady=2)
        self.btn(row,"Pausa",lambda:self.controller.request("pause"),"pause").grid(row=1,column=0,sticky="ew",padx=(0,3),pady=2)
        self.btn(row,"Riprendi",lambda:self.controller.request("resume"),"resume").grid(row=1,column=1,sticky="ew",padx=(3,0),pady=2)
        right=ttk.Frame(main,style="Card.TFrame",padding=14);right.grid(row=0,column=1,sticky="nsew",pady=(0,8))
        ttk.Label(right,text="Hotend",style="Heading.TLabel").pack(anchor="w")
        ttk.Label(right,textvariable=self.temperature,style="Temp.TLabel").pack(anchor="w",pady=(5,3))
        self.graph=tk.Canvas(right,bg="#11161d",highlightthickness=0,height=115)
        self.graph.pack(fill="both",expand=True)
        self.graph.bind("<Configure>",lambda _:self.draw_graph())
        r=ttk.Frame(right,style="Card.TFrame"); r.pack(fill="x",pady=9)
        ttk.Label(r,text="Target °C",style="Card.TLabel").pack(side="left")
        ttk.Spinbox(r,textvariable=self.target,from_=0,to=TEMP_LIMIT,width=5).pack(side="left",padx=5)
        self.btn(r,"Imposta",self.heat,"heat").pack(side="left")
        self.btn(r,"Spegni",lambda:self.manual(["M104 S0"],True),"cool").pack(side="right")
        ttk.Label(right,text="Movimenti",style="Heading.TLabel").pack(anchor="w",pady=(6,6))
        r=ttk.Frame(right,style="Card.TFrame");r.pack(fill="x")
        self.btn(r,"Home XYZ",self.home,"home").pack(side="left")
        ttk.Label(r,text="Passo mm",style="Card.TLabel").pack(side="left",padx=8)
        ttk.Combobox(r,textvariable=self.step,values=("0.1","1","10"),width=5,state="readonly").pack(side="left")
        r=ttk.Frame(right,style="Card.TFrame");r.pack(fill="x",pady=(6,0))
        for axis in "XYZ":
            for sign in (-1,1):
                key=f"jog{axis}{sign}"
                self.btn(r,f"{axis}{'−' if sign<0 else '+'}",lambda a=axis,s=sign:self.jog(a,s),key,"Jog.TButton").pack(side="left",padx=2,expand=True,fill="x")
        bottom=ttk.Frame(main,style="Card.TFrame",padding=12);bottom.grid(row=1,column=0,columnspan=2,sticky="nsew")
        self.diagnostics_panel=bottom
        ttk.Label(bottom,text="Console diagnostica",style="Heading.TLabel").pack(anchor="w")
        logrow=ttk.Frame(bottom,style="Card.TFrame");logrow.pack(fill="both",expand=True,pady=5)
        self.log=tk.Text(logrow,bg="#11161d",fg=TEXT,insertbackground=TEXT,height=6,wrap="word",state="disabled",font=("Monospace",9),borderwidth=0)
        self.log.pack(side="left",fill="both",expand=True)
        scroll=ttk.Scrollbar(logrow,command=self.log.yview);scroll.pack(side="right",fill="y");self.log.configure(yscrollcommand=scroll.set)
        r=ttk.Frame(bottom,style="Card.TFrame");r.pack(fill="x")
        e=ttk.Entry(r,textvariable=self.command);e.pack(side="left",fill="x",expand=True);e.bind("<Return>",lambda _:self.console())
        self.btn(r,"Invia",self.console,"console").pack(side="left",padx=4)
        self.btn(r,"M119 • Finecorsa",lambda:self.manual(["M119"]),"endstops").pack(side="left")
        bottom.grid_remove()
        # Make endstop diagnostics reachable without exposing the raw console.
        self.btn(bar,"Finecorsa",self.show_endstops,"check_endstops").pack(side="left",padx=4)

    def show_monitor(self):
        self.notebook.select(self.monitor_tab)

    def show_endstops(self):
        self.show_monitor()
        if not self.diagnostics_visible:
            self.toggle_diagnostics()
        self.manual(["M119"])

    def toggle_diagnostics(self):
        self.diagnostics_visible=not self.diagnostics_visible
        if self.diagnostics_visible:
            self.main.rowconfigure(1,weight=2)
            self.diagnostics_panel.grid()
        else:
            self.diagnostics_panel.grid_remove()
            self.main.rowconfigure(1,weight=0)

    def watch_ports(self):
        if self.state in ("disconnected","stopped"):
            self.refresh_ports(quiet=True)
        self.root.after(1500,self.watch_ports)

    def refresh_ports(self,quiet=False):
        try: found=ports()
        except Exception as e: self.note(str(e));return
        self.port_combo.configure(values=found)
        self.port.set(choose_port(found,self.port.get()))
        if not found and not quiet:self.note("Nessuna stampante USB rilevata.")
        self.update_buttons()

    def connect(self):
        self.refresh_ports(quiet=True)
        p=self.port.get()
        if not p:
            messagebox.showwarning("Stampante USB", "Nessuna stampante rilevata. Collega il cavo USB e riprova.")
            return
        self.checked.set(False); self.homed=False; self.home_pending=False
        self.state="connecting"
        self.status.set("Connessione…")
        self.update_buttons()
        self.controller.request("connect",p)

    def manual(self,commands,verified=None):
        self.controller.request("command",commands,self.checked.get() if verified is None else verified)

    def heat(self):
        try:
            t=int(self.target.get())
            if not 0<=t<=TEMP_LIMIT:raise ValueError()
        except ValueError:
            messagebox.showerror("Temperatura",f"Valore consentito: 0–{TEMP_LIMIT} °C");return
        if t and not messagebox.askyesno("Riscaldamento",f"Impostare {t} °C? Controlla macchina e ventola e rimani presente."):
            return
        self.manual([f"M104 S{t}"])

    def home(self):
        if not messagebox.askyesno("Home XYZ","Hai verificato i finecorsa con M119 e che gli assi siano liberi? Tieni accessibile l'interruttore."):return
        self.home_pending=True;self.homed=False;self.update_buttons()
        self.manual(["G90","G28","M400","M114"])

    def jog(self,axis,sign):
        if not self.homed:return
        feed=120 if axis=="Z" else 600
        distance=float(self.step.get())*sign
        self.manual(["G91",f"G1 {axis}{distance:g} F{feed}","G90","M114"])

    def console(self):
        cmd=self.command.get().strip().upper()
        if cmd not in ALLOWED_CONSOLE:
            self.note("Comandi diagnostici: "+", ".join(sorted(ALLOWED_CONSOLE)));return
        self.manual([cmd]);self.command.set("")

    def accept_job(self,job):
        self.job=job;self.loading=False;self.filename.set(f"{job.path.name} • {len(job.lines):,} comandi")
        self.progress.set(f"0 / {len(job.lines):,}");self.progress_value.set(0)
        self.time_info.set("Tempo —");self.print_started=False;self.elapsed=0.;self.running_since=None;self.print_done=0;self.print_total=0
        self.draw_preview();self.update_buttons()

    def invalidate_sliced(self,job):
        if self.job is job:
            self.job=None;self.filename.set("Nessun file G-code");self.progress.set("0 / 0");self.progress_value.set(0)
            if hasattr(self,"preview"):self.draw_preview();self.update_buttons()

    def start_sliced(self,job):
        if self.state in ("printing","paused","finishing","cancelling"):return
        self.accept_job(job);self.show_monitor()
        if self.state!="ready":
            messagebox.showinfo("Stampa USB","G-code pronto. Connetti la stampante, quindi avvia la stampa.");return
        if not self.checked.get():
            messagebox.showinfo("Stampa USB","G-code pronto. Conferma prima i controlli fisici della stampante.");return
        self.start()

    def open_job(self):
        if self.prepare_panel.working:
            messagebox.showinfo("Preparazione","Attendi la fine dello slicing o annullalo prima di caricare un altro file.");return
        p=filedialog.askopenfilename(filetypes=[("G-code","*.gcode *.gco *.g"),("Tutti i file","*")])
        if not p:return
        self.loading=True;self.filename.set("Verifica del G-code…");self.update_buttons()
        def work():
            try:self.controller.emit("job",load_job(p))
            except Exception as exc:self.controller.emit("job_error",str(exc))
        threading.Thread(target=work,daemon=True).start()

    def start(self):
        if self.prepare_panel.working:
            messagebox.showinfo("Preparazione","Attendi la fine dello slicing o annullalo.");return
        if not self.job or not self.checked.get():return
        if not messagebox.askyesno("Avvia stampa",f"Stampare {self.job.path.name}?\nVerifica che il file sia per X1 0,4 mm, il piano sia libero e resta presente."):
            return
        self.progress_value.set(0);self.homed=False;self.home_pending=False
        self.elapsed=0.;self.running_since=None;self.print_started=False;self.print_done=0;self.print_total=len(self.job.lines)
        self.controller.request("start",self.job,self.checked.get())
        self.update_buttons()

    def cancel_print(self):
        if self.state not in ("printing","paused"):return
        if messagebox.askyesno("Annulla stampa","Interrompere il lavoro? I movimenti già accodati possono terminare prima dello spegnimento dell’ugello. Per un arresto immediato usa M112."):
            self.controller.request("cancel")

    @staticmethod
    def duration(seconds):
        n=max(0,int(seconds));h,n=divmod(n,3600);m,n=divmod(n,60)
        return f"{h:02d}:{m:02d}:{n:02d}"

    def update_time(self):
        if self.print_started:
            elapsed=self.elapsed+(time.monotonic()-self.running_since if self.running_since is not None else 0)
            running=self.state in ("printing","paused","finishing")
            eta="—"
            if running and self.print_total and elapsed>30 and self.print_done>=.05*self.print_total:
                eta=self.duration(elapsed*max(0,self.print_total-self.print_done)/self.print_done)
            self.time_info.set(f"Tempo attivo {self.duration(elapsed)}"+(f"  •  Residuo indicativo {eta}" if running else ""))
        self.root.after(1000,self.update_time)

    def emergency(self):
        # No confirmation delay. Hardware switch remains essential.
        self.controller.request("stop")
        self.checked.set(False);self.homed=False;self.home_pending=False
        self.note("Richiesto M112. In caso di mancata risposta spegnere fisicamente.")

    def note(self,line):
        if not hasattr(self,"log"):return
        self.log.configure(state="normal");self.log.insert("end",str(line)+"\n")
        if int(self.log.index("end-1c").split(".")[0])>500:self.log.delete("1.0","31.0")
        self.log.see("end");self.log.configure(state="disabled")

    def update_buttons(self):
        ready=self.state=="ready"
        busy=self.state in ("printing","paused","finishing","cancelling")
        offline=self.state in ("disconnected","stopped")
        checked=self.checked.get()
        enable={
           "refresh":offline,"connect":offline,"disconnect":not offline,
           "stop":not offline,"open":not busy and not self.loading,
           "start":ready and checked and self.job is not None and not self.loading and not self.home_pending,
           "pause":self.state=="printing","resume":self.state=="paused","cancel_print":self.state in ("printing","paused"),
           "heat":ready and checked,"cool":ready,"home":ready and checked and not self.home_pending,
           "console":ready,"endstops":ready,"check_endstops":ready}
        for axis in "XYZ":
            for sign in (-1,1):enable[f"jog{axis}{sign}"]=ready and checked and self.homed and not self.home_pending
        for key,b in self.buttons.items():b.configure(state="normal" if enable.get(key,False) else "disabled")
        self.port_combo.configure(state="readonly" if offline else "disabled")
        if hasattr(self,"prepare_panel"):self.prepare_panel.set_printing(busy or self.loading)

    def drain(self):
        for i in range(250):
            try:kind,data=self.controller.events.get_nowait()
            except queue.Empty:break
            if kind=="state":
                now=time.monotonic()
                if self.running_since is not None and data!="printing":
                    self.elapsed+=now-self.running_since;self.running_since=None
                if data=="printing" and self.running_since is None:
                    self.print_started=True;self.running_since=now
                self.state=data
                self.status.set({"disconnected":"Disconnessa","connecting":"Connessione…","ready":"Pronta","printing":"In stampa","paused":"In pausa","finishing":"Fine stampa • verifica","cancelling":"Annullamento • raffreddamento","stopped":"ARRESTATA • riavvio richiesto"}[data])
                if data in ("disconnected","stopped"):
                    self.checked.set(False);self.homed=False;self.home_pending=False
                    self.temp=(None,None);self.temperature.set("— / — °C")
                    self.history.clear();self.draw_graph()
                self.update_buttons()
            elif kind=="connect_error":
                self.note(data)
                self.status.set("Connessione non riuscita")
                messagebox.showerror("Connessione USB",data)
            elif kind=="temp":
                self.temp=data;self.history.append(data)
                self.temperature.set(f"{data[0]:.1f} / {data[1]:.0f} °C");self.draw_graph()
            elif kind=="progress":
                done,total=data;self.print_done=done;self.print_total=total
                pct=100*done/max(total,1);self.progress_value.set(pct);self.progress.set(f"{pct:.1f}% • {done:,} / {total:,} righe inviate")
            elif kind=="cancelled":
                self.progress.set("Stampa annullata • target hotend 0 °C")
                self.note("Stampa annullata; attendere il raffreddamento fisico.")
            elif kind=="job":
                self.accept_job(data)
            elif kind=="job_error":
                self.loading=False;self.job=None;self.filename.set("File non caricato")
                self.note(data);self.draw_preview();self.update_buttons();messagebox.showerror("G-code non valido",data)
            else:
                self.note(("← " if kind=="rx" else "→ " if kind=="tx" else "⚠ " if kind=="error" else "")+str(data))
                if kind=="rx" and self.home_pending and str(data).startswith("X:") and "Y:" in data and "Z:" in data:
                    self.home_pending=False;self.homed=True;self.update_buttons()
        self.root.after(70,self.drain)

    def draw_preview(self):
        c=self.preview;c.delete("all");w=max(c.winfo_width(),10);h=max(c.winfo_height(),10)
        side=max(10,min(w,h)-36);scale=side/150;x0=(w-side)/2;y0=(h+side)/2
        for i in range(0,151,30):
            c.create_line(x0+i*scale,y0,x0+i*scale,y0-side,fill="#28333e")
            c.create_line(x0,y0-i*scale,x0+side,y0-i*scale,fill="#28333e")
        c.create_rectangle(x0,y0-side,x0+side,y0,outline="#778799")
        if self.job:
            # Schematic preview only: top view, not collision detection.
            stride=max(1,len(self.job.segments)//6000)
            for x1,y1,x2,y2 in self.job.segments[::stride]:
                if all(0<=v<=150 for v in (x1,y1,x2,y2)):
                    c.create_line(x0+x1*scale,y0-y1*scale,x0+x2*scale,y0-y2*scale,fill=ORANGE)
        else:c.create_text(w/2,h/2,text="Apri un file G-code",fill=MUTED)
        c.create_text(w-8,h-8,text="Vista XY • 150 × 150",fill=MUTED,anchor="se")

    def draw_graph(self):
        c=self.graph;c.delete("all");w=max(c.winfo_width(),10);h=max(c.winfo_height(),10)
        for t in (0,100,200):
            y=(h-14)*(1-t/240)+4;c.create_line(31,y,w-5,y,fill="#28333e");c.create_text(4,y,text=str(t),anchor="w",fill=MUTED,font=("Sans",8))
        values=list(self.history)
        for idx,color in ((0,GREEN),(1,ORANGE)):
            points=[]
            for j,p in enumerate(values):
                points.extend([33+j*max(1,(w-41)/max(1,149)),4+(h-14)*(1-max(0,min(240,p[idx]))/240)])
            if len(points)>=4:c.create_line(*points,fill=color,width=2)
        if not values:c.create_text(w/2,h/2,text="In attesa di M105",fill=MUTED)
        c.create_text(w-5,6,text="Misurata / target",anchor="ne",fill=MUTED,font=("Sans",8))

    def close(self):
        active=self.state in ("printing","paused","finishing","cancelling") or (self.temp[1] or 0)>0
        if active and not messagebox.askyesno("Chiudi","La stampante è attiva. Inviare M112 e chiudere?"):
            return
        self.prepare_panel.shutdown()
        self.controller.request("close")
        self.status.set("Chiusura…")
        self.root.after(100,self.wait_close)

    def wait_close(self):
        preparing=self.prepare_panel.work_thread
        if not self.controller.worker.is_alive() and not (preparing and preparing.is_alive()):
            self.prepare_panel.shutdown()
            self.root.destroy()
        else:self.root.after(100,self.wait_close)

def main():
    root=tk.Tk(className="Blasfemia")
    App(root)
    root.mainloop()

if __name__=="__main__":
    main()
