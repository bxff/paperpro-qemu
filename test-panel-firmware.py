#!/usr/bin/env python3
"""CrossLink-NX sysCONFIG transfer regression over real i.MX eCSPI and QMP.
Requires synthetic Paper Pro fixture. No actual tablet/credentials.
"""
import json, os, shlex, subprocess, tempfile, sys
from pathlib import Path
vendor = Path(sys.argv[2]).resolve() if len(sys.argv)>2 else None
os.chdir(Path(__file__).resolve().parent / 'repo')
name = sys.argv[1] if len(sys.argv) > 1 else 'paperpro-scc-qtest'
argv=shlex.split(subprocess.check_output(['./eink','run',name,'--headless','--dry-run','--','-nic','none'],text=True).strip())
image=vendor.read_bytes() if vendor else bytes(range(256))*3
fixture=tempfile.NamedTemporaryFile(prefix='cumulus-',suffix='.bit')
fixture.write(image);fixture.flush()
argv[argv.index('mon:stdio')]='null'
argv[argv.index('-machine')+1]+=f',panel-firmware={vendor or fixture.name}'

with tempfile.TemporaryDirectory(prefix='elan-qtest-') as d:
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

    def pin(name,v):qt(f'set_irq_in /machine/panel {name} 0 {v}')
    def transfer(data,read=0):
        base=0x30830000;ctl=1|(1<<4)|(7<<20)
        pin('ssi-gpio-cs',0);w(base+8,ctl)
        out=[]
        for b in data:
            w(base+4,b);w(base+8,ctl|4);r(base)
        for _ in range(read):
            w(base+4,0);w(base+8,ctl|4);out.append(r(base)&255)
        pin('ssi-gpio-cs',1)
        return bytes(out)
    def count():return qmp("qom-get",{"path":"/machine/panel","property":"firmware-received"})
    def programmed():return qmp("qom-get",{"path":"/machine/panel","property":"firmware-programmed"})
    def status():return int.from_bytes(transfer(bytes.fromhex('3c000000'),4),'big')
    def init(explicit_address=True):
        pin('program-n',0);qt('clock_step 200000');pin('program-n',1)
        transfer(bytes.fromhex('00a4c6f48a'))
        response=transfer(bytes.fromhex('e0000000'),4);assert response==bytes.fromhex('010f0043'),response.hex()
        transfer(bytes.fromhex('c6000000'));assert status()==0
        if explicit_address:transfer(bytes.fromhex('46000000'))
    try:
        assert 'QMP' in json.loads(p.stdout.readline());qmp('qmp_capabilities')
        init()
        transfer(bytes.fromhex('7a000000')+image[:10])
        transfer(bytes.fromhex('26000000'))
        assert count()==10 and status()&(1<<13) and not status()&(1<<8) and not programmed()
        init()
        wrong=bytes([image[0]^1])+image[1:10]
        transfer(bytes.fromhex('7a000000')+wrong)
        transfer(bytes.fromhex('26000000'))
        assert count()==0 and status()&(1<<13) and not programmed()
        init()
        transfer(bytes.fromhex('7a000000')+image)
        assert count()==len(image) and status()==0
        transfer(bytes.fromhex('26000000'));assert status()==1<<8 and programmed()
        pin('program-n',0);qt('clock_step 200000');assert count()==0 and status()==0 and not programmed()
        # Exact observed launch U-Boot: GPIO PROGRAMN resets the pointer,
        # followed by SSPI, ISC, status and burst without LSC_INIT_ADDRESS.
        init(explicit_address=False)
        transfer(bytes.fromhex('f0000000'),4)
        assert status()==0
        transfer(bytes.fromhex('7a000000')+image)
        transfer(bytes.fromhex('26000000'))
        assert count()==len(image) and status()==1<<8 and programmed()
        pin('program-n',0);qt('clock_step 200000');assert count()==0 and not programmed()
        # Pointer reset alone must not permit a burst without ISC enable.
        transfer(bytes.fromhex('7a000000')+image[:8])
        transfer(bytes.fromhex('26000000'))
        assert not programmed() and count()==0 and status()&(1<<13)
        print(f'PASS: CrossLink-NX actual eCSPI, exact {len(image)} bytes, partial/mismatch rejected, ISC disable DONE, reset')
    finally:
        qmp('quit');p.wait(timeout=30)
