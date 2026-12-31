"""Desktop-independent G-code validation and Printrun adapter.

No direct serial protocol implementation: printcore owns numbering, checksums,
resends and the serial connection. M112 is intentionally out-of-band.
"""
from __future__ import annotations

import os
import math
import secrets
import re
import time
import threading
from pathlib import Path
from queue import Queue, Empty
from dataclasses import dataclass

TEMP_LIMIT = 210
# R1: X/Y home outside the nominal bed, Z home at the bed.
Z_MAX = 150.
PARK_LIFT = 5.
PARK_MIN_CLEARANCE = 3.
PARK_MAX_EXTRA_LIFT = 15.
PARK_IDLE_LIMIT = 55.
POSITION = re.compile(r"(?:^|\s)X:\s*(-?\d+(?:\.\d+)?)\s+Y:\s*(-?\d+(?:\.\d+)?)\s+Z:\s*(-?\d+(?:\.\d+)?)", re.I)

BAUD = 250000
TEMP = re.compile(r"(?:^|\s)T(?:0)?:\s*([-+]?\d+(?:\.\d+)?)\s*/\s*([-+]?\d+(?:\.\d+)?)", re.I)
CODE = re.compile(r"^([GMT])\s*(\d+)(?![\d.])", re.I)
PARAM = re.compile(r"([A-Z])\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+))", re.I)
FATAL = re.compile(r"thermal runaway|heating failed|err: ?max(?:imum)?temp|err: ?min(?:imum)?temp|(?:max|min)temp|printer halted|kill\(\)|M112 called|printer stopped", re.I)
UNSAFE = {"M42", "M43", "M92", "M112", "M120", "M121", "M206", "M211", "M226", "M302", "M303", "M500", "M501", "M502", "M997", "M999", "M28", "M29", "M30", "M32", "M80", "M81", "M110"}
ALLOWED_CONSOLE = {"M105", "M115", "M114", "M119", "M503", "M27", "M20", "M21"}

def temperature(line):
    m = TEMP.search(line)
    return tuple(map(float, m.groups())) if m else None

def ports():
    from serial.tools import list_ports
    candidates = [p for p in list_ports.comports() if p.device.startswith(("/dev/ttyUSB", "/dev/ttyACM"))]
    return [p.device for p in sorted(candidates, key=lambda p: ((p.vid, p.pid) != (0x1A86, 0x7523), p.device))]

def choose_port(found, selected):
    """Keep a valid manual choice; recover when the USB number changes."""
    return selected if selected in found else (found[0] if found else "")

def connection_message(detail):
    detail = str(detail).lower()
    if "permission denied" in detail or "permesso negato" in detail or "errno 13" in detail:
        return "Accesso USB negato. Esegui una volta l’installazione di Heretic 3D e ricollega la stampante."
    if any(x in detail for x in ("busy", "resource busy", "errno 16", "exclusive", "occupata")):
        return "Porta USB occupata. Chiudi gli altri programmi di stampa e riprova."
    if any(x in detail for x in ("no such file", "errno 2", "non esistente", "not found")):
        return "Stampante non trovata. Controlla il cavo USB e riprova."
    return "Connessione USB non riuscita. Controlla il cavo e l’alimentazione, poi riprova."

def clean_line(raw):
    return re.sub(r"\([^)]*\)", "", raw.split(";", 1)[0]).strip()

def checked_line(raw, number):
    s = clean_line(raw)
    if not s:
        return None
    if not s.isascii() or any(ord(c) < 32 and c != "\t" for c in s):
        raise ValueError(f"Riga {number}: comandi non ASCII o caratteri di controllo")
    s = s.replace("\t", " ")
    match = CODE.match(s)
    if not match or "*" in s:
        raise ValueError(f"Riga {number}: comando non riconosciuto o già numerato")
    code = match.group(1).upper() + str(int(match.group(2)))
    if code in UNSAFE or code.startswith("T") and code != "T0":
        raise ValueError(f"Riga {number}: {code} non ammesso in un file di stampa")
    # Keep room for transport line number, space, and checksum in Marlin's
    # 96-byte command buffer. No truncation.
    if len(s) > 78:
        raise ValueError(f"Riga {number}: comando troppo lungo per il buffer AVR")
    rest = s[match.end():].upper()
    pairs = [(name.upper(), float(value)) for name, value in PARAM.findall(rest)]
    params = dict(pairs)
    if len(params) != len(pairs):
        raise ValueError(f"Riga {number}: parametri duplicati")
    if code in {"M104", "M109"}:
        for name in ("S", "R"):
            if name in params and not 0 <= params[name] <= TEMP_LIMIT:
                raise ValueError(f"Riga {number}: temperatura oltre il profilo 0-{TEMP_LIMIT} °C")
        if not any(k in params for k in ("S", "R")):
            raise ValueError(f"Riga {number}: temperatura mancante")
        if any(not re.match(r"\s*[-+]?(?:\d+(?:\.\d*)?|\.\d+)", rest[m.end():]) for m in re.finditer(r"[SR]", rest)):
            raise ValueError(f"Riga {number}: temperatura non interpretabile")
    if code in {"M140", "M190", "M141", "M191"}:
        if any(params.get(k, 0) != 0 for k in ("S", "R")):
            raise ValueError(f"Riga {number}: la X1 non ha piano/camera riscaldati")
    if code in {"M201", "M203", "M204"}:
        limits = {"M201":{"X":400,"Y":400,"Z":40,"E":1000},
                  "M203":{"X":80,"Y":80,"Z":2,"E":25},
                  "M204":{"P":250,"R":1000,"T":400,"S":250}}[code]
        if any(k in params and not 0 < params[k] <= v for k,v in limits.items()):
            raise ValueError(f"Riga {number}: {code} supera il profilo Custom R1; correggere lo slicer")
    return s

@dataclass
class Job:
    path: Path
    lines: list[str]
    segments: list[tuple[float,float,float,float]]

def load_job(path):
    path = Path(path)
    if path.stat().st_size > 80_000_000:
        raise ValueError("File troppo grande per la memoria disponibile")
    lines, preview = [], []
    x = y = e = 0.0
    relative = relative_e = False
    with path.open(encoding="utf-8-sig", errors="strict") as source:
        for number, raw in enumerate(source, 1):
            s = checked_line(raw, number)
            if not s:
                continue
            lines.append(s)
            m = CODE.match(s)
            code = m.group(1).upper() + str(int(m.group(2)))
            p = {n.upper():float(v) for n,v in PARAM.findall(s[m.end():])}
            if code == "G90": relative = relative_e = False
            elif code == "G91": relative = relative_e = True
            elif code == "M82": relative_e = False
            elif code == "M83": relative_e = True
            elif code == "G92":
                x,y,e = p.get("X",x),p.get("Y",y),p.get("E",e)
            elif code in {"G0","G1"}:
                nx = x + p.get("X",0) if relative else p.get("X",x)
                ny = y + p.get("Y",0) if relative else p.get("Y",y)
                ne = e + p.get("E",0) if relative_e else p.get("E",e)
                if ne > e and (nx,ny)!=(x,y) and len(preview)<25000:
                    preview.append((x,y,nx,ny))
                x,y,e = nx,ny,ne
    if not lines:
        raise ValueError("Nessun G-code valido")
    # Wait for the planner, then explicitly switch off the heater. The source
    # file remains unchanged, and the heatsink fan is never controlled here.
    lines.extend(["M400", "M104 S0"])
    return Job(path, lines, preview)

class ParkTracker:
    """Conservative record of commands actually sent in this print.
    A full home and known Z are required. This is not a collision detector.
    Unknown commands, coordinate changes and stale motor references inhibit park.
    """
    passive = {"G4","G21","M82","M83","M104","M105","M106","M107","M109",
               "M117","M73","M400","M220","M221","M201","M203","M204","T0"}
    def __init__(self):
        self.valid=True;self.homed=False;self.absolute=True
        self.z=0.;self.max_z=0.;self.last_motion=0.;self.last_number=-1
    def track(self,line,now):
        if not self.valid:return
        line=line.strip()
        numbered=re.match(r"^N(-?\d+)\s+(.*?)\*\d+$",line)
        if numbered:
            number=int(numbered.group(1));line=numbered.group(2)
            if number<=self.last_number:return
            self.last_number=number
        m=CODE.match(line)
        if not m:self.valid=False;return
        cmd=m.group(1).upper()+str(int(m.group(2)))
        params=dict((a.upper(),float(b)) for a,b in PARAM.findall(line[m.end():]))
        if cmd=="G28":
            # Never assume a partial or second home establishes a safe Z reference.
            if line[m.end():].strip() or self.homed:self.valid=False;return
            self.homed=True;self.z=0.;self.max_z=0.;self.last_motion=now
        elif cmd=="G90":self.absolute=True
        elif cmd=="G91":self.absolute=False
        elif cmd=="G92":
            if set(params)!={"E"}:self.valid=False
        elif cmd in ("G0","G1"):
            if not self.homed or any(k not in "XYZEF" for k in params):self.valid=False;return
            if "Z" in params:
                self.z=params["Z"] if self.absolute else self.z+params["Z"]
                if not 0<=self.z<=Z_MAX+1e-4:self.valid=False;return
                self.max_z=max(self.max_z,self.z)
            if any(k in params for k in "XYZ"):self.last_motion=now
        elif cmd=="M110":
            # Printcore line counter reset (transport, not machine coordinates).
            return
        elif cmd not in self.passive:
            self.valid=False
    def target(self,pos,now):
        if not self.valid or not self.homed or now-self.last_motion>PARK_IDLE_LIMIT:
            return None,"Riferimento assi non verificabile o scaduto."
        x,y,z=pos
        if not all(math.isfinite(v) for v in pos) or not (-4.35<=x<=150.1 and -14.35<=y<=150.1 and 0<=z<=Z_MAX):
            return None,"Posizione fuori dal volume R1."
        if abs(z-self.z)>.15:
            return None,"Quota Z non coerente con i comandi della stampa."
        # Also clear the highest Z sent, including previous layers and Z-hop.
        # Avoid a long unexpected move for sequential/multi-height G-code.
        highest=max(z,self.max_z)
        target=min(Z_MAX,max(z+PARK_LIFT,highest+PARK_MIN_CLEARANCE))
        if target-highest<PARK_MIN_CLEARANCE-.001 or target-z>PARK_MAX_EXTRA_LIFT:
            return None,"Spazio verticale insufficiente per un parcheggio sicuro."
        return target,""


class Controller:
    """All normal printcore actions are serialized by a worker thread."""
    def __init__(self, factory=None, gc_factory=None):
        self.events = Queue()
        self.requests = Queue()
        if factory is None:
            from printrun.printcore import printcore
            factory = printcore
        if gc_factory is None:
            from printrun.gcoder import GCode
            gc_factory = GCode
        self.factory, self.gc_factory = factory, gc_factory
        self.core = None
        self.state = "disconnected"
        self.total = 0
        self.sent = 0
        self.last_temp = None
        self.confirmed = False
        self.fault = threading.Event()
        self.finished = threading.Event()
        self.stopping = threading.Event()
        self.last_rx = 0.
        self.connect_time = 0.
        self.connect_problem = None
        self.connect_detail = None
        self.last_poll = 0.
        self.last_progress = 0.
        self.cancel_sent = False
        self.cancel_started = 0.0
        self.park = ParkTracker()
        self.pause_started = None
        self.cancel_phase = None
        self.cancel_query_sent = False
        self.cancel_position = None
        self.cancel_origin = None
        self.cancel_target = None
        self.cancel_park = False
        self.cancel_motion_error = False
        self.cancel_marker = ""
        self.cancel_marker_seen = False
        self.cancel_temp_verified = False
        self.worker = threading.Thread(target=self._run, daemon=True)
        self.worker.start()

    def emit(self, kind, value=None):
        self.events.put((kind,value))

    def status(self, value):
        self.state = value
        self.emit("state",value)

    def request(self, name, *args):
        self.requests.put((name,args))

    def _recv(self, line):
        line = line.strip()
        if not line: return
        self.last_rx = time.monotonic()
        if line != "ok":
            self.emit("rx", line)
        t = temperature(line)
        if t:
            self.last_temp = t
            self.emit("temp",t)
            if t[0] < 0 or t[0] > 240 or t[1] > TEMP_LIMIT:
                self.fault.set()
        if "FIRMWARE_NAME:Marlin" in line:
            self.confirmed = "MACHINE_TYPE:Tronxy X1 Custom" in line
            if not self.confirmed:
                self.connect_problem = "Firmware non compatibile: è richiesto Tronxy X1 Custom R1."
                self.emit("log", self.connect_problem)
        if self.state in {"printing","paused","cancelling","finishing"} and line == "start":
            self.emit("error","Reset della stampante durante la stampa")
            self.fault.set()
        if self.state == "cancelling":
            if re.search(r"unknown command|homing failed|^resend:|^rs\b|^error:",line,re.I):
                self.cancel_motion_error=True
            if line==self.cancel_marker:self.cancel_marker_seen=True
            if self.cancel_marker_seen and self.cancel_phase=="probe" and t and t[1]==0:self.cancel_temp_verified=True
            if self.cancel_marker_seen and self.cancel_query_sent:
                match=POSITION.search(line)
                if match:
                    values=tuple(map(float,match.groups()))
                    if all(math.isfinite(v) for v in values):self.cancel_position=values
        if FATAL.search(line):
            self.emit("error",line)
            self.fault.set()

    def _sendcb(self, line, _parsed=None):
        if self.state in {"printing","paused"}:
            self.park.track(line,time.monotonic())
        if self.state == "cancelling":
            if line.strip() == "M104 S0":self.cancel_sent=True
            elif line.strip() == "M114":self.cancel_query_sent=True
        if line.startswith("N") and self.state in {"printing","paused"}:
            return
        self.emit("tx",line)

    def _error(self, error):
        if self.state == "connecting":
            self.connect_detail = str(error)
            self.emit("log", str(error))
            return
        self.emit("error",str(error))
        # Recoverable checksum/line errors are handled by printcore.
        if FATAL.search(str(error)) or any(token in str(error).lower() for token in ("can't write","connection error","disconnected","thread died")):
            self.fault.set()

    def _disconnect(self):
        c, self.core = self.core, None
        try:
            if c:
                c.disconnect()
        finally:
            self.confirmed = False
            self.last_temp = None

    def _connection_failed(self, message):
        try:
            self._disconnect()
        except Exception as exc:
            self.emit("log", str(exc))
        self.fault.clear()
        self.status("disconnected")
        self.emit("connect_error", message)

    def _emergency(self, reason):
        self.status("stopped")
        self.emit("error",reason + ". Spegnere fisicamente la stampante se non risponde.")
        c = self.core
        if c:
            c.printing = False
            c.paused = False
            # This bypasses the acknowledgement queue. R1 has M112 parser.
            # Firmware kill is not an independent hardware emergency switch.
            try:
                if c.printer:
                    c.printer.write(b"\nM112\n")
                    self.emit("tx","M112 (emergenza)")
            except Exception as exc:
                self.emit("error",f"M112 non consegnato: {exc}")
            try: self._disconnect()
            except Exception as exc: self.emit("error",str(exc))
        self.fault.clear()
        self.finished.clear()

    def _run(self):
        while not self.stopping.is_set():
            try:
                if self.fault.is_set():
                    self._emergency("Errore di comunicazione o termico")
                try: name,args = self.requests.get(timeout=.1)
                except Empty: name,args = "",()
                if name: self._handle(name,*args)
                self._tick()
            except Exception as exc:
                self.emit("error",str(exc))
                if self.state in {"printing","paused","cancelling","finishing"}:
                    self.fault.set()
        if self.core:
            self._disconnect()

    def _handle(self, name, *args):
        if name == "connect":
            if self.core is not None: return
            port, = args
            self.confirmed = False
            self.last_temp = None
            self.finished.clear()
            self.fault.clear()
            self.last_rx = self.connect_time = time.monotonic()
            self.last_poll = 0.
            self.connect_problem = self.connect_detail = None
            self.status("connecting")
            if not os.path.exists(port):
                self._connection_failed(connection_message("no such file"))
                return
            if not os.access(port, os.R_OK | os.W_OK):
                self._connection_failed(connection_message("permission denied"))
                return
            try:
                self.core = self.factory()
                self.core.recvcb = self._recv
                self.core.sendcb = self._sendcb
                self.core.errorcb = self._error
                self.core.endcb = lambda: self.finished.set()
                self.core.onlinecb = lambda: self.emit("log","Risposta seriale ricevuta")
                self.core.connect(port, BAUD)
                # Printcore 2.x can report an opening failure via errorcb,
                # leaving printer=None without raising an exception.
                if getattr(self.core, "printer", None) is None:
                    self._connection_failed(connection_message(self.connect_detail or ""))
            except Exception as exc:
                self.emit("log", str(exc))
                self._connection_failed(connection_message(exc))
        elif name == "stop": self._emergency("Arresto richiesto")
        elif name == "disconnect":
            if self.state in {"printing","paused","finishing","cancelling"} or (self.last_temp and self.last_temp[1] > 0):
                self._emergency("Disconnessione richiesta durante attività")
            else:
                self._disconnect()
                self.status("disconnected")
        elif name == "close":
            if self.state in {"printing","paused","finishing","cancelling"} or (self.last_temp and self.last_temp[1] > 0):
                self._emergency("Chiusura durante attività")
            self.stopping.set()
        elif name == "start":
            if self.state != "ready": raise RuntimeError("Stampante non pronta")
            job,verified = args
            if not verified: raise RuntimeError("Confermare i controlli fisici")
            if self.last_temp is None or self.last_temp[0] <= 0 or self.last_temp[0] >= 240:
                raise RuntimeError("Temperatura non plausibile")
            self.total = len(job.lines)
            self.sent = 0
            self.finished.clear()
            self.park=ParkTracker();self.pause_started=None
            gc = self.gc_factory(job.lines)
            self.status("printing")
            if not self.core.startprint(gc):
                self.status("ready")
                raise RuntimeError("printcore non ha avviato la stampa")
        elif name == "pause":
            if self.state == "printing":
                self.pause_started=time.monotonic()
                self.status("paused")
                self.core.pause()
                self.finished.clear()
        elif name == "resume":
            if self.state == "paused":
                if self.pause_started is None or time.monotonic()-self.pause_started>PARK_IDLE_LIMIT:self.park.valid=False
                self.pause_started=None
                self.finished.clear()
                self.status("printing")
                self.core.resume()
        elif name == "cancel":
            if self.state not in {"printing","paused"}:return
            requested=bool(args[0]) if args else True
            # A resend in flight or an old pause makes the physical position uncertain.
            if getattr(self.core,"resendfrom",-1)>=0 or (self.state=="paused" and (self.pause_started is None or time.monotonic()-self.pause_started>PARK_IDLE_LIMIT)):
                self.park.valid=False
            self.cancel_sent=False;self.cancel_started=time.monotonic()
            self.cancel_park=requested;self.cancel_motion_error=False;self.cancel_temp_verified=False
            self.cancel_origin=self.cancel_target=None
            # Keep tracking until the print sender has actually stopped.
            self.core.cancelprint()
            self.finished.clear();self.last_temp=None
            self.status("cancelling")
            # Switch off heat before the planner barrier. Never control the heatsink fan.
            # M109 in progress can delay these commands; emergency M112 remains independent.
            self._cancel_probe("probe",["M104 S0","M107"],"Spegnimento ugello e verifica posizione…",measure_temp=True)
        elif name == "tune":
            # A narrow, validated priority channel for live overrides.
            if self.state not in {"ready","printing","paused"}:return
            key,value,verified=args
            if not verified or isinstance(value,bool) or not isinstance(value,int):raise RuntimeError("Verifica controlli fisici richiesta")
            limits={"speed":(50,100,"M220"),"flow":(80,110,"M221"),"fan":(0,100,"M106")}
            if key not in limits:raise RuntimeError("Regolazione sconosciuta")
            lo,hi,code=limits[key]
            if not lo<=value<=hi:raise RuntimeError("Regolazione fuori limite")
            cmd=("M107" if value==0 else f"M106 S{round(value*255/100)}") if key=="fan" else f"{code} S{value}"
            # Avoid creating an unbounded priority queue during a blocking heat-up.
            if not self.core.priqueue.empty() and self.state in {"printing","paused"}:
                self.emit("log","Regolazione non accodata: attendi la risposta ai comandi precedenti.")
                return
            self.core.send_now(cmd)
        elif name == "command":
            if self.state != "ready": raise RuntimeError("Controllo manuale solo a stampante pronta")
            commands, verified = args
            for cmd in commands:
                if cmd not in ALLOWED_CONSOLE and not verified:
                    raise RuntimeError("Confermare i controlli fisici")
                self.core.send_now(cmd)
        else:
            raise ValueError(f"Azione sconosciuta: {name}")

    def _cancel_probe(self,phase,commands,message,measure_temp=False):
        self.cancel_phase=phase
        self.cancel_position=None;self.cancel_query_sent=False
        # The idle Printcore sender does not await each ACK. A unique M118
        # echo after M400 distinguishes the following position report from a
        # previous report (G28 itself emits coordinates on this firmware).
        self.cancel_marker=f"H3D_PARK_{phase}_{secrets.token_hex(4)}";self.cancel_marker_seen=False
        self.emit("cancel_status",message)
        for cmd in [*commands,"M400",f"M118 {self.cancel_marker}",*(["M105"] if measure_temp else []),"M114"]:
            self.core.send_now(cmd)

    def _cancel_complete(self,parked,reason=""):
        self.cancel_phase=None;self.cancel_query_sent=False
        self.status("ready")
        self.emit("cancelled",(self.sent,self.total,parked,reason))
        self.emit("log",("Stampa annullata: target 0 °C, Home XY confermato, Z sollevato." if parked else "Stampa annullata: target 0 °C. Parcheggio non completato. "+reason))

    def _cancel_tick(self,now):
        c=self.core
        if self.fault.is_set():return
        if now-self.cancel_started>120 or now-self.last_rx>60 or not c.online:
            self.fault.set();return
        if not (self.cancel_sent and self.cancel_temp_verified and self.last_temp and self.last_temp[1]==0 and self.cancel_marker_seen and self.cancel_position is not None and c.priqueue.empty()):return
        pos=self.cancel_position
        if self.cancel_phase=="probe":
            if not self.cancel_park:self._cancel_complete(False,"Richiesto annullamento senza movimento.");return
            if self.cancel_motion_error:self._cancel_complete(False,"Risposta seriale non affidabile.");return
            target,reason=self.park.target(pos,now)
            if target is None:self._cancel_complete(False,reason);return
            self.cancel_origin=pos;self.cancel_target=target
            self._cancel_probe("lift",["G90",f"G1 Z{target:.3f} F90"],f"Sollevamento Z a {target:.2f} mm…")
        elif self.cancel_phase=="lift":
            if self.cancel_motion_error or any(abs(pos[i]-self.cancel_origin[i])>.15 for i in (0,1)) or abs(pos[2]-self.cancel_target)>.15:
                self._cancel_complete(False,"Sollevamento Z non confermato: Home XY evitato.");return
            # R0 disables any extra Z raise in this Marlin version. Never home Z.
            self._cancel_probe("home",["G28 X Y R0"],"Ritorno a Home XY…")
        elif self.cancel_phase=="home":
            # R1 minima are -4.25/-14.25. Accept firmware reporting zero at
            # the endstops as well (logical coordinates); Z must stay raised.
            ok=(not self.cancel_motion_error and min(abs(pos[0]+4.25),abs(pos[0]))<=.2 and min(abs(pos[1]+14.25),abs(pos[1]))<=.2 and abs(pos[2]-self.cancel_target)<=.15)
            self._cancel_complete(ok,"" if ok else "Home XY non confermato. Controlla la posizione.")

    def _tick(self):
        c = self.core
        if not c: return
        now = time.monotonic()
        if self.state == "connecting":
            if self.connect_problem:
                self._connection_failed(self.connect_problem)
                return
            if c.online and now-self.last_poll>=1.5:
                c.send_now("M115")
                c.send_now("M105")
                self.last_poll=now
            if c.online and self.confirmed and self.last_temp:
                self.status("ready")
            elif now-self.connect_time>25:
                self._connection_failed("La stampante non risponde. Controlla che sia accesa e che usi il firmware Custom R1.")
                return
        if self.state in {"ready","printing","paused","finishing","cancelling"} and c.read_thread is not None and not c.read_thread.is_alive():
            self.fault.set()
            return
        if self.state in {"ready","printing","paused","finishing"} and now-self.last_poll>=2.:
            # One request only; never build a backlog while M109 blocks.
            if c.priqueue.empty() and (self.state != "printing" or c.clear):
                c.send_now("M105")
            self.last_poll=now
        if self.state in {"ready","paused","finishing","cancelling"} and self.last_temp and self.last_temp[1] > 0 and now-self.last_rx>30:
            self.fault.set()
        if self.state == "printing":
            if not c.online:
                self.fault.set()
            if now-self.last_progress>.25:
                self.sent=max(self.sent, int(c.queueindex))
                self.emit("progress",(min(self.sent,self.total),self.total))
                self.last_progress=now
            if self.finished.is_set():
                self.finished.clear()
                if c.paused:
                    self.status("paused")
                elif not c.printing and c.queueindex==0 and not self.fault.is_set():
                    self.emit("progress",(self.total,self.total))
                    self.status("finishing")
                    # File includes M400 and M104 S0; require an actual
                    # subsequent temperature report with target zero.
                    self.last_temp=None
                else:
                    self.fault.set()
            # M109 may wait several minutes; firmware reports heatup progress.
            if now-self.last_rx>60: self.fault.set()
        elif self.state == "cancelling":
            self._cancel_tick(now)
        elif self.state == "finishing":
            if self.last_temp and self.last_temp[1]==0:
                self.status("ready")
                self.emit("log","Trasferimento terminato, target hotend a 0 °C")
            elif now-self.last_rx>60:
                self.fault.set()
