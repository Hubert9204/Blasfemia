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


def setting_ranges():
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
    ranges.update({
        'extrusion_width':(.35,.6,'Larghezza linea'), 'flow':(80,120,'Flusso'),
        'first_speed':(5,30,'Velocità primo strato'), 'outer_speed':(10,45,'Parete esterna'),
        'infill_speed':(10,60,'Velocità riempimento'), 'z_hop':(0,1,'Sollevamento Z'),
        'support_threshold':(0,80,'Angolo supporti'), 'support_gap':(.1,.4,'Distanza Z supporti'),
        'support_tree_distance':(1,5,'Distanza punte organiche'), 'support_tree_density':(10,30,'Densità punte organiche'),
        'support_tree_tip':(.6,1.4,'Diametro punte organiche'), 'support_tree_diameter':(1.6,3.2,'Diametro rami organici'),
        'support_tree_preferred':(20,40,'Angolo preferito rami'),
        'support_spacing':(1,8,'Spaziatura supporti'), 'support_xy_gap':(.2,1.2,'Distanza XY supporti'), 'skirts':(0,3,'Linee skirt'),
        'skirt_distance':(1,10,'Distanza skirt'), 'price_kg':(0,1000,'Costo kg'),
        'density':(.5,2,'Densità filamento'),
        'fill_angle':(0,360,'Angolo riempimento'),'infill_overlap':(0,50,'Sovrapposizione riempimento'),
        'elephant_foot':(0,.4,'Compensazione primo strato'),'xy_comp':(-.4,.4,'Compensazione XY'),
        'retract_min_travel':(0,10,'Viaggio minimo retrazione'),'bridge_speed':(10,40,'Velocità ponti'),
        'bridge_flow':(70,110,'Flusso ponti'),'min_layer_time':(0,60,'Tempo minimo strato'),
        'volumetric_limit':(1,6,'Flusso volumetrico massimo'),
        'support_interface_layers':(0,6,'Strati interfaccia supporti'),'support_interface_spacing':(0,2,'Spaziatura interfaccia'),
        'brim_gap':(0,.4,'Distanza brim'),
    })
    return ranges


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
    infill_pattern: str = 'gyroid'
    seam: str = 'aligned'
    wall_generator: str = 'arachne'
    extrusion_width: float = .45
    flow: float = 100
    first_speed: float = 18
    outer_speed: float = 25
    infill_speed: float = 35
    z_hop: float = 0
    wipe: bool = False
    support_style: str = 'organic'
    support_threshold: int = 40
    support_gap: float = .25
    support_spacing: float = 3.5
    support_buildplate_only: bool = True
    support_xy_gap: float = .5
    support_skip_bridges: bool = True
    support_protect_cavities: bool = True
    support_tree_distance: float = 2.0
    support_tree_density: int = 12
    support_tree_tip: float = .8
    support_tree_diameter: float = 2.0
    support_tree_preferred: int = 30
    skirts: int = 0
    skirt_distance: float = 6
    ironing: bool = False
    price_kg: float = 0
    density: float = 1.24
    top_pattern: str = 'monotonic'
    bottom_pattern: str = 'monotonic'
    fill_angle: int = 45
    infill_overlap: int = 25
    elephant_foot: float = 0
    xy_comp: float = 0
    outer_first: bool = False
    extra_perimeters: bool = False
    avoid_crossing: bool = False
    retract_min_travel: float = 2
    retract_crossing_only: bool = False
    bridge_speed: float = 25
    bridge_flow: int = 100
    min_layer_time: int = 5
    volumetric_limit: float = 6
    support_interface_layers: int = 2
    support_interface_spacing: float = .25
    brim_type: str = 'outer_only'
    brim_gap: float = 0

    def validate(self, mesh: Mesh | None = None):
        ranges = setting_ranges()
        integers = {'fill_angle','infill_overlap','bridge_flow','min_layer_time','support_interface_layers','support_threshold','support_tree_density','support_tree_preferred','skirts','infill','walls','top_layers','bottom_layers','temperature','first_temperature','fan'}
        for key,(low,high,label) in ranges.items():
            val = getattr(self,key)
            if isinstance(val,bool) or not isinstance(val,(int,float)) or not math.isfinite(val) or not low <= val <= high or (key in integers and int(val) != val):
                raise ValueError(f"{label}: valore consentito {low:g}–{high:g}.")
        for key in ('support','wipe','support_buildplate_only','ironing','outer_first','extra_perimeters','avoid_crossing','retract_crossing_only','support_skip_bridges','support_protect_cavities'):
            if type(getattr(self,key)) is not bool:raise ValueError(f'{key}: seleziona sì o no.')
        for key,choices in {
            'infill_pattern':('gyroid','rectilinear','grid','honeycomb','cubic','triangles','concentric','lightning','adaptivecubic'),
            'seam':('nearest','aligned','rear','random'), 'wall_generator':('classic','arachne'),
            'support_style':('grid','snug','organic'),
            'top_pattern':('rectilinear','monotonic','monotoniclines','concentric','hilbertcurve'),
            'bottom_pattern':('rectilinear','monotonic','monotoniclines','concentric','hilbertcurve'),
            'brim_type':('outer_only','inner_only','outer_and_inner')
        }.items():
            if getattr(self,key) not in choices:raise ValueError(f'{key}: opzione non valida.')
        if mesh:
            x,y,z = (d*self.scale/100 for d in mesh.dimensions)
            from .scene import margin_for
            margin = margin_for(self)
            if max(x,y)+2*margin > BED or z+self.z_hop > BED:
                raise ValueError("Il modello scalato, compresi brim e margine, non entra nel volume X1 (150 × 150 × 150 mm).")
        return self


def profile(settings: Settings) -> str:
    """Entire explicit printer profile; no saved third-party GUI presets."""
    s = settings.validate()
    v = lambda x: f'{x:g}'
    cfg = {
        'printer_technology':'FFF', 'bed_shape':'0x0,150x0,150x150,0x150', 'max_print_height':'150',
        'nozzle_diameter':'0.4', 'filament_diameter':'1.75', 'filament_type':'PLA','filament_density':v(s.density), 'filament_cost':v(s.price_kg),
        'printer_model':'', 'gcode_flavor':'marlin', 'binary_gcode':'0', 'gcode_label_objects':'disabled',
        'gcode_comments':'0', 'use_relative_e_distances':'0', 'use_volumetric_e':'0',
        'bed_temperature':'0', 'first_layer_bed_temperature':'0',
        'temperature':v(s.temperature), 'first_layer_temperature':v(s.first_temperature),
        'layer_height':v(s.layer), 'first_layer_height':v(s.first_layer),
        'extrusion_width':v(s.extrusion_width), 'first_layer_extrusion_width':v(s.extrusion_width),
        'fill_density':v(s.infill)+'%', 'fill_pattern':s.infill_pattern if s.infill < 100 else 'rectilinear', 'seam_position':s.seam, 'perimeter_generator':s.wall_generator, 'ironing':'1' if s.ironing else '0', 'ironing_speed':v(min(s.speed,15)),
        'top_fill_pattern':s.top_pattern, 'bottom_fill_pattern':s.bottom_pattern,
        'fill_angle':v(s.fill_angle),'infill_overlap':v(s.infill_overlap)+'%',
        'elefant_foot_compensation':v(s.elephant_foot),'xy_size_compensation':v(s.xy_comp),
        'external_perimeters_first':'1' if s.outer_first else '0','extra_perimeters':'1' if s.extra_perimeters else '0',
        'perimeters':v(s.walls), 'top_solid_layers':v(s.top_layers), 'bottom_solid_layers':v(s.bottom_layers),
        'perimeter_speed':v(s.speed), 'external_perimeter_speed':v(min(s.speed,s.outer_speed)),
        'small_perimeter_speed':v(min(s.speed,20)), 'infill_speed':v(min(s.speed,s.infill_speed)),
        'solid_infill_speed':v(min(s.speed,30)), 'top_solid_infill_speed':v(min(s.speed,25)),
        'gap_fill_speed':v(min(s.speed,20)), 'bridge_speed':v(min(s.speed,s.bridge_speed)), 'bridge_flow_ratio':v(s.bridge_flow/100),
        'first_layer_speed':v(min(s.speed,s.first_speed)), 'max_print_speed':v(s.speed),
        'travel_speed':v(s.travel), 'travel_speed_z':'2',
        'retract_length':v(s.retraction), 'retract_speed':v(s.retract_speed), 'deretract_speed':v(s.retract_speed),
        'retract_lift':v(s.z_hop),'retract_before_travel':v(s.retract_min_travel),'only_retract_when_crossing_perimeters':'1' if s.retract_crossing_only else '0','avoid_crossing_perimeters':'1' if s.avoid_crossing else '0', 'use_firmware_retraction':'0', 'wipe':'1' if s.wipe else '0',
        'filament_max_volumetric_speed':v(s.volumetric_limit), 'extrusion_multiplier':v(s.flow/100),
        'cooling':'1', 'fan_always_on':'1' if s.fan else '0', 'min_fan_speed':v(s.fan), 'max_fan_speed':v(s.fan),
        'bridge_fan_speed':v(s.fan), 'disable_fan_first_layers':'2', 'full_fan_speed_layer':'3',
        'enable_dynamic_fan_speeds':'0', 'min_print_speed':'10','slowdown_below_layer_time':v(s.min_layer_time),
        'skirts':v(s.skirts), 'skirt_distance':v(s.skirt_distance), 'brim_width':v(s.brim), 'brim_type':s.brim_type, 'brim_separation':v(s.brim_gap),
        'support_material':'1' if s.support else '0', 'support_material_auto':'1',
        'support_material_speed':v(min(s.speed,30)), 'support_material_xy_spacing':v(s.support_xy_gap), 'dont_support_bridges':'1' if s.support_skip_bridges else '0', 'support_material_interface_speed':'80%',
        'support_material_contact_distance':v(s.support_gap), 'support_material_buildplate_only':'1' if s.support_buildplate_only else '0', 'support_material_style':s.support_style,'support_material_threshold':v(s.support_threshold),'support_material_spacing':v(s.support_spacing), 'support_material_interface_layers':v(s.support_interface_layers),'support_material_interface_spacing':v(s.support_interface_spacing),
        'support_tree_branch_distance':v(s.support_tree_distance), 'support_tree_top_rate':v(s.support_tree_density)+'%',
        'support_tree_tip_diameter':v(s.support_tree_tip), 'support_tree_branch_diameter':v(s.support_tree_diameter),
        'support_tree_angle':'40', 'support_tree_angle_slow':v(s.support_tree_preferred),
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
    preview: object = None
    weight: str = "—"
    cost: str = "—"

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
    return _slice(mesh, settings, cancel, engine)

def slice_scene(objects, settings, cancel=None, engine=None):
    return _slice(None, settings, cancel, engine, tuple(objects))

def _slice(mesh, settings, cancel=None, engine=None, objects=None):
    if objects is not None:
        from .scene import validate_scene, write_plate, write_painted_plate
        validate_scene(objects,settings)
    else:settings.validate(mesh)
    engine = engine or find_engine()
    if not engine:
        raise SliceError("Motore di slicing non installato. Aggiorna Heretic 3D con install.sh.")
    cancel = cancel or threading.Event()
    folder = Path(tempfile.mkdtemp(prefix='blasfemia-slice-'))
    proc = None
    try:
        source = folder/'model.stl'
        if objects is not None:
            painted=objects
            if settings.support and settings.support_protect_cavities and settings.support_buildplate_only:
                from .raster import occluded_support_faces
                painted=[o.move(blocked=o.blocked|occluded_support_faces(o,cancel)) for o in objects]
            if settings.support and any(o.blocked for o in painted):
                source=folder/'model.3mf';write_painted_plate(source,painted,cancel)
            else:write_plate(source,objects)
        else:
            if mesh.path.stat().st_size>MAX_STL: raise SliceError("Il modello è diventato troppo grande.")
            shutil.copyfile(mesh.path,source)
            settings.validate(read_stl(source))
        config = folder/'x1.ini'; config.write_text(profile(settings),encoding='utf-8')
        output = folder/((objects[0].asset.name.rsplit('.',1)[0][:100] if len(objects)==1 else 'Piatto')+'.gcode' if objects is not None else mesh.path.stem[:100]+'.gcode')
        data = folder/'engine-data';data.mkdir()
        log = folder/'engine.log'
        if cancel.is_set(): raise SliceError("Slicing annullato.")
        command=[engine,'--datadir',str(data),'--load',str(config),'--config-compatibility','disable','--export-gcode']+(['--dont-arrange'] if objects is not None else ['--center','75,75','--scale',f'{settings.scale:g}%'])+['--output',str(output),str(source)]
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
        layers=0; estimate='—'; filament='—'; weight='—'; cost='—'
        with output.open(encoding='utf-8',errors='replace') as f:
            for line in f:
                if line.strip()==';LAYER_CHANGE': layers+=1
                if line.startswith('; estimated printing time (normal mode) = '): estimate=line.split(' = ',1)[1].strip()
                elif line.startswith('; filament used [mm] = '):
                    try: filament=f'{float(line.split(" = ",1)[1].strip())/1000:.2f} m'
                    except ValueError: pass
                elif line.startswith('; filament used [g] = '):weight=line.split(' = ',1)[1].strip()+' g'
                elif line.startswith('; total filament cost = '):cost=line.split(' = ',1)[1].strip()+' €'
        from .toolpaths import read_layers
        preview=read_layers(output,cancel)
        return SliceResult(job,estimate,filament,layers,folder,preview,weight,cost if settings.price_kg else '—')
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
