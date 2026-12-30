import os
import re
import pty
import select
import tempfile
import threading
import time
import unittest
from pathlib import Path

from blasfemia.core import Controller, checked_line, load_job, temperature

class VirtualMarlin:
    """PTY-only fake firmware. Never touches physical USB hardware."""
    def __init__(self):
        self.master,self.slave=pty.openpty()
        self.port=os.ttyname(self.slave)
        self.commands=[]
        self.numbered=[]
        self.resend=False
        self.closed=False
        self.target=0
        self.actual=25.0
        self.position={a:0. for a in "XYZ"}
        self.thread=threading.Thread(target=self.loop,daemon=True)
        self.thread.start()

    def loop(self):
        buffer=b""
        while not self.closed:
            try:
                if not select.select([self.master],[],[],.1)[0]:continue
                buffer+=os.read(self.master,4096)
                while b"\n" in buffer:
                    raw,buffer=buffer.split(b"\n",1)
                    cmd=raw.strip().decode("ascii",errors="ignore")
                    if not cmd:continue
                    self.commands.append(cmd)
                    if cmd.startswith("N"):
                        prefix,check=cmd.rsplit("*",1)
                        checksum=0
                        for c in prefix:checksum^=ord(c)
                        assert checksum==int(check)
                        self.numbered.append(cmd)
                        cmd=prefix.split(" ",1)[1]
                        if cmd.startswith("G1") and not self.resend:
                            self.resend=True
                            os.write(self.master,("Resend: "+prefix.split()[0][1:]+"\n").encode())
                            continue
                        time.sleep(.025)
                    if cmd=="G28":self.position={a:0. for a in "XYZ"}
                    if cmd.startswith("G1 "):
                        for axis,value in re.findall(r"([XYZ])(-?\d+(?:\.\d+)?)",cmd):self.position[axis]=float(value)
                    if cmd.startswith("M104"):
                        self.target=int(cmd.split("S")[1])
                    if cmd.startswith("M105"):
                        reply=f"ok T:{self.actual:.2f} /{self.target}.00 @:0\n"
                    elif cmd.startswith("M114"):
                        reply=" ".join(f"{axis}:{value:.2f}" for axis,value in self.position.items())+" E:0.00 Count X:0 Y:0 Z:0\nok\n"
                    elif cmd.startswith("M119"):
                        reply="Reporting endstop status\nx_min: TRIGGERED\ny_min: open\nz_min: open\nok\n"
                    elif cmd.startswith("M115"):
                        reply="FIRMWARE_NAME:Marlin 2.0.5 MACHINE_TYPE:Tronxy X1 Custom\nok\n"
                    else:reply="ok\n"
                    os.write(self.master,reply.encode())
            except OSError:
                if not self.closed:time.sleep(.03)
    def close(self):
        self.closed=True
        self.thread.join(1)
        os.close(self.master);os.close(self.slave)

def wait_until(predicate, seconds=15):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        if predicate(): return
        time.sleep(.025)
    raise AssertionError("Timeout waiting for condition")

class Validation(unittest.TestCase):
    def test_temperature_and_comments(self):
        self.assertEqual(temperature("ok T:27.00 /0.00 @:0"),(27.,0.))
        self.assertEqual(checked_line("G1 X1 ; comment",1),"G1 X1")
        self.assertEqual(checked_line("M109 S 200",1),"M109 S 200")
    def test_reject_unsafe(self):
        for command in ["M104 S230","M104 S250 S200","M109 R230","M211 S0","M500","M140 S60","M203 X400","M204 P3000","N1 G28*2","G1 X"+"1"*100]:
            with self.subTest(command=command),self.assertRaises(ValueError):checked_line(command,1)
    def test_job(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.gcode";p.write_text(";@pause\nG90\nG1 X10 Y10 E1\n")
            job=load_job(p)
            self.assertEqual(job.lines,["G90","G1 X10 Y10 E1","M400","M104 S0"])
            self.assertEqual(job.segments,[(0.,0.,10.,10.)])
            self.assertEqual(p.read_text(),";@pause\nG90\nG1 X10 Y10 E1\n")

class Integration(unittest.TestCase):
    def setUp(self):
        self.virtual=VirtualMarlin()
        self.c=Controller()
        self.c.request("connect",self.virtual.port)
        wait_until(lambda:self.c.state=="ready")
    def tearDown(self):
        self.c.request("close")
        self.c.worker.join(10)
        self.virtual.close()
        self.assertFalse(self.c.worker.is_alive())
    def test_serial_print_resend_pause_resume(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"small.gcode"
            p.write_text("G90\nM82\n"+"\n".join(f"G1 X{i%100} Y5 F600" for i in range(75)))
            job=load_job(p)
            self.c.request("start",job,True)
            wait_until(lambda:self.c.state=="printing" and len(self.virtual.numbered)>5)
            self.c.request("pause")
            wait_until(lambda:self.c.state=="paused" and self.c.core.paused)
            self.c.request("resume")
            wait_until(lambda:self.c.state=="ready",25)
            self.assertTrue(self.virtual.resend)
            self.assertTrue(any("M400" in x for x in self.virtual.numbered))
            self.assertTrue(any("M104 S0" in x for x in self.virtual.numbered))
            self.assertEqual(self.virtual.target,0)
    def test_cancel_verifies_target_zero(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"cancel.gcode";p.write_text("G90\nM104 S200\n"+"\n".join(f"G1 X{i%100} Y5 F600" for i in range(250)))
            self.c.request("start",load_job(p),True)
            wait_until(lambda:self.c.state=="printing" and self.virtual.target==200 and len(self.virtual.numbered)>8)
            self.c.request("cancel")
            wait_until(lambda:self.c.state=="ready",15)
            self.assertEqual(self.virtual.target,0)
            self.assertIn("M400",self.virtual.commands)
            self.assertIn("M104 S0",self.virtual.commands)
            self.assertNotIn("M112",self.virtual.commands)
            self.assertLess(len(self.virtual.numbered),250)
            p.write_text("G90\nG1 X5 Y5 F600\n")
            self.c.request("start",load_job(p),True)
            wait_until(lambda:self.c.state in ("printing","finishing"))
            wait_until(lambda:self.c.state=="ready",15)
            self.assertEqual(self.virtual.target,0)
    def test_emergency(self):
        self.c.request("stop")
        wait_until(lambda:self.c.state=="stopped" and self.c.core is None)
        self.assertIn("M112",self.virtual.commands)
    def test_gating(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.gcode";p.write_text("G90\n")
            self.c.request("start",load_job(p),False)
            time.sleep(.4)
            self.assertEqual(self.c.state,"ready")
            self.assertFalse(self.virtual.numbered)

if __name__=="__main__":unittest.main()
