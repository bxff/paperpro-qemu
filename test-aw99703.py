#!/usr/bin/env python3
"""Run a AW99703 frontlight register regression through real emulated i.MX I2C.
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
    w(DR, (0x36 << 1) | read)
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


def get(reg):
    send(reg)
    return readn(1)[0]

try:
    start(ack=False);w(CR,0xc8)
    qtest("set_irq_in /machine/frontlight enable 0 1")
    qtest("clock_step 1000000")
    assert get(0)==3
    assert get(6)==7 and get(7)==255
    send(0,0xff);assert get(0)==3
    send(6,0xff);assert get(6)==7
    send(6,3);send(7,64)
    assert get(6)==3 and get(7)==64
    send(1,1);qtest("clock_step 3000000")
    assert get(6)==7 and get(7)==255
    qtest("set_irq_in /machine/frontlight enable 0 0")
    start(ack=False);w(CR,0xc8)
    print("PASS: AW99703 native I2C enable/startup, ID, writable 11-bit brightness and reset")
finally:
    proc.terminate()
    proc.wait(timeout=10)
