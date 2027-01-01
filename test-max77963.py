#!/usr/bin/env python3
"""Run a charger ADC register/IRQ regression through real emulated i.MX I2C.
Requires a prepared synthetic Paper Pro machine and the patched QEMU build.
QTest stdio keeps the fixture local and independent of host socket support.
"""
import os
from pathlib import Path
import shlex
import subprocess
import sys

os.chdir(Path(__file__).resolve().parent / "repo")
name = sys.argv[1] if len(sys.argv) > 1 else "paperpro-329-diag3"
argv = shlex.split(subprocess.check_output(
    ["./eink", "run", name, "--headless", "--dry-run", "--", "-nic", "none"], text=True
).strip())
argv[argv.index("mon:stdio")] = "null"
argv += ["-accel", "qtest", "-snapshot", "-monitor", "none", "-qtest", "stdio", "-qtest-log", "/dev/null"]
base = 0x30a30000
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


def start(addr, read=False):
    w(CR, 0xf8)
    assert r(SR) & 0x20
    w(DR, (addr << 1) | read)
    assert r(SR) & 0x02 and not r(SR) & 0x01
    w(SR, 0)


def send(*data):
    start(0x69)
    for byte in data:
        w(DR, byte)
        assert r(SR) & 2 and not r(SR) & 1
        w(SR, 0)
    w(CR, 0xc8)
    assert not r(SR) & 0x20


def get(reg):
    send(reg)
    start(0x69, True)
    w(CR, 0xe8)
    r(DR)
    assert r(SR) & 2
    w(SR, 0)
    w(CR, 0xc8)
    return r(DR)



try:
    assert get(0x00)==0x63
    assert get(0x04)==0xff
    assert get(0x03)==0
    qtest("irq_intercept_out /machine/charger irq")
    # Configure one channel and unmask the conversion interrupt, as the
    # original 2024 Linux driver does. The conversion must not be immediate.
    send(0x04, 0xdf)
    send(0x30, 0x80)
    irq.clear()
    send(0x31, 1)
    assert get(0x31)&1
    assert not get(0x05)&0x20
    assert not get(0x03)&0x20
    qtest("clock_step 2000000")
    assert not get(0x31)&1
    assert get(0x05)&0x20
    assert "IRQ lower 0" in irq, irq
    assert get(0x03)&0x20
    assert not get(0x03)&0x20
    assert "IRQ raise 0" in irq, irq
    # Conversion while masked must retain status without asserting the line.
    send(0x04, 0xff)
    irq.clear()
    send(0x31, 1)
    qtest("clock_step 2000000")
    assert get(0x05)&0x20 and get(0x03)&0x20
    assert "IRQ lower 0" not in irq, irq
    print("PASS: MAX77963 actual I2C timed ADC conversion, TOP_INT_OK, read-clear latch, active-low IRQ and mask behavior")
finally:
    proc.terminate()
    proc.wait(timeout=10)
