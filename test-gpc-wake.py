#!/usr/bin/env python3
"""Native i.MX8MM GPC wake mask routing over MMIO and QMP.
Requires synthetic Paper Pro fixture. No actual tablet/credentials.
"""
import json, os, shlex, subprocess, tempfile, sys
from pathlib import Path
os.chdir(Path(__file__).resolve().parent / 'repo')
name = sys.argv[1] if len(sys.argv) > 1 else 'paperpro-scc-qtest'
argv=shlex.split(subprocess.check_output(['./eink','run',name,'--headless','--dry-run','--','-nic','none'],text=True).strip())
argv[argv.index('mon:stdio')]='null'
with tempfile.TemporaryDirectory(prefix='gpc-qtest-') as d:
    pipe=Path(d)/'qtest'; os.mkfifo(str(pipe)+'.in'); os.mkfifo(str(pipe)+'.out')
    rx=os.fdopen(os.open(str(pipe)+'.out',os.O_RDWR),'r',1)
    tx=os.fdopen(os.open(str(pipe)+'.in',os.O_RDWR),'w',1)
    p=subprocess.Popen(argv+['-accel','qtest','-snapshot','-monitor','none','-qmp','stdio','-chardev',f'pipe,id=qt,path={pipe}','-qtest','chardev:qt','-qtest-log','/dev/null'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
    def qmp(cmd,args=None,error=False):
        req={'execute':cmd,'id':cmd}
        if args is not None: req['arguments']=args
        p.stdin.write(json.dumps(req)+'\n');p.stdin.flush()
        while True:
            line=p.stdout.readline()
            assert line, (cmd,p.poll())
            r=json.loads(line)
            if r.get('id')!=cmd:continue
            if error: assert 'error' in r,r
            else: assert 'return' in r,r
            return r.get('return')
    def qt(s):
        tx.write(s+'\n');tx.flush()
        while True:
            ln=rx.readline().strip()
            if ln.startswith('IRQ '):continue
            assert ln.startswith('OK'),(s,ln)
            return ln.split()[1:]
    def w(addr,v):qt(f'writel {addr:#x} {v:#x}')
    def r(addr):return int(qt(f'readl {addr:#x}')[0],16)

    base=0x303a0000
    def pending():
        return qmp('qom-get',{'path':'/machine/soc','property':'gpc-pending-mask'})
    def irq(n,level):
        qt(f'set_irq_in /machine/soc external-irq {n} {level}')
    try:
        assert 'QMP' in json.loads(p.stdout.readline());qmp('qmp_capabilities')
        assert pending()==0
        # Arm GIC-500 documents global Sleep (bit 0) and Quiescent (31)
        # shared across every redistributor, but per-core ProcessorSleep.
        redist=[0x38880014 + i*0x20000 for i in range(4)]
        for addr in redist:
            assert r(addr)==6
        w(redist[1],0)
        assert r(redist[1])==0 and r(redist[0])==6
        w(redist[0],7)
        assert r(redist[0])==6  # Another redistributor is awake.
        w(redist[1],6)
        w(redist[2],0x80000006)
        assert r(redist[2])==6  # Quiescent is read only.
        w(redist[2],7)
        assert all(r(addr)==0x80000007 for addr in redist)
        irq(4,1)
        w(base+0x30,0xffffffef)
        assert pending()==1  # SoC GPC remains independent of GIC sleep.
        irq(4,0)
        w(base+0x30,0xffffffff)
        w(redist[3],6)
        assert all(r(addr)==6 for addr in redist)
        print('PASS: shared GIC-500 sleep/quiescence, read-only status, all-core precondition and independent wake')
        def power(name):
            return qmp('qom-get',{'path':'/machine/soc','property':name})
        assert power('gpc-sleeping-mask')==power('gpc-armed-mask')==0
        w(base+4,1)
        w(base+0x800,1)
        assert power('gpc-armed-mask')==1 and power('gpc-sleeping-mask')==0
        w(base+0x800,0)
        assert power('gpc-armed-mask')==power('gpc-sleeping-mask')==0
        for off in (0x30,0x40,0x1c0,0x1d0):
            assert r(base+off)==0xffffffff
        irq(4,1)
        assert pending()==0
        w(base+0x30,0xffffffef)
        assert pending()==1
        w(base+0x1c0,0xffffffef)
        assert pending()==5
        w(base+0x30,0xffffffff)
        assert pending()==4
        irq(4,0)
        assert pending()==0
        # An unrelated IRQ cannot wake core 2, and a high-bank IRQ
        # is routed through the correct word of the fourth core IMR.
        irq(19,1)
        assert pending()==0
        irq(19,0)
        irq(105,1)
        assert pending()==0
        w(base+0x1d0+12,0xfffffdff)
        assert pending()==8
        irq(105,0)
        assert pending()==0
        print('PASS: GPC external IRQ wake masks, independent cores, high-bank IRQ, masked sources and deassertion')
    finally:
        qmp('quit');p.wait(timeout=30)
