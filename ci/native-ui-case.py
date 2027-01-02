#!/usr/bin/env python3
"""Live native QML smoke on a synthetic Paper Pro fixture, not a real tablet.
Uses actual Qt discovery and QMP touch; no screenshot-based navigation.
"""
import argparse,base64,gzip,hashlib,json,re,struct,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'ui-inspector')]
from tabletvm import TabletVM, MODELS
from controller import UIController
from actions import run_actions
from interactive import Interactive
from uart_client import UartClient,BASE64_FUNCTIONS

DROPIN='/run/systemd/system/xochitl.service.d/zz-ui-inspector.conf'
HELPER='/tmp/dot-ui-inspector-enable.so'
B64='/tmp/dot-ui-inspector-enable.b64'
QUERY_HELPER='/tmp/dot-qt-wire-query.so'
QUERY_MARKER='/tmp/dot-qt-wire-query-ready'
QUERY_OUTPUT='/tmp/dot-qt-wire-xochitl.txt'


def checked(vm,cmd,timeout=120):
    r=vm.guest_run(cmd,timeout)
    if r['returncode']!=0:raise ValueError(f'guest operation failed: {cmd}: {r["stdout"]}')
    return r['stdout']


def helper_abi(model,raw):
    expected = {'remarkable-paper-pro': (2,183,'/lib/ld-linux-aarch64.so.1'),
                'remarkable-2': (1,40,'/lib/ld-linux-armhf.so.3'),
                'remarkable-1': (1,40,'/lib/ld-linux-armhf.so.3')}[model]
    if (len(raw)<52 or raw[:4]!=b'\x7fELF' or raw[4]!=expected[0]
            or raw[5]!=1 or struct.unpack_from('<H',raw,18)[0]!=expected[1]
            or struct.unpack_from('<H',raw,16)[0]!=3):
        raise ValueError('debug helper is not a matching shared ELF object')
    return expected[2]


def enable_synthetic(vm,helper,query_helper=None):
    execstart=checked(vm,'systemctl show -p ExecStart --value xochitl')
    if 'argv[]=/usr/bin/xochitl --system ;' not in execstart:
        raise ValueError('unfamiliar stock Xochitl launch arguments; refuse runtime override')
    raw=helper.read_bytes()
    loader=helper_abi(vm.model,raw)
    expected=hashlib.sha256(raw).hexdigest()
    compress=vm.guest_run('command -v gzip')['returncode']==0
    data=base64.b64encode(gzip.compress(raw,mtime=0) if compress else raw).decode('ascii')
    for i in range(0,len(data),500):
        checked(vm,f"umask 077; printf '%s' '{data[i:i+500]}' {'>' if i==0 else '>>'} {B64}")
    decode=f"dot_b64d < {B64}"+(" | gzip -dc" if compress else "")
    checked(vm,"umask 077; "+BASE64_FUNCTIONS+f"{decode} > {HELPER}; printf '%s  %s\\n' {expected} {HELPER} | sha256sum -c -")
    preload=HELPER;query_env=''
    if query_helper is not None:
        if vm.model!='remarkable-2':raise ValueError('Qt query restricted to exact ARMhf stock fixture')
        qr=query_helper.read_bytes();helper_abi(vm.model,qr)
        if len(qr)>32768 or struct.unpack_from('<I',qr,36)[0]!=0x05000400:raise ValueError('invalid Qt query ELF flags')
        checked(vm,f'test ! -e {QUERY_HELPER} && test ! -e {QUERY_MARKER} && test ! -e {QUERY_OUTPUT}')
        qdata=base64.b64encode(gzip.compress(qr,mtime=0) if compress else qr).decode('ascii')
        for i in range(0,len(qdata),500):
            checked(vm,f"umask 077; printf '%s' '{qdata[i:i+500]}' {'>' if i==0 else '>>'} {QUERY_HELPER}.b64")
        qdecode=f"dot_b64d < {QUERY_HELPER}.b64"+(" | gzip -dc" if compress else "")
        checked(vm,"umask 077; "+BASE64_FUNCTIONS+f"{qdecode} > {QUERY_HELPER}; printf '%s  %s\\n' {hashlib.sha256(qr).hexdigest()} {QUERY_HELPER} | sha256sum -c -")
        preload=HELPER+':'+QUERY_HELPER
        query_env='Environment=DOT_QT_WIRE_ROLE=xochitl\\n'
    # Verify the same helper ABI used by the successful manual stock guest.
    # Stop a fully initialized editor before its optional debugger restart.
    checked(vm,'systemctl stop xochitl',timeout=240)
    checked(vm,f"mkdir -p /run/systemd/system/xochitl.service.d; printf '[Service]\\n{query_env}ExecStart=\\nExecStart={loader} --preload {preload} /usr/bin/xochitl --system -qmljsdebugger=port:3768,host:127.0.0.1,services:QmlDebugger,QmlInspector\\n' > {DROPIN}; systemctl daemon-reload; systemctl start --no-block xochitl")
    vm.wait_guest_command("grep -q '0100007F:0EB8 .* 0A' /proc/net/tcp",timeout=900)
    # Refuse a listener outside localhost, even if the stock runtime changed.
    checked(vm,"awk '$2 ~ /:0EB8$/ && $4 == \"0A\" && $2 != \"0100007F:0EB8\" {bad=1} END {exit bad}' /proc/net/tcp /proc/net/tcp6")


def cleanup(vm):
    checked(vm,f'rm -f {DROPIN} {HELPER} {B64} {QUERY_HELPER} {QUERY_HELPER}.b64 {QUERY_MARKER} {QUERY_OUTPUT}; systemctl daemon-reload; sync')


def wait_stock_panel(vm, timeout=900, min_uptime=0):
    # This is only a startup gate, not a semantic pass. Require visible dark
    # ink against a bright background in two consecutive frames, and do not
    # restart on the early black framebuffer. The real Qt test follows.
    sys.path.insert(0,str(ROOT/'ci'))
    import importlib.util
    spec=importlib.util.spec_from_file_location('case',ROOT/'ci'/'run-case.py');case=importlib.util.module_from_spec(spec);spec.loader.exec_module(case)
    if min_uptime:
        # Some historical initial UX has a full-screen tutorial instead of
        # a bare library. Wait for the guest's virtual uptime and a real
        # nonblank scanout, not for a hardcoded location on that tutorial.
        vm.wait_guest_command(f"awk '{{exit !($1>={min_uptime})}}' /proc/uptime",timeout=1500)
        case.run_step(vm,{'op':'wait_screen','file':'stock-readiness.ppm','rect':[0,0,vm.width,vm.height],'min':{'dark_pixels':300,'mean':180},'stable_samples':3,'interval':5,'timeout':timeout})
    else:
        case.run_step(vm,{'op':'wait_screen','file':'stock-readiness.ppm','rect':[20,145,170,65],'min':{'dark_pixels':300,'mean':130},'max':{'dark_pixels':7182},'screen_min':{'mean':180},'stable_samples':3,'interval':5,'timeout':timeout})


def panel_quiet(samples,min_guest_seconds=4.0,min_host_seconds=4.0):
    """Accept only unchanged panel drive counts AND exact image bytes.

    Guest time must advance, so a paused VM or captured partial update cannot
    pass merely because several host screenshots happen to match.
    """
    if len(samples)<3:return False
    recent=samples[-1]
    start=len(samples)-1
    while start and all(samples[start-1][key]==recent[key] for key in ('active_frames','sha256')):
        start-=1
    first=samples[start]
    return (len(samples)-start>=3 and
            recent['guest_uptime']-first['guest_uptime']>=min_guest_seconds and
            recent['host_elapsed']-first['host_elapsed']>=min_host_seconds)


def stable_panel(vm,name,timeout=120):
    """RM2 observed LCDIF activity and exact unmodified panel scanout."""
    start=time.monotonic();samples=[];out=vm.artifacts
    while time.monotonic()-start<timeout:
        uptime=float(checked(vm,'cat /proc/uptime').split()[0])
        frames=vm.request('qom-get',{'path':'/machine/panel','property':'frames'})
        active_before=vm.request('qom-get',{'path':'/machine/panel','property':'active-frames'})
        raw=vm.screenshot(name).read_bytes()
        active=vm.request('qom-get',{'path':'/machine/panel','property':'active-frames'})
        if active==active_before:
            samples.append({'guest_uptime':uptime,'host_elapsed':time.monotonic()-start,
                            'frames':frames,'active_frames':active,
                            'sha256':hashlib.sha256(raw).hexdigest()})
        else:
            samples=[] # physical-model drive changed during screendump
        (out/(name+'.stability.json')).write_text(json.dumps(samples,indent=2)+'\n')
        if panel_quiet(samples):return out/name
        time.sleep(2)
    raise TimeoutError('RM2 panel waveform did not settle')


def wait_ui(ctl,predicate,timeout=900,diagnostic=None):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        try:
            result=ctl.snapshot()
            if diagnostic:diagnostic.write_text(json.dumps(result,indent=2)+"\n")
            if predicate(result):return result
        except (RuntimeError,ValueError,TimeoutError,StopIteration):pass
        time.sleep(2)
    raise TimeoutError('native UI state not reached')


def related_icon(snapshot,label):
    """Find one native icon control in the closest ancestor of a named tooltip.

    This is a scenario-specific user intent, not a page map or a coordinate.
    Ambiguity is a failure; no guessed clicks.
    """
    labels=[n for n in snapshot['nodes'] if n['role']=='label' and n['label']==label]
    if len(labels)!=1:raise ValueError('tooltip label not unique')
    parts=labels[0]['path'].split('.')
    for depth in range(len(parts)-1,0,-1):
        parent='.'.join(parts[:depth])+'.'
        controls=[n for n in snapshot['nodes'] if n['path'].startswith(parent)
                  and n['role']=='control' and n['enabled'] and 'IconButton' in n['type']]
        if controls:
            if len(controls)!=1:raise ValueError('ambiguous tooltip control')
            return controls[0]
    raise ValueError('no associated native icon button')


def empty_add_actions(snapshot,selectors):
    """Select a uniquely identified row of native unlabeled fixture actions.

    Some stock QML versions expose toolbar actions as plain QQuickMouseArea
    and other versions use generated QML subclasses. The latter must not be
    assumed. Only accept an unambiguous count of actions sharing a row and
    dimensions; broad prefixes must not include unrelated header controls.
    These selectors are only for the synthetic empty-home smoke test.
    """
    if not selectors or not any(n['label']=='My files' and n['role']=='control' for n in snapshot['nodes']):return []
    selected={}
    for selector in selectors:
        prefix,count,index=selector.split(':')
        if not prefix or not count.isdigit() or not index.isdigit():raise ValueError('invalid explicit fixture selector')
        count,index=int(count),int(index)
        if count<2 or index>=count:raise ValueError('invalid fixture action index or count')
        rows={}
        for n in snapshot['nodes']:
            if n['role']=='control' and not n['label'] and n['type'].startswith(prefix):
                x,y,w,h=n['bounds']
                if w>0 and h>0:rows.setdefault((y,w,h),[]).append(n)
        for row in rows.values():
            if len(row)!=count or not all(n['enabled'] for n in row):continue
            row.sort(key=lambda n:n['bounds'][0])
            xs=[n['bounds'][0] for n in row]
            if len(set(xs))!=count:continue
            if count>2 and len({b-a for a,b in zip(xs,xs[1:])})!=1:continue
            selected[row[index]['id']]=row[index]
    return list(selected.values()) if len(selected)==1 else []


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--machine',required=True)
    p.add_argument('--model',choices=MODELS,default='remarkable-paper-pro')
    p.add_argument('--firmware',help='exact previously imported version')
    p.add_argument('--elan-update',type=Path,help='verified vendor image for the optional digitizer transport')
    p.add_argument('--nfc-update',type=Path,help='verified vendor image for the optional NFC controller transport')
    p.add_argument('--guest-ready-timeout',type=int,default=1500,help='bounded serial login startup gate in host seconds')
    p.add_argument('--clock',choices=['icount1','icount2','icount3','icount4','host','auto'],default=None)
    p.add_argument('--minimum-uptime',type=int,default=0,help='alternative readiness gate for historical first-run/tutorial UI')
    p.add_argument('--dismiss-label',help='explicit synthetic test: dismiss one first-run control by native label')
    p.add_argument('--dismiss-tooltip',action='append',default=[],help='explicit synthetic test: dismiss a named tooltip via one associated native icon control')
    p.add_argument('--interactive',action='store_true',help='native JSON-lines commands on stdin/stdout after stock startup')
    p.add_argument('--empty-add-selector',action='append',default=[],help='explicit synthetic fixture action type prefix:expected sibling count:zero-based index; not a generic UI mapping')
    p.add_argument('--actions',type=Path,help='execute a generic JSON list of native UI actions instead of the default smoke')
    p.add_argument('--trace-reopen',action='store_true',help='draw one native test stroke, close/reopen via native controls and record static display drive history')
    p.add_argument('--assert-rm2-blank-canvas',action='store_true',help='synthetic RM2 3.27.1 first-run Quick sheet visual assertion, no screenshot transformation')
    p.add_argument('--settle-rm2-actions',action='store_true',help='diagnostic: verify source panel quiescence before and after each first-run menu action')
    p.add_argument('--trace-rm2-onboarding',action='store_true',help='diagnostic: sample actual source-driver voltage lanes over a stock editor transition')
    p.add_argument('--verify-ink-reopen',action='store_true',help='draw native test ink, close and reopen, verify persisted native bytes')
    p.add_argument('--home-only',action='store_true',help='verify native home controls and capture them without asserting editor navigation')
    p.add_argument('--panel-firmware',type=Path,help='exact vendor Cumulus FPGA bitstream')
    p.add_argument('--wifi-firmware',type=Path,help='exact original NXP WLAN firmware; isolated station, no RF')
    p.add_argument('--bt-firmware',type=Path,help='exact original NXP UART Bluetooth firmware')
    p.add_argument('--fresh',action='store_true')
    p.add_argument('--artifacts',type=Path,required=True)
    p.add_argument('--repo',type=Path,default=ROOT/'repo')
    a=p.parse_args()
    a.repo=a.repo.resolve()
    if (a.trace_rm2_onboarding or a.settle_rm2_actions or a.assert_rm2_blank_canvas) and a.model!='remarkable-2':p.error('RM2-specific source lane trace')
    if a.assert_rm2_blank_canvas and a.firmware!='3.27.1.0':p.error('visual assertion currently qualified for exact 3.27.1.0')
    if not 30<=a.guest_ready_timeout<=1500:p.error('guest-ready timeout must be 30–1500 seconds')
    if a.trace_reopen and a.model!='remarkable-paper-pro':p.error('waveform trace is Paper Pro specific')
    if a.verify_ink_reopen and a.trace_reopen:p.error('choose one reopen test mode')
    out=a.artifacts.resolve();out.mkdir(parents=True,exist_ok=True)
    helper=ROOT/'ui-inspector'/('enable-qml-armv7.so' if a.model=='remarkable-2' else 'enable-qml.so')
    if not helper.is_file():p.error('build the optional native debug helper first')
    if a.fresh:
        if (a.repo/'machines'/a.machine).exists():
            p.error('fixture already exists; use a unique name')
        args=['./eink','create',a.machine,'--model',a.model]
        if a.firmware:args += ['--firmware',a.firmware]
        subprocess.run(args,cwd=a.repo,check=True)
    vendor=None
    manifest=json.loads((a.repo/'machines'/a.machine/'machine.json').read_text())
    if manifest.get('model')!=a.model:p.error('fixture model mismatch')
    if a.firmware:
        if manifest.get('firmware_version')!=a.firmware:
            p.error('fixture firmware version mismatch')
        marker=a.repo/'firmware'/'versions'/a.model/a.firmware/'ci-vendor.json'
        vendor=json.loads(marker.read_text())
    with TabletVM(a.machine,repo=a.repo,artifacts=out,timeout=2700,snapshot=True,
                  clock=a.clock,elan_update=a.elan_update,nfc_update=a.nfc_update,panel_firmware=a.panel_firmware,
                  wifi_probe=bool(a.wifi_firmware),wifi_control=bool(a.wifi_firmware),wifi_station=bool(a.wifi_firmware),wifi_firmware=a.wifi_firmware,bt_firmware=a.bt_firmware,
                  allow_initial_reboot=bool(vendor),
                  pcba_revision=vendor.get('pcba_revision') if vendor else None) as vm:
        try:
            vm.wait_guest(a.guest_ready_timeout)
        except TimeoutError:
            (out/'boot-timeout-qmp.json').write_text(json.dumps(vm.request('query-status'),indent=2)+'\n')
            raise
        if vendor:
            checked(vm,f"printf '%s  /usr/bin/xochitl\\n' {vendor['xochitl_sha256']} | sha256sum -c - && grep -Fx 'IMG_VERSION=\"{a.firmware}\"' /usr/lib/os-release",timeout=600)

        vm.wait_guest_command('systemctl is-active xochitl',contains='active',timeout=900)
        wait_stock_panel(vm,min_uptime=a.minimum_uptime or (85 if a.model=='remarkable-2' else 0))
        armed=False
        try:
            # Fresh synthetic snapshot fixture only. If preparation begins but
            # fails, the snapshot is discarded; ordinary guest profile untouched.
            checked(vm,f'test ! -e {DROPIN} && test ! -e {HELPER} && test ! -e {B64}')
            armed=True;enable_synthetic(vm,helper)
            ctl=UIController(UartClient(vm),vm.tap,vm.drag)
            if a.dismiss_label:
                def has_dismiss(snapshot):
                    return any(n['label']==a.dismiss_label and n['role']=='control' and n['enabled']
                               for n in snapshot['nodes'])
                initial=wait_ui(ctl,lambda snapshot:has_dismiss(snapshot) or any(n['label'].lower()=='quick sheets' and n['role']=='control' and n['enabled'] for n in snapshot['nodes']),diagnostic=out/'initial-last.json')
                controls=[n for n in initial['nodes'] if n['label']==a.dismiss_label and n['role']=='control' and n['enabled']]
                if len(controls)>1:raise ValueError('ambiguous first-run native control')
                (out/'initial.json').write_text(json.dumps(initial,indent=2)+'\n')
                if controls:
                    action=ctl.click(initial,controls[0]['id'])
                    (out/'dismiss.json').write_text(json.dumps(action)+'\n')
            for tooltip in a.dismiss_tooltip:
                state=wait_ui(ctl,lambda snap:any(n['role']=='label' and n['label']==tooltip for n in snap['nodes']) or any(n['role']=='control' and n['label'].lower()=='quick sheets' for n in snap['nodes']),diagnostic=out/'tooltip-last.json')
                if any(n['role']=='label' and n['label']==tooltip for n in state['nodes']):
                    target=related_icon(state,tooltip)
                    action=ctl.click(state,target['id'])
                    (out/'dismiss-tooltip.json').write_text(json.dumps({'label':tooltip,'action':action})+'\n')
                    wait_ui(ctl,lambda snap:not any(n['role']=='label' and n['label']==tooltip for n in snap['nodes']),diagnostic=out/'tooltip-after.json')
            if a.interactive:
                if a.actions or a.home_only or a.trace_reopen or a.verify_ink_reopen:raise ValueError('interactive mode is a separate native UI workflow')
                Interactive(ctl,out/'interactive',vm.screenshot).run(sys.stdin,lambda obj:print(json.dumps(obj),flush=True))
                return
            if a.actions:
                if a.home_only or a.trace_reopen or a.verify_ink_reopen:raise ValueError('choose generic actions or the built-in native smoke')
                spec=json.loads(a.actions.read_text())
                run_actions(ctl,spec,out/'native-actions',vm.screenshot)
                return
            if a.home_only:
                home=wait_ui(ctl,lambda s:any(n['label'].lower()=='my files' and n['role']=='control' and n['enabled'] for n in s['nodes']) and not any(n['label'] in ('Guides',*a.dismiss_tooltip) for n in s['nodes']),diagnostic=out/'home-last.json')
                (out/'home.json').write_text(json.dumps(home,indent=2)+'\n')
                vm.screenshot('home.ppm')
                return
            def quick_sheets(snapshot):
                return [n for n in snapshot['nodes'] if n['label'].lower()=='quick sheets' and n['role']=='control' and n['enabled']]
            def empty_actions(snapshot):
                return empty_add_actions(snapshot,a.empty_add_selector)
            home=wait_ui(ctl,lambda s:bool(quick_sheets(s) or empty_actions(s)),diagnostic=out/'home-last.json')
            (out/'home.json').write_text(json.dumps(home,indent=2)+'\n')
            if quick_sheets(home):
                target=quick_sheets(home)[0]
                action=ctl.click(home,target['id'])
            else:
                # Explicit versioned synthetic test fixture selection of the
                # visible Add icon; generic agent UI remains entirely native.
                # Inspected framebuffer establishes the relevant icon; actual
                # click uses live snapshot revalidation, then named menu item.
                if a.settle_rm2_actions:stable_panel(vm,'empty-home.ppm')
                else:vm.screenshot('empty-home.ppm')
                if a.trace_rm2_onboarding:
                    points='50,160;550,944;700,944;650,1012;1200,970;474,1200;700,1200;929,1500;650,1716;700,1716;815,1716;1000,1400'
                    vm.request('qom-set',{'path':'/machine/panel','property':'trace-pixels','value':points})
                action=ctl.click(home,empty_actions(home)[0]['id'])
                menu=wait_ui(ctl,lambda s:any(n['label'].casefold()=='quick sheet' and n['enabled'] and n['role']=='control' for n in s['nodes']),diagnostic=out/'create-menu-last.json')
                candidates=[n for n in menu['nodes'] if n['label'].casefold()=='quick sheet' and n['enabled'] and n['role']=='control']
                if len(candidates)!=1:raise ValueError('native quick sheet menu ambiguous')
                (out/'create-menu.json').write_text(json.dumps(menu,indent=2)+'\n')
                if a.settle_rm2_actions:
                    stable_panel(vm,'create-menu.ppm')
                    if a.trace_rm2_onboarding:
                        trace=json.loads(vm.request('qom-get',{'path':'/machine/panel','property':'trace-codes'}))
                        (out/'rm2-menu-source-drive.json').write_text(json.dumps(trace,indent=2)+'\n')
                        # Sample each independent transition from its stable prior state.
                        vm.request('qom-set',{'path':'/machine/panel','property':'trace-pixels','value':points})
                action={'open_create':action,'create_sheet':ctl.click(menu,candidates[0]['id'])}
            (out/'action.json').write_text(json.dumps(action)+'\n')
            def is_native_editor(snapshot):
                nodes=snapshot['nodes']
                if any(n['label']=='Primary pen' for n in nodes):return True
                # Launch firmware's actual QML types carry semantic names even
                # when its controls have no accessibility label.
                return all(any(n['role']=='control' and n['type'].startswith(prefix) for n in nodes)
                           for prefix in ('PenMenu','TypingMenu','EraserMenu'))
            page=wait_ui(ctl,is_native_editor,diagnostic=out/'editor-last.json')
            (out/'editor.json').write_text(json.dumps(page,indent=2)+'\n')
            if a.model=='remarkable-2':
                vm.screenshot('editor-immediate.ppm')
                stable_panel(vm,'editor.ppm')
                if a.assert_rm2_blank_canvas:
                    if not any(n['label']=='Writing tools and styles' for n in page['nodes']):
                        raise ValueError('first-run synthetic editor state not established')
                    from importlib.util import spec_from_file_location,module_from_spec
                    spec=spec_from_file_location('case',ROOT/'ci'/'run-case.py')
                    case=module_from_spec(spec);spec.loader.exec_module(case)
                    stats=case.roi_stats(out/'editor.ppm',[520,1100,800,680])
                    (out/'editor-blank-canvas.json').write_text(json.dumps(stats,indent=2)+'\n')
                    if stats['nonwhite_pixels']!=0:
                        raise ValueError(f'residual panel content in blank native canvas: {stats}')
                if a.trace_rm2_onboarding:
                    trace=json.loads(vm.request('qom-get',{'path':'/machine/panel','property':'trace-codes'}))
                    if not trace['frames'] or not any(s['codes'].strip('03?') for s in trace['samples']):
                        raise ValueError('no actual sampled source activity')
                    (out/'rm2-source-drive.json').write_text(json.dumps(trace,indent=2)+'\n')
            else:
                vm.screenshot('editor.ppm')
            if a.trace_reopen or a.verify_ink_reopen:
                def control(snapshot,label):
                    matches=[n for n in snapshot['nodes'] if n['role']=='control' and n['label'].lower()==label.lower() and n['enabled']]
                    if len(matches)!=1:raise ValueError('native control not unique: '+label)
                    return matches[0]
                def native_ink_hashes():
                    # Synthetic fixture only: compare actual serialized file bytes.
                    output=checked(vm,"find /home/root/.local/share/remarkable/xochitl -name '*.rm' -type f -exec sha256sum {} \\; | sort",timeout=300)
                    return [line for line in output.splitlines() if re.match(r"^[0-9a-f]{64}\s",line)]
                before=native_ink_hashes()
                (out/'ink-before.json').write_text(json.dumps(before,indent=2)+'\n')
                # Close the genuine first-run writing tooltip using its live
                # native ancestor control. A tap inside this modal does not
                # dismiss it and pen input may never reach the canvas.
                if any(n['role']=='label' and n['label']=='Writing tools and styles' for n in page['nodes']):
                    ctl.click(page,related_icon(page,'Writing tools and styles')['id'])
                    page=wait_ui(ctl,lambda snap:not any(n['label']=='Writing tools and styles' for n in snap['nodes']),diagnostic=out/'writing-dismissed.json')
                # Draw actual test ink on the canvas, not UI control coordinates.
                # A blank-canvas touch first dismisses the pen palette if open.
                vm.tap(1100,1400)
                time.sleep(3)
                if a.model=='remarkable-paper-pro': vm.set_pen(3072,0,0)
                vm.drag([(x,1050) for x in range(700,1301,20)],pen=True,interval=.08)
                editor=wait_ui(ctl,lambda snap:any(n['role']=='control' and n['label']=='Undo' and n['enabled'] for n in snap['nodes']),timeout=300,diagnostic=out/'stroke-last.json')
                if a.model=='remarkable-2':stable_panel(vm,'native-stroke.ppm')
                else:vm.screenshot('native-stroke.ppm')
                ctl.click(editor,control(editor,'close-documentview-button')['id'])
                home=wait_ui(ctl,lambda snap:any(n['label'].lower()=='quick sheets' and n['role']=='control' and n['enabled'] for n in snap['nodes']),diagnostic=out/'reopen-home.json')
                vm.wait_guest_command("find /home/root/.local/share/remarkable/xochitl -name '*.rm' -size +0c -print | grep -q .",timeout=300)
                saved=native_ink_hashes()
                if not saved or saved==before:
                    raise ValueError('native ink storage did not change after editor close')
                (out/'ink-saved.json').write_text(json.dumps(saved,indent=2)+'\n')
                vm.screenshot('trace-home.ppm')
                # Sample both intended static stroke pixels and neighboring
                # background points; later evidence may reveal mixed states.
                pts=[(x,y) for x in (760,900,1040,1180,1280) for y in (1048,1050,1052,1080)]
                if a.trace_reopen:
                    vm.request('qom-set',{'path':'/machine/panel','property':'trace-pixels','value':';'.join(f'{x},{y}' for x,y in pts)})
                ctl.click(home,control(home,'Quick sheets')['id'])
                reopened=wait_ui(ctl,is_native_editor,diagnostic=out/'reopened-last.json')
                if a.model!='remarkable-2':time.sleep(15)
                if a.trace_reopen:
                    result=json.loads(vm.request('qom-get',{'path':'/machine/panel','property':'trace-codes'}))
                    if not result['frames'] or not any(set(x['codes'])-{'0'} for x in result['samples']):
                        raise ValueError('no actual drive transition sampled')
                    (out/'static-reopen-waveform.json').write_text(json.dumps(result,indent=2)+'\n')
                (out/'reopened.json').write_text(json.dumps(reopened,indent=2)+'\n')
                if a.model=='remarkable-2':stable_panel(vm,'static-reopened.ppm')
                else:vm.screenshot('static-reopened.ppm')
                reopened_hashes=native_ink_hashes()
                (out/'ink-reopened.json').write_text(json.dumps(reopened_hashes,indent=2)+'\n')
                if reopened_hashes != saved:
                    raise ValueError('native ink files changed unexpectedly on read-only reopen')
        finally:
            if vm.p.poll() is None:
                if armed:cleanup(vm)
                vm.shutdown(240)

if __name__=='__main__':main()
