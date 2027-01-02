#!/usr/bin/env python3
"""Native RM2 evdev qualification; all input travels through QEMU model IRQ/I2C.

Invoke against the locally prepared disposable firmware snapshot, no real
input device or guest event injection. Source-only qualification fixture.
"""
import argparse
import base64
import hashlib
import json
import re
import struct
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tabletvm import TabletVM

EV_SYN=0; EV_KEY=1; EV_ABS=3; SYN_REPORT=0
ABS_PRESSURE=0x18; ABS_TILT_X=0x1a; ABS_TILT_Y=0x1b
BTN_TOOL_PEN=0x140; BTN_TOOL_RUBBER=0x141; BTN_TOUCH=0x14a
ABS_MT_SLOT=0x2f; ABS_MT_TRACKING_ID=0x39; ABS_MT_X=0x35; ABS_MT_Y=0x36


def parse_evdev(raw):
    # ARMv7 guest uses Linux's 32-bit input_event ABI (16 bytes), not host ABI.
    if len(raw)%16:raise ValueError('incomplete ARMv7 evdev event')
    events=list(struct.iter_unpack('<IIHHi',raw))
    if not events or any(usec>=1000000 or kind>0x1f for _,usec,kind,_,_ in events):
        raise ValueError('invalid ARMv7 evdev payload')
    if not any(k==EV_SYN and c==SYN_REPORT for _,_,k,c,v in events):raise ValueError('missing native SYN_REPORT')
    return [(kind,code,value) for _,_,kind,code,value in events]


def touch_frames(events):
    slot=0;active={};coords={};frames=[]
    for kind,code,value in events:
        if kind==EV_ABS:
            if code==ABS_MT_SLOT:slot=value
            elif code==ABS_MT_TRACKING_ID:
                if value<0:active.pop(slot,None)
                else:active[slot]=value
            elif code in (ABS_MT_X,ABS_MT_Y):
                coords.setdefault(slot,{})[str(code)]=value
        if kind==EV_SYN and code==SYN_REPORT:
            frames.append({'active':dict(active),'coords':{k:dict(v) for k,v in coords.items() if k in active}})
    return frames


def check_touch(events):
    frames=touch_frames(events)
    assert frames,'missing native touch frame'
    pair=next((i for i,f in enumerate(frames) if len(f['active'])==2),None)
    assert pair is not None,'never saw two simultaneous tracking IDs'
    ids=frames[pair]['active'];assert set(ids)=={0,1} and len(set(ids.values()))==2
    assert set(frames[pair]['coords'])==set(ids)
    assert all({str(ABS_MT_X),str(ABS_MT_Y)}<=f.keys() for f in frames[pair]['coords'].values())
    single=next((i for i,f in enumerate(frames[pair+1:],pair+1) if len(f['active'])==1),None)
    assert single is not None,'no single contact retained after first release'
    retained=frames[single]['active'];assert set(retained)=={1} and ids[1]==retained[1]
    stable=[f for f in frames[pair:single] if f['active']==ids]
    assert len(stable)>=2 and any(stable[0]['coords']!=f['coords'] for f in stable[1:]),'both IDs must survive motion'
    assert any(not f['active'] for f in frames[single+1:]),'final release missing'
    assert max(len(f['active']) for f in frames)==2,'invalid extra touch appeared'
    return {'frames':len(frames),'simultaneous_tracking_ids':ids,'retained_tracking_id':retained,'final_release':True}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--repo',type=Path,required=True)
    p.add_argument('--machine',required=True);p.add_argument('--artifacts',type=Path,required=True)
    p.add_argument('--guest-ready-timeout',type=int,default=420)
    p.add_argument('--clock',choices=('host','icount1'),default='icount1');a=p.parse_args()
    with TabletVM(a.machine,repo=a.repo.resolve(),snapshot=True,artifacts=a.artifacts,allow_initial_reboot=True,clock=a.clock) as vm:
        if vm.model!='remarkable-2':raise ValueError('RM2 required')
        vm.wait_guest(a.guest_ready_timeout)
        vm.wait_guest_command('systemctl is-active xochitl',contains='active',timeout=180)
        # Input qualification is not a suspend test. Prevent actual stock
        # slumber inside this explicitly disposable snapshot only.
        vm.guest_run('systemctl stop remarkable-enable-slumber.timer remarkable-enable-slumber.service 2>/dev/null || true; if test -w /sys/power/autosleep; then echo off > /sys/power/autosleep; fi',timeout=30)
        def checked(cmd,timeout=90):
            got=vm.guest_run(cmd,timeout=timeout)
            if got['returncode']:raise RuntimeError(got)
            return got['stdout']
        identities=checked('for d in /sys/class/input/event*; do echo "${d##*/} $(cat "$d/device/name")"; done')
        def device(name):
            entries=[line.split(' ',1)[0] for line in identities.splitlines() if line.endswith(' '+name)]
            if len(entries)!=1 or not re.fullmatch(r'event[0-9]+',entries[0]):raise RuntimeError('missing exact native device '+name)
            return '/dev/input/'+entries[0]
        pen=device('Wacom I2C Digitizer');touch=device('pt_mt')
        def capture(path,base):
            pid=checked(f'rm -f /tmp/dot-{base}.raw; cat {path} > /tmp/dot-{base}.raw 2>/dev/null & echo $!').strip()
            if not pid.isdigit():raise ValueError('capture PID missing')
            time.sleep(.3);return int(pid)
        def finish(pid,base):
            checked(f'kill {pid} 2>/dev/null || true');time.sleep(.25)
            checked(f'test -s /tmp/dot-{base}.raw')
            expected=checked(f'sha256sum /tmp/dot-{base}.raw').split()[0]
            out=checked(f'if command -v base64 >/dev/null; then base64 /tmp/dot-{base}.raw; else openssl base64 -A -in /tmp/dot-{base}.raw; fi')
            raw=base64.b64decode(''.join(out.split()),validate=True)
            if hashlib.sha256(raw).hexdigest()!=expected:raise RuntimeError('native evdev capture transfer checksum mismatch')
            (vm.artifacts/f'{base}.raw').write_bytes(raw)
            return parse_evdev(raw)
        def rejected(fn):
            try:fn()
            except (RuntimeError,ValueError):return
            raise AssertionError('invalid host control accepted')
        vm.key('p');pid=capture(pen,'pen')
        rejected(lambda:vm.request('qom-set',{'path':'/machine/digitizer','property':'pen-pressure','value':4096}))
        rejected(lambda:vm.request('qom-set',{'path':'/machine/digitizer','property':'pen-tilt-x','value':9001}))
        assert vm.request('qom-get',{'path':'/machine/digitizer','property':'pen-pressure'})==3072
        assert vm.request('qom-get',{'path':'/machine/digitizer','property':'pen-tilt-x'})==0
        vm.set_pen(1234,1200,-2300,False)
        vm.input(vm._absolute(400,600)+[vm._btn(True)]);time.sleep(.5)
        rejected(lambda:vm.request('qom-set',{'path':'/machine/digitizer','property':'pen-inverted','value':True}))
        vm.set_pen(3210,-3400,4500,False)
        vm.input(vm._absolute(480,700));time.sleep(.5)
        vm.input([vm._btn(False)]);time.sleep(.4)
        vm.set_pen(2080,0,0,True);vm.input(vm._absolute(500,750)+[vm._btn(True)]);time.sleep(.5)
        vm.input([vm._btn(False)]);time.sleep(.4);vm.key('t');time.sleep(.5)
        pe=finish(pid,'pen')
        # Exact vendor DT flips raw signed tilt axes before reporting to Linux.
        for v in (1234,3210,2080,0):assert (EV_ABS,ABS_PRESSURE,v) in pe,(v,pe)
        for pair in ((ABS_TILT_X,-1200),(ABS_TILT_Y,2300),(ABS_TILT_X,3400),(ABS_TILT_Y,-4500)):
            assert (EV_ABS,*pair) in pe,pair
        for marker in ((BTN_TOOL_PEN,1),(BTN_TOOL_PEN,0),(BTN_TOOL_RUBBER,1),(BTN_TOOL_RUBBER,0),(BTN_TOUCH,1),(BTN_TOUCH,0)):
            assert (EV_KEY,*marker) in pe,marker
        pid=capture(touch,'touch')
        # Incomplete begin and bad slot cannot emit a phantom contact.
        vm.input([{'type':'mtt','data':{'slot':4,'tracking-id':5,'type':'begin','axis':'x','value':0}}]);time.sleep(.2)
        vm.input([{'type':'mtt','data':{'slot':4,'tracking-id':-1,'type':'cancel','axis':'x','value':0}}]);time.sleep(.2)
        rejected(lambda:vm.multitouch('begin',[(10,20,20)]))
        vm.multitouch('begin',[(0,300,400),(1,1000,1100)]);time.sleep(.5)
        vm.multitouch('update',[(0,350,450),(1,950,1050)]);time.sleep(.5)
        vm.multitouch('end',[(0,350,450)]);time.sleep(.5)
        vm.multitouch('update',[(1,900,1000)]);time.sleep(.5)
        vm.multitouch('end',[(1,900,1000)]);time.sleep(.5)
        te=finish(pid,'touch');result={'pen':{'events':len(pe),'pressure':[1234,3210,2080],
                         'stock_tilt':[[-1200,2300],[3400,-4500]],'eraser_and_release':True,'invalid_controls_rejected':True},
                         'touch':check_touch(te)}
        (vm.artifacts/'native-input.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))

if __name__=='__main__':main()
