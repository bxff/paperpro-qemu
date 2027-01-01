#!/usr/bin/env python3
"""ELAN IAP transfer regression over real i.MX eCSPI and QMP.
Requires synthetic Paper Pro fixture. No actual tablet/credentials.
"""
import json, os, shlex, subprocess, tempfile, sys
from pathlib import Path
os.chdir(Path(__file__).resolve().parent / 'repo')
name = sys.argv[1] if len(sys.argv) > 1 else 'paperpro-scc-qtest'
argv=shlex.split(subprocess.check_output(['./eink','run',name,'--headless','--dry-run','--','-nic','none'],text=True).strip())
image=bytearray((i*17+13)&255 for i in range(180708))
image[0x2c14e:0x2c150]=(0x4100).to_bytes(2,'little')
image[0x2bc3a:0x2bc3c]=(0x6711).to_bytes(2,'little')
image[-4:-2]=(0x7915).to_bytes(2,'little')
fixture=tempfile.NamedTemporaryFile(prefix='elan-iap-',suffix='.bin')
fixture.write(image);fixture.flush()
argv[argv.index('mon:stdio')]='null'
argv[argv.index('-machine')+1]+=f',elan-update={fixture.name}'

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
    def pin(name,v):qt(f'set_irq_in /machine/digitizer {name} 0 {v}')
    def transfer(data):
        base=0x30830000; ctl=1|(1<<5)|(1<<18)|(7<<20)
        pin('ssi-gpio-cs',0); w(base+8,ctl)
        out=[]
        for b in data:
            w(base+4,b);w(base+8,ctl|4);out.append(r(base)&255)
        pin('ssi-gpio-cs',1)
        return bytes(out)
    def packet(n):return transfer(b"\xff"*n)

    def count():return qmp("qom-get",{"path":"/machine/digitizer","property":"update-received"})
    def version():
        transfer(bytes([0x53,0,0,1,0,0]))
        b=packet(6)
        return ((b[1]&15)<<12)|(b[2]<<4)|(b[3]>>4)
    try:
        assert 'QMP' in json.loads(p.stdout.readline());qmp('qmp_capabilities')
        pin('reset-n',0);pin('reset-n',1)
        for b in (0x96,0x80,0x1f,0,0,0x21):transfer(bytes([b]))
        assert packet(6)[3:5]==bytes([0x79,0x15])
        for b in b'EIAP'+bytes([0x10]):transfer(bytes([b]))
        transfer(image[:132]);assert packet(2)==b"\xaa\xaa"
        assert count()==132
        # Mismatch: must not advertise a new firmware version or count bytes.
        bad=bytearray(image[132:264]);bad[21]^=1
        transfer(bad);assert packet(2)!=b"\xaa\xaa" and count()==0
        transfer(image[:132]);assert packet(2)==b"\xaa\xaa" and count()==132
        pin('reset-n',0);pin('reset-n',1);assert packet(4)==b"\x55"*4
        assert version()==0x6712
        print("PASS: ELAN IAP real SPI remark query, entry, byte-exact page, mismatch rejection, retry and incomplete update preserves firmware identity")
        # Every firmware page is a contiguous 132-byte eCSPI burst. A page
        # occupies 33 words, within the real controller's TX FIFO depth.
        def page(data):
            assert len(data)==132
            base=0x30830000; ctl=1|(1<<5)|(1<<18)|((132*8-1)<<20)
            pin('ssi-gpio-cs',0);w(base+8,ctl)
            for i in range(0,132,4):w(base+4,int.from_bytes(data[i:i+4],"big"))
            w(base+8,ctl|4)
            for _ in range(33):r(base)
            pin('ssi-gpio-cs',1)
        for b in (0x96,0x80,0x1f,0,0,0x21):transfer(bytes([b]))
        assert packet(6)[3:5]==bytes([0x79,0x15])
        for b in b'EIAP'+bytes([0x10]):transfer(bytes([b]))
        for i in range(0,len(image),132):
            page(image[i:i+132])
            assert packet(2)==b"\xaa\xaa",i
        assert count()==len(image)
        pin('reset-n',0);pin('reset-n',1);assert packet(4)==b"\x55"*4
        assert version()==0x6711
        print("PASS: all 180708 synthetic image bytes transferred across 1369 real SPI page bursts, firmware version changed only after complete update")
    finally:
        p.terminate();p.wait(timeout=10);fixture.close()
