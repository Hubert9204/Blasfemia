"""Local STL preparation and isolated PrusaSlicer CLI integration.

The original STL is never modified. The engine is an external executable;
no graphical PrusaSlicer session, user presets, or network are needed.
"""
from __future__ import annotations

import math
import os
import random
import shutil
import signal
import struct
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .core import CODE, PARAM, TEMP_LIMIT, Job, load_job

BED = 150.0
MAX_STL = 100_000_000
MAX_TRIANGLES = 2_000_000
SAMPLES = 2500


@dataclass(frozen=True)
class Mesh:
    path: Path
    minimum: tuple[float, float, float]
    maximum: tuple[float, float, float]
    triangles: tuple
    count: int

    @property
    def dimensions(self):
        return tuple(b - a for a, b in zip(self.minimum, self.maximum))


def read_stl(path) -> Mesh:
    """Accept binary and ASCII STL, compute full bounds and a bounded preview."""
    path = Path(path).absolute()
    size = path.stat().st_size
    if not 15 <= size <= MAX_STL:
        raise ValueError("File STL vuoto o troppo grande (massimo 100 MB).")
    minimum = [math.inf] * 3
    maximum = [-math.inf] * 3
    sample = []
    rng = random.Random(0)
    count = 0

    def triangle(vertices):
        nonlocal count
        count += 1
        if count > MAX_TRIANGLES:
            raise ValueError("STL troppo complesso (massimo 2 milioni di triangoli).")
        for vertex in vertices:
            for i, v in enumerate(vertex):
                if not math.isfinite(v) or abs(v) > 1_000_000:
                    raise ValueError("Coordinate STL non valide.")
                minimum[i] = min(minimum[i], v)
                maximum[i] = max(maximum[i], v)
        vertices = tuple(tuple(v) for v in vertices)
        if len(sample) < SAMPLES:
            sample.append(vertices)
        else:
            i = rng.randrange(count)
            if i < SAMPLES:
                sample[i] = vertices

    with path.open('rb') as f:
        header = f.read(84)
        n = struct.unpack_from('<I', header, 80)[0] if len(header) == 84 else -1
        if n > 0 and size == 84 + 50 * n:
            if n > MAX_TRIANGLES:
                raise ValueError("STL troppo complesso.")
            record = struct.Struct('<12fH')
            for _ in range(n):
                values = record.unpack(f.read(record.size))
                triangle((values[3:6], values[6:9], values[9:12]))
        else:
            f.seek(0)
            vertices = []
            first = f.readline(4096)
            if not first.strip().lower().startswith(b'solid'):
                raise ValueError("Formato STL non valido o file danneggiato.")
            ended = False
            for raw in f:
                if len(raw) > 4096:
                    raise ValueError("Riga STL non valida.")
                parts = raw.split()
                if not parts:
                    continue
                if parts[0].lower() == b'vertex':
                    if len(parts) != 4:
                        raise ValueError("Vertice STL non valido.")
                    vertices.append(tuple(float(v) for v in parts[1:]))
                    if len(vertices) == 3:
                        triangle(vertices)
                        vertices = []
                elif parts[0].lower() == b'endsolid':
                    ended = True
            if vertices or not ended:
                raise ValueError("STL ASCII incompleto.")
    if not count or any(b <= a for a, b in zip(minimum, maximum)):
        raise ValueError("Il modello non ha un volume tridimensionale valido.")
    return Mesh(path, tuple(minimum), tuple(maximum), tuple(sample), count)


@dataclass(frozen=True)
class Settings:
    layer: float = .20
    first_layer: float = .24
    infill: int = 15
    walls: int = 2
    top_layers: int = 4
    bottom_layers: int = 4
    temperature: int = 200
    first_temperature: int = 200
    speed: float = 35
    travel: float = 65
    retraction: float = 3
    retract_speed: float = 20
    fan: int = 0
    brim: float = 3
    support: bool = False
    scale: float = 100

    def validate(self, mesh: Mesh | None = None):
        ranges = {
            'layer': (.10, .28, 'Altezza strato'), 'first_layer': (.12, .28, 'Primo strato'),
            'infill': (0, 100, 'Riempimento'), 'walls': (1, 8, 'Pareti'),
            'top_layers': (0, 12, 'Strati superiori'), 'bottom_layers': (0, 12, 'Strati inferiori'),
            'temperature': (170, TEMP_LIMIT, 'Temperatura ugello'),
            'first_temperature': (170, TEMP_LIMIT, 'Temperatura primo strato'),
            'speed': (10, 60, 'Velocità stampa'), 'travel': (20, 80, 'Velocità viaggio'),
            'retraction': (0, 6.5, 'Retrazione'), 'retract_speed': (5, 25, 'Velocità retrazione'),
            'fan': (0, 100, 'Ventola pezzo'), 'brim': (0, 10, 'Brim'), 'scale': (1, 500, 'Scala'),
        }
        integers = {'infill','walls','top_layers','bottom_layers','temperature','first_temperature','fan'}
        for key,(low,high,label) in ranges.items():
            val = getattr(self,key)
            if isinstance(val,bool) or not isinstance(val,(int,float)) or not math.isfinite(val) or not low <= val <= high or (key in integers and int(val) != val):
                raise ValueError(f"{label}: valore consentito {low:g}–{high:g}.")
        if not isinstance(self.support,bool):
            raise ValueError("Supporti: seleziona sì o no.")
        if mesh:
            x,y,z = (d*self.scale/100 for d in mesh.dimensions)
            margin = self.brim + (4 if self.support else 1)
            if max(x,y)+2*margin > BED or z > BED:
                raise ValueError("Il modello scalato, compresi brim e margine, non entra nel volume X1 (150 × 150 × 150 mm).")
        return self


def profile(settings: Settings) -> str:
    """Entire explicit printer profile; no saved third-party GUI presets."""
    s = settings.validate()
    v = lambda x: f'{x:g}'
    cfg = {
        'printer_technology':'FFF', 'bed_shape':'0x0,150x0,150x150,0x150', 'max_print_height':'150',
        'nozzle_diameter':'0.4', 'filament_diameter':'1.75', 'filament_type':'PLA','filament_density':'1.24',
        'printer_model':'', 'gcode_flavor':'marlin', 'binary_gcode':'0', 'gcode_label_objects':'disabled',
        'gcode_comments':'0', 'use_relative_e_distances':'0', 'use_volumetric_e':'0',
        'bed_temperature':'0', 'first_layer_bed_temperature':'0',
        'temperature':v(s.temperature), 'first_layer_temperature':v(s.first_temperature),
        'layer_height':v(s.layer), 'first_layer_height':v(s.first_layer),
        'extrusion_width':'0.45', 'first_layer_extrusion_width':'0.45',
        'fill_density':v(s.infill)+'%', 'fill_pattern':'gyroid' if s.infill < 100 else 'rectilinear',
        'perimeters':v(s.walls), 'top_solid_layers':v(s.top_layers), 'bottom_solid_layers':v(s.bottom_layers),
        'perimeter_speed':v(s.speed), 'external_perimeter_speed':v(min(s.speed,30)),
        'small_perimeter_speed':v(min(s.speed,20)), 'infill_speed':v(s.speed),
        'solid_infill_speed':v(min(s.speed,30)), 'top_solid_infill_speed':v(min(s.speed,25)),
        'gap_fill_speed':v(min(s.speed,20)), 'bridge_speed':v(min(s.speed,25)),
        'first_layer_speed':v(min(s.speed,18)), 'max_print_speed':v(s.speed),
        'travel_speed':v(s.travel), 'travel_speed_z':'2',
        'retract_length':v(s.retraction), 'retract_speed':v(s.retract_speed), 'deretract_speed':v(s.retract_speed),
        'retract_lift':'0', 'use_firmware_retraction':'0', 'wipe':'0',
        'filament_max_volumetric_speed':'6', 'extrusion_multiplier':'1',
        'cooling':'1', 'fan_always_on':'1' if s.fan else '0', 'min_fan_speed':v(s.fan), 'max_fan_speed':v(s.fan),
        'bridge_fan_speed':v(s.fan), 'disable_fan_first_layers':'2', 'full_fan_speed_layer':'3',
        'enable_dynamic_fan_speeds':'0', 'min_print_speed':'10',
        'skirts':'0', 'brim_width':v(s.brim), 'brim_type':'outer_only',
        'support_material':'1' if s.support else '0', 'support_material_auto':'1',
        'support_material_speed':v(min(s.speed,30)), 'support_material_interface_speed':'80%',
        'support_material_contact_distance':'0.2', 'support_material_buildplate_only':'0',
        'machine_limits_usage':'time_estimate_only', 'remaining_times':'0',
        'machine_max_feedrate_x':'80,80', 'machine_max_feedrate_y':'80,80', 'machine_max_feedrate_z':'2,2', 'machine_max_feedrate_e':'25,25',
        'machine_max_acceleration_x':'400,400', 'machine_max_acceleration_y':'400,400', 'machine_max_acceleration_z':'40,40', 'machine_max_acceleration_e':'1000,1000',
        'machine_max_acceleration_extruding':'250,250', 'machine_max_acceleration_retracting':'1000,1000', 'machine_max_acceleration_travel':'400,400',
        'default_acceleration':'0', 'perimeter_acceleration':'0', 'infill_acceleration':'0', 'bridge_acceleration':'0',
        'external_perimeter_acceleration':'0', 'solid_infill_acceleration':'0', 'top_solid_infill_acceleration':'0', 'first_layer_acceleration':'0', 'travel_acceleration':'0',
        'start_gcode':r'G90\nM82\nG28\nM109 S[first_layer_temperature]\nG92 E0',
        'end_gcode':r'M400\nM104 S0\nM107',
         'before_layer_gcode':'', 'layer_gcode':'',
        'toolchange_gcode':'', 'between_objects_gcode':'', 'post_process':'',
    }
    return '\n'.join(f'{k} = {value}' for k,value in cfg.items())+'\n'


def find_engine() -> str | None:
    override = os.environ.get('BLASFEMIA_SLICER')
    if override:
        return shutil.which(override)
    return shutil.which('prusa-slicer') or shutil.which('PrusaSlicer')


class SliceError(RuntimeError):
    pass


@dataclass
class SliceResult:
    job: Job
    estimate: str
    filament: str
    layers: int
    folder: Path

    def close(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def export(self, destination):
        dest = Path(destination)
        if dest.suffix.lower() not in {'.gcode','.gco','.g'}:
            raise ValueError("Scegli un nome con estensione .gcode.")
        # Atomic export; the generated source and destination may be on different disks.
        fd, scratch = tempfile.mkstemp(prefix='.blasfemia-',suffix='.tmp',dir=dest.parent)
        try:
            with os.fdopen(fd,'wb') as out, self.job.path.open('rb') as source:
                shutil.copyfileobj(source,out)
            os.replace(scratch,dest)
        finally:
            if os.path.exists(scratch): os.unlink(scratch)


def verify_generated(job: Job):
    """Additional bounds check for G-code from our own controlled CLI profile.

    Not a general-purpose G-code interpreter. Never permits external macros.
    """
    xyz = dict(X=0.,Y=0.,Z=0.)
    absolute = True
    allowed = {'G0','G1','G4','G21','G28','G90','G91','G92','M82','M83','M104','M106','M107','M109','M117','M73','M400','T0'}
    hotend_wait = False
    homed = False
    for line in job.lines:
        m=CODE.match(line)
        cmd=m.group(1).upper()+str(int(m.group(2)))
        if cmd not in allowed:
            raise SliceError(f"Comando non previsto dal profilo X1: {cmd}.")
        params = dict((a.upper(),float(b)) for a,b in PARAM.findall(line[m.end():]))
        if cmd=='G90': absolute=True
        elif cmd=='G91': absolute=False
        elif cmd=='G28':
            xyz=dict(X=0.,Y=0.,Z=0.); homed=True
        elif cmd=='M109' and params.get('S',params.get('R',0))>=170: hotend_wait=True
        elif cmd=='G92' and any(a in params for a in xyz):
            raise SliceError("Il G-code generato modifica gli offset XYZ.")
        elif cmd in {'G0','G1'}:
            if not homed: raise SliceError("Movimento generato prima dell'home.")
            if 'E' in params and not hotend_wait: raise SliceError("Estrusione generata prima del riscaldamento.")
            for a in xyz:
                if a in params: xyz[a]=params[a] if absolute else xyz[a]+params[a]
                if not -0.0001<=xyz[a]<=BED+0.0001: raise SliceError(f"Percorso oltre il volume X1: {a}={xyz[a]:g} mm.")
    if not homed or not hotend_wait or not job.segments:
        raise SliceError("Il motore non ha prodotto un percorso di stampa valido.")


def slice_model(mesh: Mesh, settings: Settings, cancel: threading.Event | None = None, engine: str | None = None) -> SliceResult:
    settings.validate(mesh)
    engine = engine or find_engine()
    if not engine:
        raise SliceError("Motore di slicing non installato. Aggiorna Blasfemia con install.sh.")
    cancel = cancel or threading.Event()
    folder = Path(tempfile.mkdtemp(prefix='blasfemia-slice-'))
    proc = None
    try:
        source = folder/'model.stl'
        if mesh.path.stat().st_size>MAX_STL: raise SliceError("Il modello è diventato troppo grande.")
        shutil.copyfile(mesh.path,source)
        # Revalidate the snapshot: the original may have changed after import.
        settings.validate(read_stl(source))
        config = folder/'x1.ini'; config.write_text(profile(settings),encoding='utf-8')
        output = folder/(mesh.path.stem[:100]+'.gcode')
        data = folder/'engine-data';data.mkdir()
        log = folder/'engine.log'
        if cancel.is_set(): raise SliceError("Slicing annullato.")
        command=[engine,'--datadir',str(data),'--load',str(config),'--export-gcode','--center','75,75','--scale',f'{settings.scale:g}%','--output',str(output),str(source)]
        with log.open('wb') as stream:
            proc=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
            deadline=time.monotonic()+300
            while proc.poll() is None:
                if cancel.wait(.1) or time.monotonic()>deadline:
                    raise SliceError("Slicing annullato." if cancel.is_set() else "Slicing interrotto: tempo massimo di 5 minuti superato.")
        if proc.returncode or not output.is_file():
            with log.open('rb') as f:
                f.seek(max(0,log.stat().st_size-3000));detail=f.read().decode('utf-8','replace').strip()
            raise SliceError("Il motore non ha completato lo slicing.\n"+detail)
        job=load_job(output)
        verify_generated(job)
        layers=0; estimate='—'; filament='—'
        with output.open(encoding='utf-8',errors='replace') as f:
            for line in f:
                if line.strip()==';LAYER_CHANGE': layers+=1
                if line.startswith('; estimated printing time (normal mode) = '): estimate=line.split(' = ',1)[1].strip()
                elif line.startswith('; filament used [mm] = '):
                    try: filament=f'{float(line.split(" = ",1)[1].strip())/1000:.2f} m'
                    except ValueError: pass
        return SliceResult(job,estimate,filament,layers,folder)
    except BaseException:
        if proc is not None and proc.poll() is None:
            try: os.killpg(proc.pid,signal.SIGTERM)
            except ProcessLookupError: pass
            try: proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                try: os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError: pass
                proc.wait()
        shutil.rmtree(folder,ignore_errors=True)
        raise
