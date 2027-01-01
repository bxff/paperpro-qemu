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
import struct
import tempfile
import zlib

vendor_fixture = Path(sys.argv[2]).resolve() if len(sys.argv)>2 else None
os.chdir(Path(__file__).resolve().parent / "repo")
name = sys.argv[1] if len(sys.argv) > 1 else "paperpro-scc-qtest"
argv = shlex.split(subprocess.check_output(
    ["./eink", "run", name, "--headless", "--dry-run", "--", "-nic", "none"], text=True
).strip())
records=[(0x220000+i*0x80,bytes((i+j)&255 for j in range(128))) for i in range(16)]
fixture=tempfile.NamedTemporaryFile(prefix="ctn730-ihex-",suffix=".bin")
fixture.write(struct.pack(">IHBB",0,2,11,4))
for addr,data in records:fixture.write(struct.pack(">IH",addr,len(data))+data+b"\0\0")
fixture.write(struct.pack(">IH",0,0));fixture.flush()
major,minor=11,4
if vendor_fixture:
    data=vendor_fixture.read_bytes()
    assert struct.unpack_from(">IH",data)==(0,2)
    major,minor=data[6:8]
    records=[]
    pos=8
    while pos+136<=len(data):
        addr,n=struct.unpack_from(">IH",data,pos)
        assert n==128 and addr<=0xffffff
        records.append((addr,data[pos+6:pos+134]))
        pos+=136
    assert pos+6==len(data) and struct.unpack_from(">H",data,pos+4)[0]==0
argv[argv.index("mon:stdio")] = "null"
argv[argv.index("-machine")+1]+=f",nfc-update={vendor_fixture or fixture.name}"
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


def open_session():
    send(3,2,major,minor)
    assert frame()==[0x43,1,0]
def page(addr,data,status=0):
    send(5,3+len(data),*(addr.to_bytes(3,"little")), *data)
    assert frame()==[0x45,1,status]
def commit(crc,status=0):
    send(4,4,*crc.to_bytes(4,"little"))
    assert frame()==[0x44,1,status]
try:
    qtest("irq_intercept_out /machine/nfc irq")
    qtest("set_irq_in /machine/nfc select 0 1")
    qtest("set_irq_in /machine/nfc power 0 1")
    qtest("clock_step 20000000")
    assert frame()==[0x80,2,1,0]
    open_session()
    page(records[0][0]+1,records[0][1],1)
    open_session()
    page(*records[0])
    commit(0,1)
    crc=zlib.crc32(b"".join(data for _,data in records))
    if not vendor_fixture:
        open_session()
        for addr,data in records:page(addr,data)
        commit(crc^1,1)
    open_session()
    for addr,data in records:page(addr,data)
    commit(crc)
    send(3,2,major,minor)
    assert frame()==[0x43,1,0x30]
    send(0,1,0)
    qtest("clock_step 20000000")
    assert frame()==[0x80,3,0,major,minor]
    print(f"PASS: CTN730 real I2C {len(records)} pages, CRC {crc:08x}, invalid address and incomplete rejection, full commit, reset version {major}.{minor}"+ ("; wrong CRC rejection also verified" if not vendor_fixture else ""))
finally:
    proc.terminate()
    proc.wait(timeout=10)
    fixture.close()
