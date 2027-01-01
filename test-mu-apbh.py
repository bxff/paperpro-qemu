#!/usr/bin/env python3
"""i.MX8MM idle MU and APBH register front ends without invented peers."""
import os,shlex,subprocess,sys
from pathlib import Path
os.chdir(Path(__file__).resolve().parent/'repo')
name=sys.argv[1] if len(sys.argv)>1 else 'paperpro-scc-qtest'
argv=shlex.split(subprocess.check_output(['./eink','run',name,'--headless','--dry-run','--','-nic','none'],text=True));argv[argv.index('mon:stdio')]='null'
p=subprocess.Popen(argv+['-accel','qtest','-snapshot','-monitor','none','-qtest','stdio','-qtest-log','/dev/null'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
def q(cmd):
    p.stdin.write(cmd+'\n');p.stdin.flush()
    while True:
        line=p.stdout.readline().strip()
        if line.startswith('IRQ '):continue
        assert line.startswith('OK'),(cmd,line,p.poll())
        return line.split()[1:]
def r(addr):return int(q(f'readl {addr:#x}')[0],16)
def w(addr,v):q(f'writel {addr:#x} {v:#x}')
MU=0x30aa0000
APBH=0x33000000
try:
    assert r(MU+0x20)==0x00f00000
    assert r(MU+0x24)==0
    for i in range(4):
        w(MU+4*i,0x10203040+i)
        assert not r(MU+0x20)&(1<<(23-i))
        assert r(MU+0x10+4*i)==0
    assert r(MU+0x20)==0
    w(MU+0x24,0x00010000) # pending outgoing doorbell, no fake remote IRQ
    assert r(MU+0x24)==0x00010000 and r(MU+0x20)==0
    w(MU+0x24,1<<5)
    assert r(MU+0x20)==0x00f00000 and r(MU+0x24)==0
    assert r(APBH)==0xc0000000
    w(APBH+8,1<<31);assert r(APBH)==0x40000000
    w(APBH+8,1<<30);assert r(APBH)==0
    w(APBH+4,1<<31);assert r(APBH)==0xc0000000
    w(APBH+8,0xc0000000);assert r(APBH)==0
    w(APBH+4,0x30000000);assert r(APBH)==0x30000000
    w(APBH+0x14,0xffff0000);assert r(APBH+0x10)==0x000f0000
    for i in range(4):
        w(APBH+0x110+0x70*i,0x40000000+0x100*i)
        w(APBH+0x140+0x70*i,1)
        assert r(APBH+0x140+0x70*i)==0x10000
    q('clock_step 1000000000')
    assert r(APBH+0x10)==0x000f0000 and r(APBH+0x20)==0
    w(APBH+0x34,1<<16)
    assert r(APBH+0x110)==r(APBH+0x140)==0
    assert r(APBH+0x1b0)==0x10000 # channel 1 not reset
    print('PASS: idle MU TX busy without peer, reset; APBH reset/gate and channel state, no fabricated DMA completion')
finally:
    p.terminate();p.wait(timeout=10)
