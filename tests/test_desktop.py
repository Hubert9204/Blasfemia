import importlib.util
import os
import pty
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from blasfemia.core import Controller, choose_port, connection_message
from test_core import wait_until

ROOT = Path(__file__).resolve().parents[1]

class FakeCore:
    def __init__(self, mode="ok"):
        self.mode = mode
        self.printer = None
        self.online = False
        self.commands = []
        self.read_thread = None
        from queue import Queue
        self.priqueue = Queue()
    def connect(self, port, baud):
        if self.mode == "denied":
            self.errorcb("Serial error: [Errno 13] Permission denied")
            return
        if self.mode == "exception":
            raise OSError(16, "Device or resource busy")
        self.printer = object()
        self.online = True
    def send_now(self, command):
        self.commands.append(command)
        if command == "M115":
            name = "Tronxy X1 Custom" if self.mode == "ok" else "Other Printer"
            self.recvcb("FIRMWARE_NAME:Marlin 2.0.5 MACHINE_TYPE:" + name)
        elif command == "M105":
            self.recvcb("ok T:25.00 /0.00 @:0")
    def disconnect(self):
        self.printer = None
        self.online = False

class ConnectionTests(unittest.TestCase):
    def setUp(self):
        self.master, self.slave = pty.openpty()
        self.port = os.ttyname(self.slave)
        self.mode = "ok"
        self.created = []
        def make_core():
            c = FakeCore(self.mode)
            self.created.append(c)
            return c
        self.controller = Controller(make_core, lambda lines: lines)
    def tearDown(self):
        self.controller.request("close")
        self.controller.worker.join(3)
        os.close(self.master)
        os.close(self.slave)
        self.assertFalse(self.controller.worker.is_alive())
    def wait_error(self):
        events = []
        def seen():
            while not self.controller.events.empty():
                events.append(self.controller.events.get_nowait())
            return any(k == "connect_error" for k, _ in events)
        wait_until(seen, 2)
        self.assertEqual(self.controller.state, "disconnected")
        self.assertIsNone(self.controller.core)
        return next(v for k, v in events if k == "connect_error")
    def test_silent_printcore_error_and_retry(self):
        self.mode = "denied"
        self.controller.request("connect", self.port)
        self.assertIn("Accesso USB negato", self.wait_error())
        self.mode = "ok"
        self.controller.request("connect", self.port)
        wait_until(lambda: self.controller.state == "ready", 2)
        self.assertEqual(self.created[-1].commands[:2], ["M115", "M105"])
    def test_actual_printcore_open_failure(self):
        from printrun import device
        from printrun.printcore import printcore
        self.controller.factory = printcore
        with patch.object(device.Device, "connect", side_effect=device.DeviceError("[Errno 13] Permission denied")):
            self.controller.request("connect", self.port)
            self.assertIn("Accesso USB negato", self.wait_error())

    def test_busy_exception(self):
        self.mode = "exception"
        self.controller.request("connect", self.port)
        self.assertIn("occupata", self.wait_error())
    def test_access_denied_before_open(self):
        with patch("blasfemia.core.os.access", return_value=False):
            self.controller.request("connect", self.port)
            self.assertIn("Accesso USB negato", self.wait_error())
        self.assertEqual(self.created, [])
    def test_missing_port(self):
        self.controller.request("connect", "/dev/nonexistent-blasfemia-test")
        self.assertIn("non trovata", self.wait_error())
    def test_incompatible_firmware(self):
        self.mode = "other"
        self.controller.request("connect", self.port)
        self.assertIn("Firmware non compatibile", self.wait_error())
    def test_ready_sends_only_read_only_commands(self):
        self.controller.request("connect", self.port)
        wait_until(lambda: self.controller.state == "ready", 2)
        self.assertEqual(self.created[-1].commands[:2], ["M115", "M105"])
        self.assertEqual(self.controller.last_temp, (25., 0.))
    def test_port_reselection(self):
        self.assertEqual(choose_port(['/dev/ttyUSB1'], '/dev/ttyUSB0'), '/dev/ttyUSB1')
        self.assertEqual(choose_port(['/dev/ttyUSB1', '/dev/ttyUSB2'], '/dev/ttyUSB2'), '/dev/ttyUSB2')
        self.assertEqual(choose_port([], '/dev/ttyUSB0'), '')

class InstallerTests(unittest.TestCase):
    def test_menu_entry_and_icon(self):
        spec = importlib.util.spec_from_file_location('desktop_installer', ROOT / 'packaging/install_desktop.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory(prefix='Blasfemia test ') as folder:
            data = Path(folder)
            legacy=data/'applications'/'blasfemia.desktop';legacy.parent.mkdir();legacy.write_text('[Desktop Entry]\nName=Blasfemia\nExec=python3 -m blasfemia\nStartupWMClass=Blasfemia\n')
            entry = module.install(ROOT, data, '/opt/Python test/bin/python3')
            self.assertFalse(legacy.exists());self.assertEqual(entry.name,'heretic3d.desktop')
            content = entry.read_text()
            self.assertIn('Terminal=false', content)
            self.assertIn('Exec="/opt/Python test/bin/python3" -m blasfemia', content)
            self.assertIn('Name=Heretic 3D', content)
            self.assertIn('Icon=heretic3d', content)
            self.assertIn('StartupWMClass=heretic3d', content)
            self.assertEqual((data/'icons/hicolor/256x256/apps/heretic3d.png').read_bytes(), (ROOT/'blasfemia/assets/blasfemia.png').read_bytes())
            if shutil.which('desktop-file-validate'):
                subprocess.run(['desktop-file-validate', str(entry)], check=True)
    def test_udev_scope(self):
        rules = (ROOT / 'packaging/70-blasfemia-tronxy.rules').read_text()
        self.assertIn('SUBSYSTEM=="tty"',rules)
        self.assertIn('ATTRS{idVendor}=="1a86"',rules)
        self.assertIn('ATTRS{idProduct}=="7523"',rules)
        self.assertIn('TAG+="uaccess"',rules)
        self.assertNotIn('0666',rules)
        self.assertNotIn('0777',rules)
