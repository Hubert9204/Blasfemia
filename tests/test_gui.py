"""Integration with real Qt widgets and the actual local slicer, no printer."""
import os,tempfile,time,unittest
import numpy as np
from pathlib import Path
from unittest.mock import patch
from blasfemia.slicer import find_engine
from test_slicer import cube
from test_core import VirtualMarlin
try:
    from PySide6.QtCore import Qt,QPoint
    from PySide6.QtWidgets import QApplication,QFileDialog,QMessageBox
    from PySide6.QtTest import QTest
    from blasfemia.qt_app import MainWindow
    from blasfemia.qt_theme import apply_theme
    QT=True
except ImportError:QT=False

@unittest.skipUnless(QT and (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY') or os.environ.get('QT_QPA_PLATFORM')),'Qt/display richiesti')
class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([]);cls.app.setQuitOnLastWindowClosed(False);apply_theme(cls.app)
    def setUp(self):
        self.window=MainWindow();self.window.show();self.app.processEvents()
    def tearDown(self):
        self.window.close()
        self.wait(lambda:not self.window.controller.worker.is_alive(),10)
        self.app.processEvents()
    def wait(self,pred,timeout=60):
        start=time.monotonic()
        while time.monotonic()-start<timeout:
            self.app.processEvents()
            if pred():return
            time.sleep(.025)
        self.fail('Timeout: '+self.window.prepare.status.text())
    def snap(self,name):
        self.app.processEvents()
        if os.environ.get('BLASFEMIA_QA_SCREENSHOTS'):self.window.grab().save('/tmp/heretic-'+name+'.png')
    @unittest.skipUnless(find_engine(),'Motore CLI richiesto')
    def test_preparation_workflow(self):
        p=self.window.prepare;errors=[]
        with tempfile.TemporaryDirectory() as d,patch.object(QMessageBox,'warning',side_effect=lambda *a,**k:errors.append(str(a))):
            d=Path(d);a=cube(d/'a.stl',size=32);b=cube(d/'b.stl',size=40,binary=True)
            with patch.object(QFileDialog,'getOpenFileNames',return_value=([str(a),str(b)],'')):p.buttons['import'].click()
            self.wait(lambda:not p.working);self.assertEqual(len(p.objects),2,errors)
            p.transforms['rz'].setValue(30);self.assertEqual(p.objects[p.selected].rz,30)
            p.viewport.camera(True);self.app.processEvents()
            obj=p.objects[p.selected];xy,_=p.viewport.project([[obj.x,obj.y,0]])
            start=QPoint(round(xy[0,0]),round(xy[0,1]));scale=p.viewport.viewport_scale()
            QTest.mousePress(p.viewport,Qt.LeftButton,pos=start);QTest.mouseMove(p.viewport,start+QPoint(round(3*scale),round(-2*scale)));QTest.mouseRelease(p.viewport,Qt.LeftButton,pos=start+QPoint(round(3*scale),round(-2*scale)))
            self.assertAlmostEqual(p.objects[p.selected].x,obj.x+3,delta=1)
            p.viewport.camera();p.buttons['arrange'].click();p.buttons['duplicate'].click();self.assertEqual(len(p.objects),3,errors);p.buttons['delete'].click();self.assertEqual(len(p.objects),2)
            p.settings_panel.preset.setCurrentIndex(p.settings_panel.preset.findText('PLA • Dettaglio'));self.assertEqual(p.settings().layer,.12)
            with patch.object(QFileDialog,'getSaveFileName',return_value=(str(d/'plate.blasfemia'),'')):p.buttons['save'].click()
            self.wait(lambda:not p.working);self.assertTrue((d/'plate.blasfemia').exists(),errors)
            with patch.object(QFileDialog,'getOpenFileName',return_value=(str(d/'plate.blasfemia'),'')):p.buttons['open'].click()
            self.wait(lambda:not p.working);self.assertEqual(len(p.objects),2);self.assertEqual(p.settings().layer,.12)
            self.snap('models');self.assertIsNotNone(p.viewport._frame);self.assertGreater(np.count_nonzero(p.viewport._frame.pick>=0),100)
            p.buttons['slice'].click();self.wait(lambda:not p.working,120);self.assertIsNotNone(p.result,errors);self.assertGreater(p.result.layers,50);self.assertEqual(p.viewport.mode,'paths');self.assertIs(self.window.job,p.result.job)
            p.slider.setValue(20);self.assertIn('Strato 20 /',p.layer_name.text());self.snap('paths')
            p.slider.setValue(p.slider.maximum());self.snap('paths-full');self.assertIsNotNone(p.viewport._frame);self.assertGreater(np.count_nonzero(p.viewport._frame.image),100);self.assertTrue(np.all(np.isin(p.viewport._frame.image>>24,[0,255])))
            p.role_checks['Riempimento'].setChecked(False);self.assertIn('Riempimento',p.viewport.hidden_roles);p.role_checks['Riempimento'].setChecked(True)
            with patch.object(QFileDialog,'getSaveFileName',return_value=(str(d/'out.gcode'),'')):p.buttons['export'].click()
            self.assertTrue((d/'out.gcode').exists())
            p.settings_panel.widgets['infill'].setValue(20);self.assertIsNone(p.result);self.assertIsNone(self.window.job)
            self.assertFalse(errors,errors)
    @unittest.skipUnless(find_engine(),'Motore CLI richiesto')
    def test_direct_3d_tools_and_live_real_supports(self):
        from blasfemia.scene import Placed
        from test_raster import overhang_asset
        p=self.window.prepare;p.objects=[Placed(overhang_asset(),rz=25)];p.sync(0);p.viewport.fit();self.app.processEvents()
        v=p.viewport;obj=p.objects[0];self.assertIsNotNone(v._frame)
        # Pick an actual rendered pixel off the gizmo and drag in 3D.
        yy,xx=np.where(v._frame.pick>=0);order=np.argsort(yy);j=order[len(order)//4]
        pt=QPoint(round(xx[j]/v._factor),round(yy[j]/v._factor));dx,dy=35,13
        QTest.mousePress(v,Qt.LeftButton,pos=pt);QTest.mouseMove(v,pt+QPoint(dx,dy));QTest.mouseRelease(v,Qt.LeftButton,pos=pt+QPoint(dx,dy))
        self.assertNotEqual(p.objects[0].x,obj.x);self.assertNotEqual(p.objects[0].y,obj.y)
        moved=p.objects[0];p.undo();self.assertEqual(p.objects[0].x,obj.x);p.redo();self.assertEqual(p.objects[0].x,moved.x)
        p.center();self.assertEqual((p.objects[0].x,p.objects[0].y),(75,75));p.rotate90();self.assertEqual(p.objects[0].rz,115)
        p.settings_panel.widgets['support'].setChecked(True);self.assertEqual(p.analysis.currentData(),'support')
        p.settings_panel.widgets['support_skip_bridges'].setChecked(False)
        self.wait(lambda:p.result is not None,120);self.snap('live-support')
        self.assertIn('Supporti effettivi',p.analysis_info.text())
        self.assertEqual(v.mode,'model');self.assertIsNone(self.window.job)
        original=p.result;segments=sum(len(l.roles.get('Supporti',()))//4 for l in original.preview.layers)
        self.assertGreater(segments,0);self.assertEqual(len(v.path_data(support_only=True,full=True)[0]),segments)
        p.rotate90();self.assertIsNone(p.result);self.assertIsNone(v.preview);self.assertFalse(p.working)
        self.wait(lambda:p.result is not None,120);self.assertIsNot(p.result,original)
        self.assertIsNone(self.window.job)
        p.analysis.setCurrentIndex(p.analysis.findData('overhang'));self.snap('overhang')
        self.assertEqual(v.analysis_mode,'overhang')
        self.assertFalse(p.working)
    @unittest.skipUnless(find_engine(),'Motore CLI richiesto')
    def test_paint_blockers_and_real_support_preview(self):
        from blasfemia.scene import Placed
        from test_raster import overhang_asset
        p=self.window.prepare;p.objects=[Placed(overhang_asset(),scale=50)];p.sync(0)
        p.settings_panel.widgets['support'].setChecked(True)
        p.settings_panel.widgets['support_skip_bridges'].setChecked(False)
        p.buttons['block'].click();v=p.viewport;v.orient(0,-.7);v.fit();self.app.processEvents()
        # Paint an actual visible face while looking from below; one gesture/undo.
        obj=p.objects[0];normals=np.cross(obj.world()[:,1]-obj.world()[:,0],obj.world()[:,2]-obj.world()[:,0])
        candidates=np.where((normals[:,2]<0)&(obj.world()[:,:,2].mean(axis=1)>1))[0]
        yy,xx=np.where(np.isin(v._frame.pick,candidates));self.assertGreater(len(xx),20)
        j=len(xx)//2;point=QPoint(round(xx[j]/v._factor),round(yy[j]/v._factor))
        QTest.mouseClick(v,Qt.LeftButton,pos=point);self.app.processEvents()
        marked=p.objects[0].blocked;self.assertTrue(marked);self.assertTrue(marked.intersection(map(int,candidates)))
        p.undo();self.assertFalse(p.objects[0].blocked);p.redo();self.assertEqual(p.objects[0].blocked,marked)
        p.paint_erase.setChecked(True);QTest.mouseClick(v,Qt.LeftButton,pos=point);self.app.processEvents()
        self.assertLess(len(p.objects[0].blocked),len(marked));p.clear_blocks();self.assertFalse(p.objects[0].blocked)
        p.paint_erase.setChecked(False);p.buttons['move'].click()
        errors=[]
        with patch.object(QMessageBox,'warning',side_effect=lambda *a,**k:errors.append(str(a))):
            p.buttons['check_support'].click();self.wait(lambda:not p.working and p.result is not None,120)
        self.assertFalse(errors,errors);self.assertIsNotNone(p.result)
        self.assertEqual(v.mode,'support_paths');self.assertTrue(p.show_support_model.isVisible())
        segments=sum(len(l.roles.get('Supporti',()))//4 for l in p.result.preview.layers)
        self.assertGreater(segments,0);self.assertEqual(len(v.path_data()[0]),segments)
        self.snap('actual-supports');p.show_support_model.setChecked(False);self.app.processEvents();self.snap('actual-supports-isolated')
        self.assertFalse(v.show_support_model)
        original=p.result;p.buttons['check_support'].click();self.assertIs(p.result,original)
        p.set_view('model');p.paint_support(0,tuple(map(int,candidates)),False);self.assertIsNone(p.result)
        self.assertIsNone(self.window.job)
    @unittest.skipUnless(find_engine(),'Motore CLI richiesto')
    def test_auto_cancel_during_edit_and_stale_result_cleanup(self):
        import threading
        from blasfemia.scene import Placed
        from blasfemia.slicer import slice_scene
        from test_raster import overhang_asset
        p=self.window.prepare;p.objects=[Placed(overhang_asset(),scale=50)];p.sync(0)
        started=threading.Event();release=threading.Event();results=[]
        def delayed(objects,settings,cancel):
            actual=slice_scene(objects,settings)
            results.append(actual);started.set();release.wait(15)
            return actual
        with patch('blasfemia.qt_prepare.slice_scene',side_effect=delayed):
            try:
                p.settings_panel.widgets['support'].setChecked(True)
                self.wait(started.is_set,60)
                p.rotate90();self.assertIsNone(p.result)
                p.cancel_work();self.assertEqual(p.analysis.currentData(),'overhang')
                release.set();self.wait(lambda:not p.auto_worker.is_alive(),20)
                self.assertIsNone(p.result);self.assertIsNone(p.viewport.preview)
                self.assertFalse(results[0].job.path.exists())
                self.assertIsNone(self.window.job)
            finally:release.set()
    @unittest.skipUnless(find_engine(),'Motore CLI richiesto')
    def test_orientation_dialog_real(self):
        from blasfemia.scene import Placed
        from test_raster import overhang_asset
        from PySide6.QtWidgets import QInputDialog
        p=self.window.prepare;p.objects=[Placed(overhang_asset(),scale=50)];p.sync(0)
        p.settings_panel.widgets['support'].setChecked(True)
        p.settings_panel.widgets['support_skip_bridges'].setChecked(False)
        p.analysis.setCurrentIndex(p.analysis.findData('overhang'))
        original=p.objects[0];seen=[]
        def pick(*args):
            seen.extend(args[3]);return args[3][0],True
        with patch.object(QInputDialog,'getItem',side_effect=pick):
            p.buttons['orientations'].click();self.wait(lambda:not p.working and p.result is not None,120)
        self.assertTrue(seen);self.assertIn('meno supporti',seen[0])
        self.assertGreaterEqual(len(seen),2)
        self.assertEqual(p.viewport.mode,'support_paths')
        self.assertEqual(p.objects[0].asset,original.asset)
        self.assertIs(self.window.job,p.result.job)
        self.assertTrue(p.result.job.path.exists())
        self.snap('orientation-result')
        original=p.objects[0];result=p.result
        with patch.object(QInputDialog,'getItem',return_value=('',False)):
            p.buttons['orientations'].click();self.wait(lambda:not p.working,120)
        self.assertIs(p.objects[0],original);self.assertIs(p.result,result)
    def test_layout_and_settings(self):
        p=self.window.prepare;self.assertEqual(len(p.settings_panel.widgets),62)
        p.settings_panel.advanced.setChecked(True);self.assertTrue(all(not cell.isHidden() for cell,_,_ in p.settings_panel.rows.values()))
        p.settings_panel.search.setText('retrazione');self.assertTrue(any(not cell.isHidden() for cell,_,_ in p.settings_panel.rows.values()));self.assertTrue(any(cell.isHidden() for cell,_,_ in p.settings_panel.rows.values()))
        p.settings_panel.search.clear();p.settings_panel.advanced.setChecked(False)
        self.window.resize(1100,700);self.app.processEvents();self.snap('small')
        for key in ('slice','export','print','import','save'):
            b=p.buttons[key];self.assertTrue(b.isVisible(),key);pos=b.mapTo(self.window,QPoint(0,0));self.assertLessEqual(pos.x()+b.width(),self.window.width(),key);self.assertLessEqual(pos.y()+b.height(),self.window.height(),key)
        self.window.show_page(1);self.app.processEvents();self.snap('monitor-small')
        self.assertTrue(self.window.monitor.buttons['cancel'].isVisible())
        self.window.monitor.toggle.click();self.app.processEvents();self.assertTrue(self.window.monitor.log.isVisible())
        m=self.window.monitor;m.machine_scroll.ensureWidgetVisible(m.buttons['motors']);self.app.processEvents();area=m.machine_scroll.viewport();button=m.buttons['motors'];pos=button.mapTo(area,QPoint(0,0));self.assertGreaterEqual(pos.y(),0);self.assertLessEqual(pos.y()+button.height(),area.height());self.assertGreaterEqual(button.height(),25)
    def test_machine_tabs_have_inner_padding(self):
        w=self.window;m=w.monitor;w.show_page(1)
        keys=[('position','home','motors',*(f'jog{a}{s}' for a in 'XYZ' for s in (-1,1))),
              ('extrude','retract','fan','fan_off'),('speed','flow'),('endstops',)]
        for width,height in ((1440,840),(1100,700)):
            for console in (False,True):
                w.resize(width,height);m.toggle.setChecked(console);m.toggle_log(console);self.app.processEvents()
                for index,buttons in enumerate(keys):
                    m.tabs.setCurrentIndex(index);self.app.processEvents();page=m.tabs.currentWidget()
                    for key in buttons:
                        with self.subTest(width=width,console=console,tab=index,control=key):
                            b=m.buttons[key];pos=b.mapTo(page,QPoint(0,0))
                            self.assertGreaterEqual(pos.x(),8)
                            self.assertLessEqual(pos.x()+b.width(),page.width()-8)
                            self.assertGreaterEqual(pos.y(),8)
                            self.assertLessEqual(pos.y()+b.height(),page.height()-8)
                            self.assertGreaterEqual(b.height(),25)
                    b=m.buttons[buttons[-1]];m.machine_scroll.ensureWidgetVisible(b);self.app.processEvents()
                    area=m.machine_scroll.viewport();pos=b.mapTo(area,QPoint(0,0))
                    self.assertLessEqual(pos.x()+b.width(),area.width())
                    self.assertLessEqual(pos.y()+b.height(),area.height())
        w.resize(1440,840);m.toggle.setChecked(False);m.toggle_log(False);m.tabs.setCurrentIndex(0)
        m.machine_scroll.verticalScrollBar().setValue(0)
        self.app.processEvents();self.snap('machine-v061')
        self.assertLessEqual(m.log_box.parentWidget().height(),65)
        self.assertEqual(m.machine_scroll.verticalScrollBar().maximum(),0)

    def test_cancel_dialog_and_park_dashboard(self):
        from PySide6.QtCore import QTimer
        from blasfemia.core import load_job
        w=self.window;fw=VirtualMarlin();self.addCleanup(fw.close)
        def click_dialog(text):
            def choose():
                dialog=self.app.activeModalWidget()
                if dialog:
                    for b in dialog.buttons():
                        if b.text()==text:b.click();return
                QTimer.singleShot(30,choose)
            QTimer.singleShot(30,choose)
        for text,expected in (('Continua stampa',None),('Annulla senza movimento',False)):
            click_dialog(text);self.assertIs(w.choose_cancel_action(),expected)
        with patch('blasfemia.qt_app.ports',return_value=[fw.port]),tempfile.TemporaryDirectory() as d:
            w.refresh_ports();w.connect_btn.click();self.wait(lambda:w.state=='ready',30)
            w.show_page(1);w.monitor.checked.setChecked(True)
            path=Path(d)/'park.gcode'
            path.write_text('G90\nG28\nM104 S200\nG1 Z5 F90\n'+'\n'.join(f'G1 X{i%100} Y5 F600' for i in range(250)))
            w.accept_job(load_job(path))
            with patch.object(w,'confirm',return_value=True):w.start()
            self.wait(lambda:w.state=='printing' and fw.target==200 and len(fw.numbered)>8)
            click_dialog('Annulla e parcheggia');w.monitor.buttons['cancel'].click()
            self.wait(lambda:w.state=='ready' and w.monitor.progress_text.text()=='Annullata · parcheggiata',20)
            self.assertIn('G28 X Y R0',fw.commands);self.assertEqual(fw.position['Z'],10)
            self.assertFalse(w.homed);self.assertEqual(w.monitor.positions['Z'].text(),'10.00')
            self.assertIn('Rimuovi il pezzo',w.monitor.control_hint.text())
            self.assertFalse(w.monitor.buttons['jogZ1'].isEnabled())
    def test_usb_dashboard_with_simulated_firmware(self):
        w=self.window
        fw=VirtualMarlin();self.addCleanup(fw.close)
        with patch('blasfemia.qt_app.ports',return_value=[fw.port]):
            w.refresh_ports();w.connect_btn.click();self.wait(lambda:w.state=='ready',35);self.assertIsNotNone(w.temp);self.assertIn('°C',w.monitor.actual.text());self.assertTrue(w.monitor.buttons['endstops'].isEnabled());self.assertFalse(w.monitor.buttons['heat'].isEnabled());w.show_endstops();self.wait(lambda:w.monitor.endstops['X'].text()=='ATTIVO');self.snap('connected')
            self.assertEqual(w.monitor.endstops['X'].text(),'ATTIVO')
            w.monitor.checked.setChecked(True);self.assertTrue(w.monitor.buttons['home'].isEnabled());self.assertFalse(w.monitor.buttons['jogX1'].isEnabled());self.assertFalse(w.monitor.buttons['extrude'].isEnabled())
            w.monitor.tabs.setCurrentIndex(0)
            with patch.object(w,'confirm',return_value=True):w.monitor.buttons['home'].click()
            self.wait(lambda:w.homed and not w.motion_pending,10);self.assertEqual(w.position['X'],0)
            w.monitor.buttons['jogX1'].click();self.wait(lambda:not w.motion_pending and w.position['X']==1,10)
            before=len(fw.commands);w.monitor.step.setCurrentIndex(w.monitor.step.findData(20));w.jog('X',-1);self.assertFalse(w.motion_pending);self.assertFalse(any(c.startswith('G1 X-') for c in fw.commands[before:]))
            w.monitor.tabs.setCurrentIndex(1);w.monitor.fan.setValue(50);w.monitor.buttons['fan'].click();self.wait(lambda:'M106 S128' in fw.commands)
            w.monitor.buttons['fan_off'].click();self.wait(lambda:'M107' in fw.commands)
            w.monitor.tabs.setCurrentIndex(2);w.monitor.speed_override.setValue(85);w.monitor.buttons['speed'].click();self.wait(lambda:'M220 S85' in fw.commands)
            w.monitor.flow_override.setValue(95);w.monitor.buttons['flow'].click();self.wait(lambda:'M221 S95' in fw.commands)
            w.monitor.tabs.setCurrentIndex(1);fw.actual=195.;fw.target=200
            self.wait(lambda:w.monitor.buttons['extrude'].isEnabled(),10);w.monitor.buttons['extrude'].click()
            self.wait(lambda:not w.motion_pending and 'G1 E5 F120' in fw.commands,10);self.assertIn('M83',fw.commands);self.assertIn('M82',fw.commands)
            fw.target=0;fw.actual=25.;self.wait(lambda:w.monitor.buttons['motors'].isEnabled(),10)
            w.monitor.tabs.setCurrentIndex(0);self.snap('motion-ready')
            with patch.object(w,'confirm',return_value=True):w.monitor.buttons['motors'].click()
            self.wait(lambda:'M84' in fw.commands);self.assertFalse(w.homed)
            w.connect_btn.click();self.wait(lambda:w.state=='disconnected')
