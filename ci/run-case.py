#!/usr/bin/env python3
"""Run a declarative stock-guest scenario. All I/O comes from QMP/UART.
Outputs JSON, JUnit, actual raw panel captures and guest logs for CI.
"""
import argparse, base64, hashlib, json, os, re, struct, sys, time, traceback, xml.etree.ElementTree as ET
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tabletvm import TabletVM


def roi_stats(path,rect):
    with path.open('rb') as f:
        if f.readline().strip()!=b'P6': raise AssertionError('not raw PPM')
        width,height=map(int,f.readline().split())
        if f.readline().strip()!=b'255':raise AssertionError('unexpected PPM format')
        data=f.read()
    x,y,w,h=rect
    assert 0<=x<x+w<=width and 0<=y<y+h<=height
    assert len(data)==width*height*3
    histogram=[0]*256
    for row in range(y,y+h):
        for v in data[3*(row*width+x):3*(row*width+x+w):3]:histogram[v]+=1
    return {'pixels':w*h,'dark_pixels':sum(histogram[:64]),'black_pixels':sum(histogram[:11]),
            'nonwhite_pixels':sum(histogram[:250]),'min':next(i for i,n in enumerate(histogram) if n),
            'mean':sum(i*n for i,n in enumerate(histogram))/(w*h)}


def run_step(vm,step):
    op=step['op']
    if op=='not_applicable':return {'reason':step['reason']}
    if op=='wait_guest':return vm.wait_guest(step.get('timeout',900))
    if op=='wait_serial':
        _, match=vm.wait_serial(step['pattern'],timeout=step.get('timeout',300))
        return {'matched':match.group(0).strip()}
    if op=='wait_trace':
        pattern=re.compile(step['pattern'],re.MULTILINE);end=time.monotonic()+step.get('timeout',300)
        log=vm.artifacts/'qemu-stderr.log'
        while time.monotonic()<end:
            match=pattern.search(log.read_text(errors='replace')) if log.is_file() else None
            if match:return {'matched':match.group(0).strip()}
            time.sleep(1)
        raise TimeoutError('native device trace missing: '+step['pattern'])

    if op=='wait_guest_command':return vm.wait_guest_command(step['command'],contains=step.get('contains'),timeout=step.get('timeout',900),interval=step.get('interval',2))
    if op=='guest':
        result=vm.guest_run(step['command'],step.get('timeout',90))
        assert result['returncode']==step.get('returncode',0),result
        if 'contains' in step: assert step['contains'] in result['stdout'],result
        if 'not_contains' in step: assert step['not_contains'] not in result['stdout'],result
        return result
    if op=='evdev':
        # AArch64 Linux input_event is two 64-bit timeval words, two u16s
        # and one signed 32-bit value. Capture from the stock kernel's
        # actual input character devices, not from the QEMU event sender.
        deadline=time.monotonic()+step.get('timeout',90)
        captures={}
        while time.monotonic()<deadline:
            for kind in ('touch','marker'):
                result=vm.guest_run(f"cp /tmp/dot-input-{kind}.raw /tmp/dot-input-copy.raw && sha256sum /tmp/dot-input-copy.raw && (if command -v base64 >/dev/null; then base64 /tmp/dot-input-copy.raw; else openssl base64 -in /tmp/dot-input-copy.raw; fi)")
                if result['returncode']:continue
                lines=result['stdout'].splitlines()
                if not lines:continue
                digest=re.match(r'^([0-9a-f]{64})\s',lines[0])
                try:data=base64.b64decode(''.join(lines[1:]),validate=True)
                except ValueError:continue
                if not digest or hashlib.sha256(data).hexdigest()!=digest.group(1):continue
                if not data or len(data)%24:continue
                events=[(typ,code,val) for _,_,typ,code,val in struct.iter_unpack('<qqHHi',data)]
                abs_codes={code for typ,code,val in events if typ==3}
                if kind=='touch':
                    good={53,54,57}.issubset(abs_codes) and any(t==3 and c==57 and v<0 for t,c,v in events)
                else:
                    good={0,1,24}.issubset(abs_codes) and any(t==3 and c==24 and v>0 for t,c,v in events) and any(t==1 and c==330 and v==0 for t,c,v in events)
                if good and any(t==0 and c==0 for t,c,v in events):
                    captures[kind]=events
            if len(captures)==2:
                (vm.artifacts/'kernel-input-events.json').write_text(json.dumps(captures,indent=2)+'\n')
                return {kind:len(events) for kind,events in captures.items()}
            time.sleep(2)
        raise TimeoutError(f'Expected stock kernel touch and marker events not captured: {list(captures)}')
    if op=='hall_evdev':
        deadline=time.monotonic()+step.get('timeout',180)
        expected=[(5,0,1),(5,0,0),(5,15,1),(5,15,0)]
        while time.monotonic()<deadline:
            result=vm.guest_run("cp /tmp/dot-hall-events.raw /tmp/dot-hall-copy.raw && sha256sum /tmp/dot-hall-copy.raw && (if command -v base64 >/dev/null; then base64 /tmp/dot-hall-copy.raw; else openssl base64 -in /tmp/dot-hall-copy.raw; fi)")
            lines=result['stdout'].splitlines()
            if result['returncode'] or not lines:continue
            digest=re.match(r'^([0-9a-f]{64})\s',lines[0])
            try:data=base64.b64decode(''.join(lines[1:]),validate=True)
            except ValueError:continue
            if not digest or hashlib.sha256(data).hexdigest()!=digest.group(1) or not data or len(data)%24:continue
            events=[(typ,code,val) for _,_,typ,code,val in struct.iter_unpack('<qqHHi',data)]
            switches=[x for x in events if x[0]==5]
            if switches==expected:
                (vm.artifacts/'hall-kernel-events.json').write_text(json.dumps(events,indent=2)+'\n')
                return {'actual_kernel_switches':switches}
            time.sleep(1)
        raise TimeoutError('stock GPIO-keys did not report expected Hall switch transitions')
    if op=='tap':return vm.tap(step['x'],step['y'],step.get('hold',.3))
    if op=='key':return vm.key(step['code'],step.get('hold',200))
    if op=='stroke' or op=='drag':return vm.drag(step['points'],pen=op=='stroke',interval=step.get('interval',.08))
    if op=='pen':return vm.set_pen(**{k:step[k] for k in ('pressure','tilt_x','tilt_y','eraser') if k in step})
    if op=='touch':return vm.multitouch(step['kind'],step['contacts'])
    if op=='sleep':time.sleep(step['seconds']);return None
    if op=='status':return vm.status()
    if op=='qom':return vm.request('qom-get',{'path':step['path'],'property':step['property']})
    if op=='wait_qom':
        deadline=time.monotonic()+step.get('timeout',120)
        while time.monotonic()<deadline:
            value=vm.request('qom-get',{'path':step['path'],'property':step['property']})
            if ('equals' in step and value==step['equals']) or ('at_least' in step and isinstance(value,(int,float)) and value>=step['at_least']):
                return value
            time.sleep(2)
        raise TimeoutError(f"QOM property {step['property']} did not reach {step.get('equals',step.get('at_least'))}: {value}")
    if op=='qom_set':return vm.request('qom-set',{'path':step['path'],'property':step['property'],'value':step['value']})
    if op=='trace':
        coords=';'.join(f'{x},{y}' for x,y in step['points'])
        vm.request('qom-set',{'path':'/machine/panel','property':'trace-pixels','value':coords})
        return {'points':step['points']}
    if op=='trace_dump':
        result=json.loads(vm.request('qom-get',{'path':'/machine/panel','property':'trace-codes'}))
        f=(vm.artifacts/step['file']).resolve()
        if not f.is_relative_to(vm.artifacts):raise ValueError('invalid trace path')
        f.write_text(json.dumps(result)+'\n')
        return {'file':str(f),'frames':result['frames'],'points':len(result['samples'])}
    if op=='screen':return str(vm.screenshot(step['file']))
    if op=='wait_screen':
        deadline=time.monotonic()+step.get('timeout',120)
        count=0
        while time.monotonic()<deadline:
            path=vm.screenshot(step['file']);stats=roi_stats(path,step['rect'])
            ok=all(stats[k]>=v for k,v in step.get('min',{}).items()) and all(stats[k]<=v for k,v in step.get('max',{}).items())
            if 'screen_min' in step:
                full=roi_stats(path,[0,0,vm.width,vm.height]);ok=ok and all(full[k]>=v for k,v in step['screen_min'].items())
                stats['screen']=full
            count=count+1 if ok else 0
            if count>=step.get('stable_samples',1):return stats
            time.sleep(step.get('interval',2))
        raise TimeoutError(f'panel ROI condition not met: {step["rect"]}, {stats}')
    if op=='suspend':return vm.suspend_resume(step['mode'],step['wake'],step.get('timeout',300))
    if op=='slumber':return vm.stock_slumber_resume(step.get('timeout',600))
    if op=='rpmb':return vm.stock_rpmb(step.get('timeout',600))
    if op=='poweroff':return vm.shutdown(step.get('timeout',120))
    raise ValueError('unknown op '+op)


def load_scenarios(paths,grouped=False):
    specs=[json.loads(p.read_text()) for p in paths]
    if len(specs)==1 and not grouped:return specs[0]
    if not grouped:raise ValueError('multiple scenarios require --independent-groups')
    steps=[{'op':'wait_guest','timeout':1500}]
    seen=set()
    for path,spec in zip(paths,specs):
        group=path.stem
        if group in seen:raise ValueError('duplicate scenario group: '+group)
        seen.add(group)
        for i,step in enumerate(spec['steps']):
            if step['op'] in ('wait_guest','poweroff'):continue
            steps.append({**step,'group':group,'name':group+'/'+step.get('name',f'{i:02d}-{step["op"]}')})
    steps.append({'op':'poweroff','timeout':240})
    return {'name':'Independent native scenario groups','steps':steps}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--scenario',required=True,type=Path,action='append')
    parser.add_argument('--independent-groups',action='store_true',help='run independent scenario groups in one disposable VM; failures remain failures, dependent steps skip')
    parser.add_argument('--machine',required=True,help='existing synthetic fixture or new name with --fresh')
    parser.add_argument('--firmware', help='exact version previously prepared by firmware-matrix.py')
    parser.add_argument('--fresh',action='store_true',help='create an empty independent overlay; never deletes existing machine')
    parser.add_argument('--artifacts',type=Path,required=True)
    parser.add_argument('--clock',choices=('icount1','icount2','icount3','icount4','host','auto'),default='icount2')
    parser.add_argument('--usb',action='store_true')
    parser.add_argument('--pcba-revision',choices=('E','F'),help='explicit modeled physical board revision')
    parser.add_argument('--allow-initial-reboot',action='store_true',help='allow at most one stock bootloader partition-selection reboot before guest readiness')
    parser.add_argument('--snapshot',action='store_true',help='discard overlay writes after test')
    parser.add_argument('--caam-trace',action='store_true',help='synthetic VM CAAM opcode and status trace')
    parser.add_argument('--charger-trace',action='store_true',help='synthetic VM charger register and ADC trace')
    parser.add_argument('--wifi-probe',action='store_true')
    parser.add_argument('--wifi-control',action='store_true',help='experimental modeled NXP command transport, not RF')
    parser.add_argument('--wifi-station',action='store_true',help='virtual station control model')
    parser.add_argument('--wifi-ap',action='store_true',help='experimental isolated open virtual Wi-Fi AP and restricted QEMU NIC')
    parser.add_argument('--wifi-trace',action='store_true',help='synthetic Wi-Fi command header and result traces')
    parser.add_argument('--power-trace',action='store_true',help='actual modeled GPC register, external IRQ and core sleep/wake traces')
    parser.add_argument('--panel-firmware',type=Path,help='original locally imported Cumulus FPGA fixture')
    parser.add_argument('--bt-firmware',type=Path,help='original locally imported IW612 UART firmware fixture')
    parser.add_argument('--elan-update',type=Path,help='actual local vendor digitizer firmware for verified update transport')
    parser.add_argument('--nfc-update',type=Path,help='actual local vendor CTN730 firmware for verified I2C update transport')
    parser.add_argument('--wifi-firmware',type=Path,help='local imported firmware bytes for transfer verification, never bundled')
    parser.add_argument('--timeout',type=int,default=2400)
    a=parser.parse_args()
    if a.independent_groups and not a.snapshot:parser.error('independent-group tests require --snapshot')
    spec=load_scenarios(a.scenario,a.independent_groups)
    out=a.artifacts.resolve();out.mkdir(parents=True,exist_ok=True)
    if not out.is_relative_to(ROOT):raise ValueError('artifacts must be under lab root')
    if a.fresh:
        if (ROOT/'repo'/'machines'/a.machine).exists():raise RuntimeError('machine exists; use a unique name')
        import subprocess
        create=['./eink','create',a.machine,'--model','remarkable-paper-pro']
        if a.firmware: create += ['--firmware',a.firmware]
        subprocess.run(create,cwd=ROOT/'repo',check=True)
    if a.firmware:
        manifest=json.loads((ROOT/'repo'/'machines'/a.machine/'machine.json').read_text())
        if manifest.get('firmware_version')!=a.firmware: raise ValueError('fixture firmware version mismatch')
    if a.firmware:
        marker=ROOT/'repo'/'firmware'/'versions'/'remarkable-paper-pro'/a.firmware/'ci-vendor.json'
        vendor=json.loads(marker.read_text())
        expected=vendor['xochitl_sha256']
        if a.pcba_revision is None:a.pcba_revision=vendor.get('pcba_revision')
        if vendor.get('fit_configurations') and a.pcba_revision.lower() not in vendor['fit_configurations']:raise ValueError('requested board revision not supported by vendor FIT')
        # Older stock bootloader selects A/B and resets once. Reject further
        # resets and any reset after root shell readiness.
        a.allow_initial_reboot=True
        # Verify real executable and OS release inside the booted VM before any UI test.
        identity={'op':'guest','name':'verify-stock-xochitl','timeout':600,'command':f"printf '%s  /usr/bin/xochitl\\n' {expected} | sha256sum -c - && grep -Fx 'IMG_VERSION=\"{a.firmware}\"' /usr/lib/os-release"}
        wait=next((i for i,x in enumerate(spec['steps']) if x['op']=='wait_guest'),None)
        if wait is None: raise ValueError('versioned firmware scenario needs wait_guest')
        spec['steps'].insert(wait+1,identity)
    suite=ET.Element('testsuite',name=spec.get('name',a.scenario[0].stem));results=[];failed=False;failed_groups=set()
    def write_progress(state):
        suite.set('tests',str(len(results)))
        suite.set('failures',str(sum(not r['passed'] for r in results)))
        suite.set('skipped',str(sum(bool(r.get('skipped')) for r in results)))
        for name,body in (
            ('results.json',json.dumps(results,indent=2)+'\n'),
            ('run-status.json',json.dumps({'state':state,'completed_steps':len(results),'expected_steps':len(spec['steps'])})+'\n'),
        ):
            tmp=out/(name+'.tmp');tmp.write_text(body);tmp.replace(out/name)
        tmp=out/'junit.xml.tmp'
        ET.ElementTree(suite).write(tmp,encoding='utf-8',xml_declaration=True)
        tmp.replace(out/'junit.xml')
    write_progress('in_progress')
    try:
        with TabletVM(a.machine,clock=a.clock,usb=a.usb,wifi_probe=a.wifi_probe,wifi_firmware=a.wifi_firmware,wifi_control=a.wifi_control,wifi_station=a.wifi_station,wifi_ap=a.wifi_ap,bt_firmware=a.bt_firmware,panel_firmware=a.panel_firmware,elan_update=a.elan_update,nfc_update=a.nfc_update,timeout=a.timeout,artifacts=out,snapshot=a.snapshot,allow_initial_reboot=a.allow_initial_reboot,pcba_revision=a.pcba_revision,caam_trace=a.caam_trace,charger_trace=a.charger_trace,wifi_trace=a.wifi_trace,power_trace=a.power_trace) as vm:
            for i,step in enumerate(spec['steps']):
                name=step.get('name',f'{i:02d}-{step["op"]}'); start=time.monotonic()
                test=ET.SubElement(suite,'testcase',name=name)
                record={'name':name,'op':step['op']}
                group=step.get('group')
                if a.independent_groups and group in failed_groups and not step.get('always'):
                    record.update(passed=True,skipped=True,seconds=0,reason='previous required step in group failed')
                    ET.SubElement(test,'skipped',message=record['reason'])
                    results.append(record);write_progress('in_progress');print(json.dumps(record),flush=True)
                    continue
                step_failed=False
                try:
                    record['result']=run_step(vm,step);record['passed']=True
                    if step['op']=='not_applicable':
                        record['skipped']=True;ET.SubElement(test,'skipped',message=step['reason'])
                    if 'equals' in step:assert record['result']==step['equals'],record
                    if 'at_least' in step:assert isinstance(record['result'],(int,float)) and record['result']>=step['at_least'],record
                except Exception as e:
                    record['passed']=False;record['error']=str(e);failed=True;step_failed=True
                    if group:failed_groups.add(group)
                    ET.SubElement(test,'failure',message=str(e)).text=traceback.format_exc()
                    if vm.p.poll() is None:
                        try:vm.screenshot(f'failure-{i:03d}.ppm' if a.independent_groups else 'failure.ppm')
                        except Exception:pass
                record['seconds']=round(time.monotonic()-start,3);test.set('time',str(record['seconds']))
                results.append(record); write_progress('in_progress'); print(json.dumps(record),flush=True)
                if step_failed and (not a.independent_groups or not group or vm.p.poll() is not None):break
    except Exception as e:
        failed=True;results.append({'name':'vm-lifecycle','passed':False,'error':str(e)})
        ET.SubElement(ET.SubElement(suite,'testcase',name='vm-lifecycle'),'failure',message=str(e)).text=traceback.format_exc()
    write_progress('failed' if failed else 'complete')
    return int(failed)

if __name__=='__main__':raise SystemExit(main())
