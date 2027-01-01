#!/usr/bin/env python3
"""Native Hall contacts over actual GPIO3 MMIO and QMP.
Requires synthetic Paper Pro fixture. No actual tablet/credentials.
"""
import json, os, shlex, subprocess, tempfile, sys
from pathlib import Path
os.chdir(Path(__file__).resolve().parent / 'repo')
name = sys.argv[1] if len(sys.argv) > 1 else 'paperpro-scc-qtest'
argv=shlex.split(subprocess.check_output(['./eink','run',name,'--headless','--dry-run','--','-nic','none'],text=True).strip())
argv[argv.index('mon:stdio')]='null'
with tempfile.TemporaryDirectory(prefix='hall-qtest-') as d:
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

    base=0x30220000
    def set_contact(name,value):
        qmp('qom-set',{'path':'/machine/hall-sensors','property':name,'value':value})
        assert qmp('qom-get',{'path':'/machine/hall-sensors','property':name})==value
    try:
        assert 'QMP' in json.loads(p.stdout.readline());qmp('qmp_capabilities')
        assert r(base+8)&0x12==0x12
        w(base+0x0c,(3<<2)|(3<<8)) # falling-edge detection, GPIO3_1/_4
        w(base+0x18,0xffffffff)
        set_contact('folio-closed',True)
        assert r(base+8)&0x12==0x10 and r(base+0x18)&2
        w(base+0x18,2)
        set_contact('marker-hall-active',True)
        assert r(base+8)&0x12==0 and r(base+0x18)&0x10
        set_contact('folio-closed',False)
        assert r(base+8)&0x12==2
        set_contact('marker-hall-active',False)
        assert r(base+8)&0x12==0x12
        print('PASS: actual active-low GPIO3 folio and marker Hall contacts, independent edges')
    finally:
        qmp('quit');p.wait(timeout=30)
