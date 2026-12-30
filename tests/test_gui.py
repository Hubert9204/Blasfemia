"""Integration with real Qt widgets and the actual local slicer, no printer."""
import os,tempfile,time,unittest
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
        if os.environ.get('BLASFEMIA_QA_SCREENSHOTS'):self.window.grab().save('/tmp/blasfemia-qt-'+name+'.png')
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
            self.snap('models')
            p.buttons['slice'].click();self.wait(lambda:not p.working,120);self.assertIsNotNone(p.result,errors);self.assertGreater(p.result.layers,50);self.assertEqual(p.viewport.mode,'paths');self.assertIs(self.window.job,p.result.job)
            p.slider.setValue(20);self.assertIn('Strato 20 /',p.layer_name.text());self.snap('paths')
            p.slider.setValue(p.slider.maximum());self.snap('paths-full')
            with patch.object(QFileDialog,'getSaveFileName',return_value=(str(d/'out.gcode'),'')):p.buttons['export'].click()
            self.assertTrue((d/'out.gcode').exists())
            p.settings_panel.widgets['infill'].setValue(20);self.assertIsNone(p.result);self.assertIsNone(self.window.job)
            self.assertFalse(errors,errors)
    def test_layout_and_settings(self):
        p=self.window.prepare;self.assertEqual(len(p.settings_panel.widgets),54)
        p.settings_panel.advanced.setChecked(True);self.assertTrue(all(not cell.isHidden() for cell,_,_ in p.settings_panel.rows.values()))
        p.settings_panel.search.setText('retrazione');self.assertTrue(any(not cell.isHidden() for cell,_,_ in p.settings_panel.rows.values()));self.assertTrue(any(cell.isHidden() for cell,_,_ in p.settings_panel.rows.values()))
        p.settings_panel.search.clear();p.settings_panel.advanced.setChecked(False)
        self.window.resize(1100,700);self.app.processEvents();self.snap('small')
        for key in ('slice','export','print','import','save'):
            b=p.buttons[key];self.assertTrue(b.isVisible(),key);pos=b.mapTo(self.window,QPoint(0,0));self.assertLessEqual(pos.x()+b.width(),self.window.width(),key);self.assertLessEqual(pos.y()+b.height(),self.window.height(),key)
        self.window.show_page(1);self.app.processEvents();self.snap('monitor-small')
        self.assertTrue(self.window.monitor.buttons['cancel'].isVisible())
        self.window.monitor.toggle.click();self.app.processEvents();self.assertTrue(self.window.monitor.log.isVisible())
    def test_usb_dashboard_with_simulated_firmware(self):
        w=self.window
        fw=VirtualMarlin();self.addCleanup(fw.close)
        with patch('blasfemia.qt_app.ports',return_value=[fw.port]):
            w.refresh_ports();w.connect_btn.click();self.wait(lambda:w.state=='ready',35);self.assertIsNotNone(w.temp);self.assertIn('°C',w.monitor.actual.text());self.assertTrue(w.monitor.buttons['endstops'].isEnabled());self.assertFalse(w.monitor.buttons['heat'].isEnabled());w.show_endstops();self.wait(lambda:'M119' in w.monitor.log.toPlainText());self.snap('connected')
            w.connect_btn.click();self.wait(lambda:w.state=='disconnected')
