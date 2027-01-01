#!/usr/bin/env python3
"""Run a digital SCC register/IRQ regression through real emulated i.MX I2C.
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
argv += ["-S", "-snapshot", "-monitor", "none", "-qtest", "stdio", "-qtest-log", "/dev/null"]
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
    start(0x68)
    for byte in data:
        w(DR, byte)
        assert r(SR) & 2 and not r(SR) & 1
        w(SR, 0)
    w(CR, 0xc8)
    assert not r(SR) & 0x20


def get(reg):
    send(reg)
    start(0x68, True)
    w(CR, 0xe8)
    r(DR)
    assert r(SR) & 2
    w(SR, 0)
    w(CR, 0xc8)
    return r(DR)


try:
    assert get(0x16) == 0x60
    assert get(0x15) == 0x82
    assert get(0x07) == 0x97
    assert get(0x08) == 0x0d
    send(0x08, 0xff)
    assert get(0x08) == 0x0f
    send(0x07, 0xfb)
    assert get(0x07) == 0x9b
    send(0x03, 0xff)
    assert get(0x03) == 1
    send(0x03, 0)
    assert get(0x03) == 0
    send(0x07, 0x12, 0x34)
    assert get(0x07) == 0x12 and get(0x08) == 4
    send(0x16, 0)
    assert get(0x16) == 0x60
    qtest("irq_intercept_out /machine/scc irq")
    send(0x01, 0)  # synchronize initial high level with qtest interception
    irq.clear()
    qtest("set_irq_in /machine/scc fault 5 1")
    assert get(0x02) == 0x20
    assert get(0x00) == 0x20
    assert get(0x00) == 0
    assert get(0x02) == 0x20
    qtest("set_irq_in /machine/scc fault 5 0")
    assert get(0x02) == 0
    assert "IRQ raise 0" in irq and "IRQ lower 0" in irq, irq
    send(0x01, 0x20)
    irq.clear()
    qtest("set_irq_in /machine/scc fault 5 1")
    assert get(0x00) == 0x20
    assert not any(x == "IRQ lower 0" for x in irq), irq
    qtest("set_irq_in /machine/scc fault 5 0")
    qtest("set_irq_in /machine/scc fault 5 1")
    irq.clear()
    send(0x01, 0)
    assert "IRQ lower 0" in irq
    assert get(0x00) == 0x20
    assert "IRQ raise 0" in irq
    print("PASS: MAX77932 identity, reset defaults, writable masks, enable, fault status, read-clear latch and mask/IRQ behavior")
finally:
    proc.terminate()
    proc.wait(timeout=10)
