import math
import os
import struct
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from blasfemia.core import Controller, Job, load_job
from blasfemia.slicer import Settings, SliceError, find_engine, profile, read_stl, slice_model, verify_generated
from test_core import VirtualMarlin, wait_until


def cube(path, size=20, binary=False, shift=(0,0,0)):
    vertices=[(0,0,0),(size,0,0),(size,size,0),(0,size,0),(0,0,size),(size,0,size),(size,size,size),(0,size,size)]
    vertices=[tuple(a+b for a,b in zip(v,shift)) for v in vertices]
    faces=[(0,2,1),(0,3,2),(4,5,6),(4,6,7),(0,1,5),(0,5,4),(1,2,6),(1,6,5),(2,3,7),(2,7,6),(3,0,4),(3,4,7)]
    if binary:
        data=b'Blasfemia QA'.ljust(80,b'\0')+struct.pack('<I',len(faces))
        for face in faces:data+=struct.pack('<12fH',0,0,0,*(a for i in face for a in vertices[i]),0)
        path.write_bytes(data)
    else:
        path.write_text('solid cube\n'+''.join('facet normal 0 0 0\nouter loop\n'+''.join('vertex %s %s %s\n'%vertices[i] for i in face)+'endloop\nendfacet\n' for face in faces)+'endsolid cube\n')
    return path

class STLTests(unittest.TestCase):
    def test_binary_and_ascii(self):
        with tempfile.TemporaryDirectory() as d:
            for kind in (False,True):
                file=cube(Path(d)/'cube.stl',binary=kind,shift=(10,20,30))
                mesh=read_stl(file)
                self.assertEqual(mesh.dimensions,(20,20,20));self.assertEqual(mesh.minimum,(10,20,30));self.assertEqual(mesh.count,12)
    def test_bad_mesh(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'bad.stl';p.write_bytes(b'bad data'*30)
            with self.assertRaises(ValueError):read_stl(p)
            cube(p);p.write_text(p.read_text().replace('vertex 0 0 0','vertex nan 0 0'))
            with self.assertRaises(ValueError):read_stl(p)
    def test_limits(self):
        for change in ({'temperature':215},{'travel':100},{'layer':.4},{'scale':math.nan},{'retract_speed':30},{'fan':101},{'walls':1.5}):
            with self.subTest(change=change),self.assertRaises(ValueError):replace(Settings(),**change).validate()
        with tempfile.TemporaryDirectory() as d:
            m=read_stl(cube(Path(d)/'large.stl',size=145))
            with self.assertRaises(ValueError):Settings(brim=5).validate(m)
            Settings(brim=0,scale=50).validate(m)
    def test_profile(self):
        cfg=profile(replace(Settings(),temperature=195,first_temperature=205,support=True,fan=60))
        for key in ('temperature = 195','first_layer_temperature = 205','support_material = 1','min_fan_speed = 60','binary_gcode = 0','gcode_flavor = marlin','machine_limits_usage = time_estimate_only','bed_temperature = 0','nozzle_diameter = 0.4','travel_speed_z = 2'):
            self.assertIn(key,cfg)
    def test_generated_path_guard(self):
        with self.assertRaises(SliceError):verify_generated(Job(Path('test.gcode'),['G90','G28','M109 S200','G1 X151 Y75 E1'],[(0,0,1,1)]))
        with self.assertRaises(SliceError):verify_generated(Job(Path('test.gcode'),['G90','G1 X1','G28','M109 S200'],[(0,0,1,1)]))
        with self.assertRaises(SliceError):verify_generated(Job(Path('test.gcode'),['G90','G28','M109 S200','M500'],[(0,0,1,1)]))
    def test_missing_engine_and_cancel(self):
        with tempfile.TemporaryDirectory() as d:
            mesh=read_stl(cube(Path(d)/'cube.stl'))
            with patch('blasfemia.slicer.find_engine',return_value=None),self.assertRaises(SliceError):slice_model(mesh,Settings())
            ev=threading.Event();ev.set()
            with self.assertRaisesRegex(SliceError,'annullato'):slice_model(mesh,Settings(),cancel=ev,engine='/unused')

@unittest.skipUnless(find_engine(), 'Motore PrusaSlicer non installato')
class RealSlicerTests(unittest.TestCase):
    def test_real_slice_and_export(self):
        with tempfile.TemporaryDirectory() as d:
            p=cube(Path(d)/'cube.stl',binary=True,shift=(10,20,30));original=p.read_bytes()
            mesh=read_stl(p)
            r=slice_model(mesh,Settings())
            try:
                self.assertEqual(r.layers,100);self.assertGreater(len(r.job.lines),1000);self.assertNotEqual(r.estimate,'—');self.assertNotEqual(r.filament,'—')
                self.assertIn('M109 S200',r.job.lines);self.assertEqual(r.job.lines[-2:],['M400','M104 S0'])
                self.assertEqual(p.read_bytes(),original)
                dest=Path(d)/'export.gcode';r.export(dest)
                self.assertEqual(dest.read_bytes(),r.job.path.read_bytes());self.assertEqual(load_job(dest).lines,r.job.lines)
            finally:r.close()
            self.assertFalse(r.folder.exists())
    def test_settings_actually_change_output(self):
        with tempfile.TemporaryDirectory() as d:
            m=read_stl(cube(Path(d)/'cube.stl'))
            r=slice_model(m,replace(Settings(),scale=50,layer=.15,first_layer=.18,infill=25,walls=3,temperature=195,first_temperature=205,fan=60,support=True,brim=1))
            try:
                self.assertIn('M109 S205',r.job.lines);self.assertIn('M104 S195',r.job.lines);self.assertIn('M106 S153',r.job.lines)
                self.assertLess(r.layers,80);self.assertGreater(r.layers,50)
            finally:r.close()
    def test_actual_sliced_gcode_over_pty(self):
        with tempfile.TemporaryDirectory() as d:
            m=read_stl(cube(Path(d)/'tiny.stl',size=2))
            r=slice_model(m,replace(Settings(),layer=.25,first_layer=.25,infill=0,walls=1,top_layers=1,bottom_layers=1,brim=0))
            virtual=VirtualMarlin();c=Controller()
            try:
                c.request('connect',virtual.port);wait_until(lambda:c.state=='ready')
                c.request('start',r.job,True);wait_until(lambda:c.state=='printing')
                wait_until(lambda:c.state=='ready',25)
                self.assertGreater(len(virtual.numbered),50)
                self.assertTrue(any('M109 S200' in x for x in virtual.numbered));self.assertTrue(any('M104 S0' in x for x in virtual.numbered));self.assertTrue(virtual.resend)
                self.assertEqual(virtual.target,0)
            finally:
                c.request('close');c.worker.join(10);virtual.close();r.close()

if __name__=='__main__':unittest.main()
