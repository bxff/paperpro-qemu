#!/usr/bin/env python3
"""SDIO enumeration of optional NXP SD9177 endpoint via real USDHC2.
Tests transport enumeration and fail-closed firmware errors without vendor data.
"""
import os, shlex, subprocess, sys
from pathlib import Path
os.chdir(Path(__file__).resolve().parent/'repo')
name=sys.argv[1] if len(sys.argv)>1 else 'paperpro-scc-qtest'
argv=shlex.split(subprocess.check_output(['./eink','run',name,'--headless','--dry-run','--','-nic','none'],text=True).strip())
argv[argv.index('mon:stdio')]='null';argv[argv.index('-machine')+1]+=',wifi-probe=on'
p=subprocess.Popen(argv+['-accel','qtest','-snapshot','-monitor','none','-qtest','stdio','-qtest-log','/dev/null'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
def qt(s):
    p.stdin.write(s+'\n');p.stdin.flush()
    while True:
        ln=p.stdout.readline().strip()
        if ln.startswith('IRQ '):continue
        assert ln.startswith('OK'),(s,ln,p.poll())
        return ln.split()[1:]
base=0x30b50000
def w(a,v):qt(f'writel {base+a:#x} {v:#x}')
def r(a):return int(qt(f'readl {base+a:#x}')[0],16)
def pin(n,v):qt(f'set_irq_in /machine/wifi-card power-reset {n} {v}')
def cmd(c,arg=0,response=2,expect_error=False):
    w(0x30,0xffffffff); w(8,arg);w(0x0c,(c<<24)|(response<<16));
    irq=r(0x30)
    if expect_error: assert irq & (1<<16),(c,hex(irq))
    else: assert irq&1 and not irq&(1<<16),(c,hex(irq))
    return r(0x10)
def rd(addr,fn=0):return cmd(52,(fn<<28)|(addr<<9))
def wr(addr,val,fn=0):return cmd(52,(1<<31)|(fn<<28)|(addr<<9)|val)
try:
    w(0x2c,0x7);w(0x34,0xffffffff);pin(0,0);pin(1,0)
    cmd(5,expect_error=True)
    pin(0,1);cmd(5,expect_error=True)
    pin(1,1)
    assert cmd(5)==0x90ff8000
    assert cmd(3)==0x10000
    cmd(7,0x10000)
    assert rd(0)==0x32 and rd(0x100)==7
    assert [rd(0x1000+i) for i in range(6)]==[0x20,4,0x71,0x04,0x05,0x02]
    assert [rd(0x1100+i) for i in range(6)]==[0x20,4,0x71,0x04,0x05,0x02]
    assert wr(2,2)==2 and rd(3)==2
    assert wr(4,3)==3 and rd(5)==0
    assert rd(0,1)==0x800 # explicit unsupported vendor command
    assert rd(0x8,1)==0 and wr(0x8,0xc3,1)==0xc3 and rd(0x8,1)==0xc3
    assert wr(0xd9,0xff,1)==1 and wr(0xc4,0xff,1)==4 and wr(0xc5,0xff,1)==1
    assert wr(0xd8,0xff,1)==16 and rd(0xe8,1)==0 and rd(0xe9,1)==0
    assert rd(0x5c,1)==12
    assert rd(0xc8,1)==1 and rd(0xf0,1)==0x24 and rd(0xf4,1)==3
    assert rd(0,2)==0x200
    wr(6,8);assert rd(3)==0 and rd(0)==0x32
    pin(1,0); assert not (r(0x24)&(1<<16)); w(0x2c,0x7); w(0x34,0xffffffff); cmd(5,expect_error=True)
    print('PASS: actual USDHC2 SDIO power/reset, CMD5/3/7/52, matching stock driver ID, enable/reset and explicit unsupported vendor commands')
finally:
    p.terminate();p.wait(timeout=10)
