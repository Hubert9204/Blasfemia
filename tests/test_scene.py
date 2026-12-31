import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
import numpy as np
from blasfemia.scene import Placed,arrange,read_asset,make_asset,validate_scene,save_project,load_project,lay_face,fit_object
from blasfemia.slicer import Settings,find_engine,slice_scene,profile
from blasfemia.profiles import load_profiles,save_profile
from blasfemia.toolpaths import read_layers
from test_slicer import cube

class SceneTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.asset=read_asset(cube(self.root/'cube.stl',binary=True,shift=(20,30,40)))
    def test_exact_placement(self):
        a=make_asset('box.stl',self.asset.triangles*np.array([1,2,3]))
        p=Placed(a,x=32,y=48,scale=50,rx=90,mirror_x=True)
        self.assertTrue(np.allclose(p.dimensions,(10,30,20)))
        self.assertTrue(np.allclose(p.world().reshape(-1,3).min(axis=0),(27,33,0)))
    def test_lay_face_and_fit(self):
        o=Placed(self.asset,rx=23,ry=46,rz=16)
        for i in range(12):
            p=lay_face(o,i)
            self.assertLess(float(np.max(np.abs(p.local[i,:,2]))),.02)
        p=fit_object(o.move(scale=500),Settings())
        self.assertTrue(validate_scene([p],Settings()))
    def test_arrange_overlaps_and_bed_guard(self):
        a=Placed(self.asset);s=Settings()
        with self.assertRaises(ValueError):validate_scene([a,a],s)
        with self.assertRaises(ValueError):validate_scene([a.move(x=0)],s)
        plate=arrange([a]*8,s);self.assertTrue(validate_scene(plate,s))
        with self.assertRaises(ValueError):arrange([a.move(scale=150)]*24,s)
    def test_project_round_trip(self):
        s=replace(Settings(),infill_pattern='honeycomb',support_style='organic',price_kg=18)
        objects=arrange([Placed(self.asset),Placed(self.asset,rz=42,scale=60,mirror_y=True)],s)
        p=self.root/'print.blasfemia';save_project(p,objects,s)
        loaded,settings=load_project(p,Settings)
        self.assertEqual(settings,s);self.assertIs(loaded[0].asset,loaded[1].asset)
        for a,b in zip(objects,loaded):np.testing.assert_allclose(a.world(),b.world())
    def test_blocker_round_trip_and_transform(self):
        a=Placed(self.asset,blocked=frozenset({1,3,7}));b=a.move(x=110,rz=42,mirror_y=True)
        self.assertEqual(b.blocked,a.blocked)
        self.assertEqual(lay_face(b,0).blocked,a.blocked)
        p=self.root/'blocked.heretic3d';save_project(p,[a,b],Settings());objects,_=load_project(p,Settings)
        self.assertEqual([o.blocked for o in objects],[a.blocked,b.blocked])
        for original,loaded in zip([a,b],objects):np.testing.assert_allclose(original.world(),loaded.world())
        with self.assertRaises(ValueError):a.move(blocked=frozenset({a.asset.count}))
    def test_project_no_external_content(self):
        import zipfile
        p=self.root/'bad.blasfemia'
        with zipfile.ZipFile(p,'w') as z:z.writestr('project.json','{"version":1,"objects":[{}],"settings":{"temperature":999}}')
        with self.assertRaises(ValueError):load_project(p,Settings)
    def test_obj(self):
        p=self.root/'x.obj';p.write_text('v 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\nf 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n')
        self.assertEqual(read_asset(p).count,4)
    def test_presets_and_range(self):
        p=self.root/'profiles.json';s=replace(Settings(),support=True,support_style='organic',flow=95)
        save_profile('PLA personale',s,p);self.assertEqual(load_profiles(p)['PLA personale'],s)
        with self.assertRaises(ValueError):save_profile('PLA personale',replace(s,flow=300),p)
        self.assertIn('support_material_style = organic',profile(s));self.assertIn('extrusion_multiplier = 0.95',profile(s))
    def test_layer_roles_and_relative(self):
        p=self.root/'paths.gcode';p.write_text('G90\nM82\n;LAYER_CHANGE\n;Z:0.2\n;TYPE:External perimeter\nG1 X20 Y20 E1\nG1 X21\n;LAYER_CHANGE\n;Z:0.4\nM83\n;TYPE:Support material\nG1 Y30 E0.5\n')
        r=read_layers(p);self.assertEqual(len(r.layers),2);self.assertEqual(r.layers[0].z,.2);self.assertIn('Esterna',r.layers[0].roles);self.assertIn('Viaggio',r.layers[0].roles);self.assertIn('Supporti',r.layers[1].roles)
        self.assertTrue(read_layers(p,limit=1).truncated)
        self.assertAlmostEqual(r.support_filament_mm,.5);self.assertAlmostEqual(read_layers(p,limit=1).support_filament_mm,.5)
    def test_support_filament_and_actual_height(self):
        p=self.root/'support.gcode';p.write_text('G90\nM83\n;LAYER_CHANGE\n;Z:0.2\nG1 Z0.15\n;TYPE:Support material\nG1 X1 E0.125\nG1 E-0.1\nG1 E0.1\nG1 Z0.25\n;TYPE:Support material interface\nG1 Y2 E0.3\n;TYPE:External perimeter\nG1 X2 E0.4\n')
        r=read_layers(p);self.assertAlmostEqual(r.support_filament_mm,.425)
        np.testing.assert_allclose(r.layers[0].support_heights,[.15,.25])
        self.assertAlmostEqual(read_layers(p,limit=1).support_filament_mm,.425)
    @unittest.skipUnless(find_engine(),'Motore non installato')
    def test_organic_defaults_use_less_support_on_fixture(self):
        from test_raster import overhang_asset
        a=Placed(overhang_asset(),scale=50)
        new=replace(Settings(),support=True,support_skip_bridges=False)
        old=replace(new,support_tree_distance=1.,support_tree_density=15,support_tree_preferred=25)
        results=[]
        for settings in (old,new):
            r=slice_scene([a],settings);self.addCleanup(r.close)
            results.append(r.preview.support_filament_mm)
        self.assertGreater(results[1],0)
        self.assertLess(results[1],results[0])
        print(f'Organic comparison (mm support filament): {results[0]:.3f} -> {results[1]:.3f}')
    @unittest.skipUnless(find_engine(),'Motore non installato')
    def test_orientation_comparison_real(self):
        from threading import Event
        from blasfemia.orientation import compare_orientations
        from test_raster import overhang_asset
        a=Placed(overhang_asset(),scale=50);s=replace(Settings(),support=True,support_skip_bridges=False)
        cancel=Event();trials,errors=compare_orientations(a,s,cancel)
        for t in trials:self.addCleanup(t.close)
        self.assertFalse(errors,errors);self.assertIn(len(trials),(2,3))
        self.assertIs(trials[0].placed,a);self.assertGreater(trials[0].result.preview.support_filament_mm,0)
        best=min(trials,key=lambda t:t.result.preview.support_filament_mm)
        self.assertLess(best.result.preview.support_filament_mm,trials[0].result.preview.support_filament_mm)
        self.assertGreater(best.contact,0);self.assertEqual((a.rx,a.ry,a.rz),(0,0,0))
        print(f'Orientation support filament (mm): {[(t.label,round(t.result.preview.support_filament_mm,2)) for t in trials]}')
        cancel.set()
        with self.assertRaisesRegex(ValueError,'annullato'):compare_orientations(a,s,cancel)
    @unittest.skipUnless(find_engine(),'Motore non installato')
    def test_two_objects_real_engine(self):
        a=Placed(self.asset,x=30,y=40,scale=50)
        b=Placed(self.asset,x=110,y=110,scale=50,rz=45)
        s=replace(Settings(),brim=0,layer=.25,first_layer=.25,infill=25,infill_pattern='grid',seam='rear',flow=95,price_kg=20,skirt_distance=2)
        r=slice_scene([a,b],s)
        self.addCleanup(r.close)
        self.assertEqual(r.layers,40);self.assertEqual(len(r.preview.layers),40)
        self.assertTrue(any(x<40 for x,y,a,b in r.job.segments));self.assertTrue(any(x>100 for x,y,a,b in r.job.segments))
        self.assertNotEqual(r.weight,'—');self.assertNotEqual(r.cost,'—')
        self.assertTrue(any('Riempimento' in l.roles for l in r.preview.layers))
        self.assertTrue(any('Esterna' in l.roles for l in r.preview.layers))

    @unittest.skipUnless(find_engine(),'Motore non installato')
    def test_real_support_styles_and_advanced_options(self):
        # A closed L-shaped prism with a horizontal overhang.
        poly=[(0,0),(6,0),(6,10),(18,10),(18,14),(0,14)]
        vertices=[(x,y,z) for y in (0,12) for x,z in poly];faces=[]
        for a,b,c in [(0,1,2),(0,2,5),(2,3,4),(2,4,5)]:
            faces.extend([(a,b,c),(a+6,c+6,b+6)])
        for i in range(6):
            j=(i+1)%6;faces.extend([(i,i+6,j+6),(i,j+6,j)])
        asset=make_asset('overhang.stl',np.asarray(vertices)[np.asarray(faces)])
        for style in ('grid','snug','organic'):
            with self.subTest(style=style):
                s=replace(Settings(),support=True,support_style=style,layer=.25,first_layer=.25,brim=1,skirts=1,top_pattern='concentric',bottom_pattern='rectilinear',infill_pattern='cubic',xy_comp=.05,elephant_foot=.05,ironing=True,z_hop=.2,wipe=True,avoid_crossing=True,flow=95,support_interface_layers=2,price_kg=20)
                r=slice_scene([Placed(asset)],s)
                try:
                    self.assertGreater(sum('Supporti' in l.roles for l in r.preview.layers),5)
                    self.assertNotEqual(r.cost,'—');self.assertIn('M109 S200',r.job.lines)
                    self.assertGreater(len(r.job.lines),1000)
                finally:r.close()

    @unittest.skipUnless(find_engine(),'Motore non installato')
    def test_real_face_blockers_preserve_other_supports(self):
        from test_raster import overhang_asset
        asset=overhang_asset();a=Placed(asset,x=40,y=75,scale=50)
        b=a.move(x=110)
        t=a.world();n=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
        marked=frozenset(map(int,np.flatnonzero((n[:,2]<0)&(t[:,:,2].mean(axis=1)>1))))
        self.assertTrue(marked)
        settings=replace(Settings(),support=True,support_style='grid',support_skip_bridges=False,layer=.25,first_layer=.25,brim=0)
        def supports(result):
            parts=[np.frombuffer(l.roles['Supporti'],np.float32).reshape(-1,4) for l in result.preview.layers if 'Supporti' in l.roles]
            return np.concatenate(parts) if parts else np.empty((0,4))
        plain=slice_scene([a,b],settings);self.addCleanup(plain.close)
        edited=slice_scene([a.move(blocked=marked),b],settings);self.addCleanup(edited.close)
        before,after=supports(plain),supports(edited)
        self.assertGreater(sum(before[:,0]<75),0);self.assertGreater(sum(before[:,0]>75),0)
        self.assertEqual(sum(after[:,0]<75),0);self.assertGreater(sum(after[:,0]>75),0)
        self.assertEqual(plain.layers,edited.layers)
        self.assertEqual(a.blocked,frozenset());self.assertEqual(b.blocked,frozenset())
        print(f'\nSupport segments: before left/right {sum(before[:,0]<75)}/{sum(before[:,0]>75)}; after {sum(after[:,0]<75)}/{sum(after[:,0]>75)}')

    @unittest.skipUnless(find_engine(),'Motore non installato')
    def test_real_hollow_duct_protect_internal_passage(self):
        from test_raster import duct_asset
        a=Placed(duct_asset())
        def inside(result):
            count=0
            for l in result.preview.layers:
                if 4<l.z<12 and 'Supporti' in l.roles:
                    seg=np.frombuffer(l.roles['Supporti'],np.float32).reshape(-1,4)
                    x=(seg[:,0]+seg[:,2])/2;y=(seg[:,1]+seg[:,3])/2
                    count+=int(np.sum((x>67)&(x<83)&(y>63)&(y<87)))
            return count
        old=replace(Settings(),support=True,support_style='grid',support_buildplate_only=False,support_protect_cavities=False,support_skip_bridges=False,support_threshold=0,support_gap=.2,support_spacing=2.5,support_interface_layers=3,support_interface_spacing=0)
        new=replace(Settings(),support=True,support_skip_bridges=False)
        unprotected=replace(new,support_protect_cavities=False)
        counts=[]
        for settings in (old,unprotected,new,replace(new,support_skip_bridges=True)):
            r=slice_scene([a],settings)
            try:counts.append(inside(r))
            finally:r.close()
        self.assertGreater(counts[0],0);self.assertGreater(counts[1],0)
        self.assertEqual(counts[2:],[0,0]);self.assertEqual(a.blocked,frozenset())
        print(f'\nDuct internal support segments: old / unprotected organic / protected no bridge skip / default: {counts}')

class ThreeMFTests(unittest.TestCase):
    def test_geometry_units_components_build_and_ignore_config(self):
        import zipfile
        from blasfemia.three_mf import read_3mf
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'assembly.3mf'
            src='''<model xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" unit="centimeter"><resources>
            <object id="1" type="model"><mesh><vertices><vertex x="0" y="0" z="0"/><vertex x="1" y="0" z="0"/><vertex x="0" y="1" z="0"/><vertex x="0" y="0" z="1"/></vertices>
            <triangles><triangle v1="0" v2="2" v3="1"/><triangle v1="0" v2="1" v3="3"/><triangle v1="0" v2="3" v3="2"/><triangle v1="1" v2="2" v3="3"/></triangles></mesh></object>
            <object id="2" type="model"><components><component objectid="1"/><component objectid="1" transform="1 0 0 0 1 0 0 0 1 2 0 0"/></components></object>
            </resources><build><item objectid="2"/><item objectid="1" transform="1 0 0 0 1 0 0 0 1 0 3 0"/></build></model>'''
            with zipfile.ZipFile(p,'w') as z:
                z.writestr('3D/3dmodel.model',src);z.writestr('Metadata/config.ini','temperature = 300\nstart_gcode = M112')
            assets=read_3mf(p)
            self.assertEqual(len(assets),2);self.assertEqual(assets[0].count,8)
            self.assertEqual(assets[0].dimensions,(30,10,10));self.assertEqual(assets[1].dimensions,(10,10,10))
    def test_reject_xml_entities(self):
        import zipfile
        from blasfemia.three_mf import read_3mf
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'bad.3mf'
            with zipfile.ZipFile(p,'w') as z:z.writestr('3D/3dmodel.model','<!DOCTYPE x [<!ENTITY x "x">]><x/>')
            with self.assertRaises(ValueError):read_3mf(p)
