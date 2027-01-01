#!/usr/bin/env python3
"""Run a CTN730 host protocol regression through real emulated i.MX I2C.
Requires a prepared synthetic Paper Pro machine and the patched QEMU build.
QTest stdio keeps the fixture local and independent of host socket support.
"""
import os
from pathlib import Path
import shlex
import subprocess
import sys

os.chdir(Path(__file__).resolve().parent / "repo")
name = sys.argv[1] if len(sys.argv) > 1 else "paperpro-scc-qtest"
argv = shlex.split(subprocess.check_output(
    ["./eink", "run", name, "--headless", "--dry-run", "--", "-nic", "none"], text=True
).strip())
argv[argv.index("mon:stdio")] = "null"
argv += ["-accel", "qtest", "-snapshot", "-monitor", "none", "-qtest", "stdio", "-qtest-log", "/dev/null"]
base = 0x30a20000
CR, SR, DR = base + 8, base + 12, base + 16
proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                        stderr=sys.stderr, text=True, bufsize=1)
irq = []


def qtest(cmd):
    proc.stdin.write(cmd + "\n")
    proc.stdin.flush()
    while True:
        line = proc.stdout.readline().strip()
        if line.startswith("IRQ "):
            irq.append(line)
            continue
        if not line.startswith("OK"):
            raise AssertionError((cmd, line, proc.poll()))
        return line.split()[1:]


def w(addr, value):
    qtest(f"writeb {addr:#x} {value:#x}")


def r(addr):
    return int(qtest(f"readb {addr:#x}")[0], 16)



def start(read=False, ack=True):
    w(CR, 0xf8)
    assert r(SR) & 0x20
    w(DR, (0x28 << 1) | read)
    assert r(SR) & 0x02
    assert bool(r(SR) & 1) != ack, (hex(r(SR)), irq, read, ack)
    w(SR, 0)

def send(*data):
    start()
    for byte in data:
        w(DR, byte)
        assert r(SR) & 2 and not r(SR) & 1
        w(SR, 0)
    w(CR, 0xc8)
    assert not r(SR) & 0x20

def readn(n):
    start(True)
    ctrl = 0xe8 if n == 1 else 0xe0
    w(CR, ctrl)
    r(DR)
    assert r(SR) & 2
    w(SR, 0)
    out=[]
    for i in range(n):
        if i == n-1:
            ctrl &= ~0x30
        elif i == n-2:
            ctrl |= 0x08
        w(CR, ctrl)
        out.append(r(DR))
        if i != n-1:
            assert r(SR)&2
            w(SR,0)
    return out

def frame():
    h=readn(2)
    return h+readn(h[1]) if h[1] else h

try:
    qtest("irq_intercept_out /machine/nfc irq")
    start(ack=False)
    w(CR,0xc8)
    qtest("set_irq_in /machine/nfc select 0 1")
    qtest("set_irq_in /machine/nfc power 0 1")
    qtest("clock_step 20000000")
    assert frame()==[0x80,2,1,0]
    assert "IRQ raise 0" in irq and "IRQ lower 0" in irq,irq
    send(3,2,1,0)
    assert frame()==[0x43,1,4]  # updater explicitly rejected
    send(0,1,0)
    qtest("clock_step 20000000")
    assert frame()==[0x80,3,0,0,0]
    send(1,2,9,7)
    assert frame()==[0x41,1,0]
    send(2,1,9)
    assert frame()==[0x42,2,0,7]
    send(7,2,0,1)
    assert frame()==[0x47,1,0]
    send(8,1,0)
    assert frame()==[0x48,2,0,1]
    send(0x10,2,0x64,0)
    assert frame()==[0x50,1,0]
    send(0x0c,1,2)
    assert frame()==[0x4c,4,0,2,1,1]
    send(0x0c,1,4)
    assert frame()==[0x4c,4,0,4,1,0xab]
    qtest("set_irq_in /machine/nfc virtual-marker 0 1")
    assert frame()==[0x92,8,0,2,0x52,0x4d,0,0,0,1]
    send(0xc,1,4)
    assert frame()==[0x4c,4,0,4,1,75]
    qtest("set_irq_in /machine/nfc virtual-marker 1 1")
    assert frame()==[0x94,1,0]
    qtest("clock_step 2000000")
    assert frame()==[0x95,1,75]
    send(0xc,1,2)
    assert frame()==[0x4c,4,0,2,1,3]
    send(0x16,0)
    assert frame()==[0x56,1,0]
    qtest("clock_step 2000000")
    assert frame()==[0x94,1,2]
    qtest("clock_step 2000000")
    assert frame()==[0x96,1,0]
    send(0xc,1,2)
    assert frame()==[0x4c,4,0,2,1,5]
    send(0x17,0)
    assert frame()==[0x57,1,0]
    qtest("clock_step 2000000")
    assert frame()==[0x97,1,0]
    qtest("clock_step 2000000")
    assert frame()==[0x94,1,0]
    qtest("set_irq_in /machine/nfc virtual-marker 0 0")
    assert frame()==[0x94,1,2]
    qtest("clock_step 2000000")
    assert frame()==[0x92,1,2]
    send(0xc,1,4)
    assert frame()==[0x4c,4,0,4,1,0xab]
    send(0x20,0)
    assert frame()==[0x60,1,0]
    qtest("clock_step 1000000")
    assert frame()==[0xa2,1,2]  # No application peer: honest activation failure.
    send(0x21,0)
    assert frame()==[0x61,1,0]
    qtest("clock_step 1000000")
    assert frame()==[0xa2,1,1]  # Disconnected, not a simulated app payload.
    print("PASS: actual CTN host protocol detects synthetic marker UID, reads battery, charging/pause/resume and detach events; app activation reports unavailable")
    send(0x11,0)
    assert frame()==[0x51,1,0]
    qtest("clock_step 2000000")
    assert frame()==[0x91,1,0]
    qtest("set_irq_in /machine/nfc select 0 0")
    start(ack=False)
    w(CR,0xc8)
    qtest("set_irq_in /machine/nfc select 0 1")
    qtest("set_irq_in /machine/nfc power 0 0")
    start(ack=False)
    w(CR,0xc8)
    print("PASS: CTN730 power/mux, boot IRQ, reset framing, explicit updater rejection, parameter roundtrip, detection and absent marker")
finally:
    proc.terminate()
    proc.wait(timeout=10)
