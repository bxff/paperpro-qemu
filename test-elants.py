#!/usr/bin/env python3
"""ELAN digitizer packet regression over real i.MX eCSPI and QMP input.
Requires synthetic Paper Pro fixture. No actual tablet/credentials.
"""
import json, os, shlex, subprocess, tempfile, sys
from pathlib import Path
os.chdir(Path(__file__).resolve().parent / 'repo')
name = sys.argv[1] if len(sys.argv) > 1 else 'paperpro-scc-qtest'
argv=shlex.split(subprocess.check_output(['./eink','run',name,'--headless','--dry-run','--','-nic','none'],text=True).strip())
argv[argv.index('mon:stdio')]='null'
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
    def prop(k,v,error=False):qmp('qom-set',{'path':'/machine/digitizer','property':k,'value':v},error)
    def ev(events):qmp('input-send-event',{'events':events})
    def absval(axis,val):return {'type':'abs','data':{'axis':axis,'value':val}}
    def btn(down):return {'type':'btn','data':{'button':'left','down':down}}
    def check_pen(data,flags,pressure,txval,tyval):
        assert len(data)==42 and data[0]==7 and data[1]==flags, data.hex()
        assert int.from_bytes(data[6:8],'little')==pressure,data.hex()
        assert int.from_bytes(data[9:11],'little',signed=True)==txval,data.hex()
        assert int.from_bytes(data[11:13],'little',signed=True)==tyval,data.hex()
        assert data[41]==sum(data[:41])%256,data.hex()
    try:
        assert 'QMP' in json.loads(p.stdout.readline());qmp('qmp_capabilities')
        assert qmp('query-status')['running']
        pin('reset-n',0);pin('reset-n',1)
        assert packet(4)==b'\x55'*4
        transfer(bytes([0x5b,0,0,0,0,0]))
        geometry=packet(17);assert geometry[0]==0x9b
        transfer(bytes([0x53,0xd6,0,1,0,0]))
        osr=packet(6)[3]
        assert (geometry[2]-1)*osr==2832 and (geometry[3]-1)*osr==2064
        assert (geometry[2]-1)*260==15340 and (geometry[3]-1)*260==11180
        print("PASS: old ELAN geometry and finger OSR real SPI commands match pen/touch coordinate ranges")
        prop('pen-pressure',1200);prop('pen-tilt-x',-1900);prop('pen-tilt-y',4700)
        prop('pen-pressure',4097,True);prop('pen-tilt-y',9001,True)
        ev([absval('x',10000),absval('y',20000),btn(True)])
        check_pen(packet(42),3,1200,-1900,4700)
        prop('pen-inverted',True,True)
        ev([btn(False)]);check_pen(packet(42),1,0,-1900,4700)
        prop('pen-inverted',True);check_pen(packet(42),0,0,-1900,4700)
        ev([btn(True)]);check_pen(packet(42),25,1200,-1900,4700)
        ev([btn(False)]);check_pen(packet(42),9,0,-1900,4700)
        print('PASS: actual SPI packet pressure/tilt, release, eraser flags, checksum and range validation')
        def mtt(slot,kind,axis='x',value=0):
            return {'type':'mtt','data':{'type':kind,'slot':slot,'tracking-id':slot+50 if kind not in ('end','cancel') else -1,'axis':axis,'value':value}}
        def check_touch(data,mask,coords):
            assert len(data)==42 and data[0]==0x62,data.hex()
            assert data[1]|((data[2]&0x30)<<4)==mask,data.hex()
            assert data[34]==sum(data[:34])%256,data.hex()
            for slot,(rawx,rawy) in coords.items():
                off=3+3*slot
                x=((data[off]&0xf0)<<4)|data[off+1]
                y=((data[off]&15)<<8)|data[off+2]
                assert abs(x-(32767-rawy)*2832//32767)<=1,(slot,x,rawy)
                assert abs(y-rawx*2064//32767)<=1,(slot,y,rawx)
                assert (data[35+slot//2]>>(0 if slot%2 else 4))&15==3
        ev([mtt(0,'begin'),mtt(0,'data','x',10000),mtt(0,'data','y',22000),mtt(9,'begin'),mtt(9,'data','x',26000),mtt(9,'data','y',11000)])
        check_touch(packet(42),1|512,{0:(10000,22000),9:(26000,11000)})
        ev([mtt(9,'update'),mtt(9,'data','x',20000),mtt(9,'data','y',15000)])
        check_touch(packet(42),1|512,{0:(10000,22000),9:(20000,15000)})
        ev([mtt(0,'end')]);check_touch(packet(42),512,{9:(20000,15000)})
        ev([mtt(9,'cancel')]);check_touch(packet(42),0,{})
        print('PASS: actual two-contact SPI packets, ten-slot bit layout, movement, release, cancellation and checksum')

    finally:
        p.terminate();p.wait(timeout=10)
