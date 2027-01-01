#!/usr/bin/env python3
"""Actual SNVS MMIO boot counter enable, ticking, freeze and resume."""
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
base=0x30370000
def r(off):return int(q(f'readl {base+off:#x}')[0],16)
def w(off,v):q(f'writel {base+off:#x} {v:#x}')
def tick(ns):q(f'clock_step {ns}')
def count():return (r(0x24)<<32)|r(0x28)
try:
    assert r(8)==0 and count()==0
    tick(1000000000);assert count()==0
    w(8,1);assert r(8)==1
    tick(1000000000);assert count()==32768
    w(8,0);tick(2000000000);assert count()==32768
    w(8,1);tick(500000000);assert count()==49152
    w(8,1);tick(500000000);assert count()==65536
    print('PASS: actual SNVS high-power 32.768kHz boot counter, independent enable/freeze/resume')
finally:
    p.terminate();p.wait(timeout=10)
