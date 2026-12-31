"""Shared labels and field groups for slicing settings."""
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
 ('Genera supporti','support',bool),('Tipo supporti','support_style',('grid','snug','organic')),('Solo dal piano','support_buildplate_only',bool),('Proteggi cavità (stima)','support_protect_cavities',bool),('Salta ponti riconosciuti','support_skip_bridges',bool),('Angolo (0 = auto)','support_threshold',int),('Distanza Z (mm)','support_gap',float),('Distanza XY (mm)','support_xy_gap',float),('Spaziatura griglia (mm)','support_spacing',float),
 ('Distanza punte','support_tree_distance',float),('Densità punte (%)','support_tree_density',int),('Diametro punte (mm)','support_tree_tip',float),('Diametro rami (mm)','support_tree_diameter',float),('Angolo rami (°)','support_tree_preferred',int),('Brim (mm)','brim',float),('Linee skirt','skirts',int),('Distanza skirt (mm)','skirt_distance',float),
 ('Strati interfaccia','support_interface_layers',int),('Spaziatura interfaccia (mm)','support_interface_spacing',float),
 ('Tipo brim','brim_type',('outer_only','inner_only','outer_and_inner')),('Distanza brim (mm)','brim_gap',float)]
}
FIELDS=[x for fields in GROUPS.values() for x in fields]
TRANS=(('X','x'),('Y','y'),('Scala %','scale'),('Rot. X°','rx'),('Rot. Y°','ry'),('Rot. Z°','rz'))
