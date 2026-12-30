"""Integration test: real Tk widgets and local slicing engine (requires DISPLAY)."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import tkinter as tk
from types import SimpleNamespace
from blasfemia.slicer import find_engine
from blasfemia.__main__ import App
from test_slicer import cube

@unittest.skipUnless(os.environ.get('DISPLAY') and find_engine(),'Display e motore di slicing richiesti')
class GuiTests(unittest.TestCase):
    def test_preparation_workflow(self):
        root=tk.Tk(className='Blasfemia');app=App(root);p=app.prepare_panel;errors=[]
        def wait(pred,timeout=60):
            deadline=time.monotonic()+timeout
            while time.monotonic()<deadline:
                root.update()
                if pred():return
                time.sleep(.025)
            self.fail('Timeout: '+p.status.get())
        try:
            with tempfile.TemporaryDirectory() as d,patch('tkinter.messagebox.showerror',side_effect=lambda *a,**k:errors.append(str(a))):
                d=Path(d);a=cube(d/'a.stl',size=10);b=cube(d/'b.stl',size=15,binary=True)
                root.update()
                with patch('tkinter.filedialog.askopenfilenames',return_value=(str(a),str(b))):p.buttons['import'].invoke()
                wait(lambda:not p.working);self.assertEqual(len(p.objects),2,errors)
                p.select_object();p.transform['rz'].set('30');p.buttons['apply'].invoke();self.assertEqual(p.objects[p.selected].rz,30)
                p.camera(0,90);root.update()
                obj=p.objects[p.selected];ox,oy,f=p.top_mapping
                x,y=ox+obj.x*f,oy-obj.y*f
                p.press(SimpleNamespace(x=x,y=y));p.orbit(SimpleNamespace(x=x+3*f,y=y-2*f));p.release(None)
                self.assertAlmostEqual(p.objects[p.selected].x,obj.x+3,places=3)
                self.assertAlmostEqual(p.objects[p.selected].y,obj.y+2,places=3)
                p.camera(-38,33)
                p.buttons['arrange'].invoke();p.buttons['duplicate'].invoke();self.assertEqual(len(p.objects),3,errors)
                p.buttons['delete'].invoke();self.assertEqual(len(p.objects),2)
                p.preset.set('PLA • Dettaglio');p.choose_profile();self.assertEqual(p.get_settings().layer,.12)
                with patch('tkinter.filedialog.asksaveasfilename',return_value=str(d/'plate.blasfemia')):p.buttons['save_project'].invoke()
                wait(lambda:not p.working);self.assertTrue((d/'plate.blasfemia').exists(),errors)
                with patch('tkinter.filedialog.askopenfilename',return_value=str(d/'plate.blasfemia')):p.buttons['open_project'].invoke()
                wait(lambda:not p.working);self.assertEqual(len(p.objects),2);self.assertEqual(p.get_settings().layer,.12)
                root.update()
                if os.environ.get('BLASFEMIA_QA_SCREENSHOTS'):os.system('import -window root /tmp/blasfemia-v04-model.png')
                p.buttons['slice'].invoke();wait(lambda:not p.working);self.assertIsNotNone(p.result,errors)
                self.assertGreater(p.result.layers,50);self.assertEqual(p.view.get(),'paths')
                p.layer_number.set(20);p.draw();root.update()
                self.assertIn('Strato 20/',p.layer_info.get())
                if os.environ.get('BLASFEMIA_QA_SCREENSHOTS'):os.system('import -window root /tmp/blasfemia-v04-preview.png')
                with patch('tkinter.filedialog.asksaveasfilename',return_value=str(d/'out.gcode')):p.buttons['export'].invoke()
                self.assertTrue((d/'out.gcode').exists())
                p.vars['infill'].set('20');self.assertIsNone(p.result);self.assertIsNone(app.job)
                root.geometry('1020x760');root.update()
                for key in ('slice','export','print','import','save_project'):
                    w=p.buttons[key]
                    self.assertTrue(w.winfo_ismapped(),key)
                    self.assertLessEqual(w.winfo_rootx()+w.winfo_width(),root.winfo_rootx()+root.winfo_width(),key)
                    self.assertLessEqual(w.winfo_rooty()+w.winfo_height(),root.winfo_rooty()+root.winfo_height(),key)
                if os.environ.get('BLASFEMIA_QA_SCREENSHOTS'):os.system('import -window root /tmp/blasfemia-v04-small.png')
                app.show_monitor();root.update()
                self.assertTrue(app.buttons['cancel_print'].winfo_ismapped())
                self.assertLessEqual(app.buttons['cancel_print'].winfo_rootx()+app.buttons['cancel_print'].winfo_width(),root.winfo_rootx()+root.winfo_width())
                self.assertFalse(errors,errors)
        finally:
            p.shutdown();app.controller.request('close');app.controller.worker.join(10);root.destroy()
