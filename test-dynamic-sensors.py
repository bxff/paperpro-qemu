#!/usr/bin/env python3
"""Dynamic stock battery/accelerometer readings over actual i.MX I2C.
Requires synthetic Paper Pro fixture. No actual tablet/credentials.
"""
import json, os, shlex, subprocess, tempfile, sys
from pathlib import Path
os.chdir(Path(__file__).resolve().parent / 'repo')
name = sys.argv[1] if len(sys.argv) > 1 else 'paperpro-scc-qtest'
argv=shlex.split(subprocess.check_output(['./eink','run',name,'--headless','--dry-run','--','-nic','none'],text=True).strip())
argv[argv.index('mon:stdio')]='null'
with tempfile.TemporaryDirectory(prefix='sensor-qtest-') as d:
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


    def bw(addr,value):qt(f"writeb {addr:#x} {value:#x}")
    def br(addr):return int(qt(f"readb {addr:#x}")[0],16)
    def start(base,addr,read=False):
        cr,sr,dr=base+8,base+12,base+16
        bw(cr,0xf8);assert br(sr)&0x20
        bw(dr,(addr<<1)|read);assert br(sr)&2 and not br(sr)&1;bw(sr,0)
    def send(base,addr,*values):
        cr,sr,dr=base+8,base+12,base+16
        start(base,addr)
        for b in values:
            bw(dr,b);assert br(sr)&2 and not br(sr)&1;bw(sr,0)
        bw(cr,0xc8)
    def get(base,addr,reg,n=1):
        cr,sr,dr=base+8,base+12,base+16
        send(base,addr,reg);start(base,addr,True)
        ctrl=0xe8 if n==1 else 0xe0
        bw(cr,ctrl);br(dr);assert br(sr)&2;bw(sr,0)
        out=[]
        for i in range(n):
            if i==n-1:ctrl&=~0x30
            elif i==n-2:ctrl|=8
            bw(cr,ctrl);out.append(br(dr))
            if i!=n-1:assert br(sr)&2;bw(sr,0)
        return int.from_bytes(bytes(out),'little')
    def prop(path,key,value,error=False):
        qmp('qom-set',{'path':path,'property':key,'value':value},error)
    try:
        assert 'QMP' in json.loads(p.stdout.readline());qmp('qmp_capabilities')
        gauge='/machine/fuel-gauge';acc='/machine/accelerometer'
        I2C2=0x30a30000;I2C1=0x30a20000
        assert get(I2C2,0x36,6,2)==85<<8
        prop(gauge,'battery-percent',42)
        assert get(I2C2,0x36,6,2)==42<<8 and get(I2C2,0x36,5,2)==3360
        prop(gauge,'battery-percent',101,True);assert get(I2C2,0x36,6,2)==42<<8
        prop(gauge,'cell-millivolts',3750);assert get(I2C2,0x36,9,2)==48000
        prop(gauge,'temperature-celsius',-5);assert get(I2C2,0x36,8,2)==0xfb00
        assert get(I2C1,0x19,0x28,2)==0x4000
        prop(acc,'gravity-axis','y-')
        assert get(I2C1,0x19,0x28,2)==0
        assert get(I2C1,0x19,0x2a,2)==0xc000
        send(I2C1,0x19,0x25,0x10) # 4g range
        assert get(I2C1,0x19,0x2a,2)==0xe000
        prop(acc,'gravity-axis','z+')
        assert get(I2C1,0x19,0x2c,2)==0x2000
        prop(acc,'gravity-axis','invalid',True)
        # Actual fuel-gauge active-low alert on board GPIO4_9: set the
        # driver threshold/config registers before changing sensor readings.
        send(I2C2,0x36,3,10,90)
        send(I2C2,0x36,0x1d,0x14,0x22)
        send(I2C2,0x36,0xbb,0x80,0)
        assert r(0x30230008)&(1<<9)
        prop(gauge,'battery-percent',8)
        assert get(I2C2,0x36,0,2)&0x480==0x480
        assert not r(0x30230008)&(1<<9)
        send(I2C2,0x36,0,0,0);assert r(0x30230008)&(1<<9)
        prop(gauge,'battery-percent',95)
        assert get(I2C2,0x36,0,2)&0x4080==0x4080
        send(I2C2,0x36,0,0,0)
        print('PASS: actual stock-I2C gauge SOC, capacity, voltage, signed temperature and accelerometer axis/range changes; native gauge alert GPIO and clears')

    finally:
        qmp('quit');p.wait(timeout=30)
