#!/usr/bin/env python3
"""Stock Paper Pro/real Weft receiver test bridge, synthetic isolated guest only.
Fixed JSON operations; no arbitrary guest commands. No real account or secrets.
"""
import argparse,base64,hashlib,importlib.util,json,re,sys,threading,time,uuid
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'ui-inspector')]
from tabletvm import TabletVM
from controller import UIController
from uart_client import UartClient

def load_case(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/'ci'/f'{name}.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
case=load_case('run-case');native=load_case('native-ui-case')
LIBRARY='/home/root/.local/share/remarkable/xochitl'
WORK='/home/root/.local/state/weft-qemu-test'
UUID=r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}'

def private_origin(url):
    parsed=urlsplit(url)
    if parsed.scheme!='http' or parsed.hostname!='127.0.0.1' or not parsed.port or parsed.username or parsed.password or parsed.path not in ('','/') or parsed.query or parsed.fragment:
        raise ValueError('exact isolated loopback relay HTTP origin required')
    return parsed.port

def relative_page(value):
    if not isinstance(value,str) or not re.fullmatch(f'{UUID}/{UUID}\\.rm',value):raise ValueError('expected native document/page UUIDs')
    return value

def emit(value):print(json.dumps(value,separators=(',',':')),flush=True)
def checked(vm,command,timeout=180):return native.checked(vm,command,timeout=timeout)

def read_page(vm,value):
    path=LIBRARY+'/'+relative_page(value)
    command=(f"if ! test -f {path}; then exit 3; fi; cp {path} /tmp/weft-qemu-page.rm && "
             "printf 'PAGE_SHA ' && sha256sum /tmp/weft-qemu-page.rm && "
             "printf 'PAGE_B64_BEGIN\\n' && (base64 /tmp/weft-qemu-page.rm 2>/dev/null || openssl base64 -in /tmp/weft-qemu-page.rm) && printf '\\nPAGE_B64_END\\n'")
    r=vm.guest_run(command,timeout=180)
    if r['returncode']==3:return None
    if r['returncode']!=0:raise RuntimeError('native page read failed')
    lines=r['stdout'].splitlines()
    digests=[match for line in lines if (match:=re.fullmatch(r'PAGE_SHA ([0-9a-f]{64})\s+/tmp/weft-qemu-page.rm',line))]
    if len(digests)!=1 or lines.count('PAGE_B64_BEGIN')!=1 or lines.count('PAGE_B64_END')!=1:raise ValueError('native page transfer framing invalid')
    begin,end=lines.index('PAGE_B64_BEGIN'),lines.index('PAGE_B64_END')
    if begin>=end:raise ValueError('native page transfer marker ordering invalid')
    digest=digests[0];raw=base64.b64decode(''.join(lines[begin+1:end]),validate=True)
    if hashlib.sha256(raw).hexdigest()!=digest.group(1):raise ValueError('native page bytes did not match guest digest')
    return {'sha256':digest.group(1),'base64':base64.b64encode(raw).decode('ascii')}

def page_inventory(vm,value):
    relative=relative_page(value)
    doc=relative.split('/')[0]
    # Only this disposable synthetic notebook, never other library data.
    command=(f"printf 'PAGE_INVENTORY_BEGIN\\n' && find {LIBRARY}/{doc} -maxdepth 1 -type f -name '*.rm' -exec sha256sum {{}} \\; && "
             "printf 'PAGE_INVENTORY_END\\n'")
    r=vm.guest_run(command,timeout=180)
    if r['returncode']!=0:raise RuntimeError('native inventory failed')
    lines=r['stdout'].splitlines()
    if lines.count('PAGE_INVENTORY_BEGIN')!=1 or lines.count('PAGE_INVENTORY_END')!=1:
        raise ValueError('native inventory framing invalid')
    begin,end=lines.index('PAGE_INVENTORY_BEGIN'),lines.index('PAGE_INVENTORY_END')
    if begin>=end:raise ValueError('native inventory marker ordering invalid')
    rows=[]
    for line in lines[begin+1:end]:
        m=re.fullmatch(r'([0-9a-f]{64})\s+'+re.escape(LIBRARY+'/'+doc+'/')+f'({UUID}\\.rm)',line)
        if m:rows.append({'sha256':m.group(1),'relative':doc+'/'+m.group(2)})
    if len(rows)>16:raise ValueError('unexpected synthetic document page count')
    return sorted(rows,key=lambda row:row['relative'])

def scanout_roi(vm,name):
    # Real emulated panel scanout, excluding the toolbar and page footer.
    raw=vm.screenshot(name).read_bytes()
    magic,size,maxval,pixels=raw.split(b'\n',3)
    if magic!=b'P6' or size!=b'1620 2160' or maxval!=b'255' or len(pixels)!=1620*2160*3:raise ValueError('unexpected native panel capture')
    x,y,w,h=150,240,1300,1700
    return b''.join(pixels[3*(row*1620+x):3*(row*1620+x+w)] for row in range(y,y+h))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('machine','firmware','relay'):p.add_argument('--'+name,required=True)
    for name in ('profile','binary','relay-proxy','artifacts'):p.add_argument('--'+name,required=True,type=Path)
    p.add_argument('--page-observer',type=Path)
    a=p.parse_args();relay_port=private_origin(a.relay);profile=json.loads(a.profile.read_bytes());assert profile['sync']['relay'].rstrip('/')==a.relay.rstrip('/')
    profile['sync']['relay']='http://127.0.0.1:8080';profile_bytes=json.dumps(profile).encode();binary=a.binary.read_bytes();proxy=a.relay_proxy.read_bytes()
    if len(binary)>64*1024*1024 or len(binary)<4096 or binary[:4]!=b'\x7fELF' or binary[4:6]!=b'\x02\x01' or int.from_bytes(binary[18:20],'little')!=183:raise ValueError('expected bounded AArch64 Linux ELF')
    if not 4096<=len(proxy)<=16*1024*1024 or proxy[:4]!=b'\x7fELF' or proxy[4:6]!=b'\x02\x01' or int.from_bytes(proxy[18:20],'little')!=183:raise ValueError('expected isolated AArch64 relay bridge ELF')
    observer=a.page_observer.read_bytes() if a.page_observer else None
    if observer is not None and (not 4096<=len(observer)<=4*1024*1024 or observer[:6]!=b'\x7fELF\x02\x01' or int.from_bytes(observer[18:20],'little')!=183):raise ValueError('expected bounded static AArch64 page observer')
    proxy_digest=hashlib.sha256(proxy).hexdigest()
    digest=hashlib.sha256(binary).hexdigest();out=a.artifacts.resolve();out.mkdir(parents=True,exist_ok=False)
    firmware=ROOT/'repo/firmware/versions/remarkable-paper-pro'/a.firmware;vendor=json.loads((firmware/'ci-vendor.json').read_text())
    machine=json.loads((ROOT/'repo/machines'/a.machine/'machine.json').read_text());assert machine['firmware_version']==a.firmware
    f=firmware/'peripheral-fixtures';nonce=uuid.uuid4().hex;payloads={f'/{nonce}/rmsyncd':binary,f'/{nonce}/profile':profile_bytes,f'/{nonce}/relay-proxy':proxy}
    if observer is not None:payloads[f'/{nonce}/page-observer']=observer
    from weft_perf_metrics import SignalCollector,awk_monitor,matching_signals,process_cpu
    import shlex
    collector=SignalCollector()
    uploads={}
    upload_lock=threading.Lock()
    signal_path=f'/{nonce}/perf-signal'
    payloads[f'/{nonce}/perf-probe']=b'weft-perf-probe-ok'
    class Payload(BaseHTTPRequestHandler):
        def do_GET(self):
            arrival=time.monotonic_ns()
            parsed=urlsplit(self.path)
            if parsed.path==signal_path:
                q=parse_qs(parsed.query,strict_parsing=True)
                try:
                    if set(q)!={'serial','stamp'} or any(len(v)!=1 for v in q.values()):raise ValueError('invalid signal query')
                    collector.arrive(q['serial'][0],q['stamp'][0],arrival)
                except ValueError:self.send_error(400);return
                self.send_response(200);self.send_header("Content-Length","0");self.end_headers();return
            data=payloads.get(self.path)
            if data is None:self.send_error(404);return
            self.send_response(200);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
        def do_POST(self):
            # Temporary ingress for exactly one synthetic native page copy.
            # No raw production/user data. Transfer only outside measured interval.
            parsed=urlsplit(self.path)
            with upload_lock:
                permitted=parsed.path in uploads and uploads[parsed.path] is None
            if not permitted or parsed.query:self.send_error(404);return
            try:size=int(self.headers.get('Content-Length','-1'))
            except ValueError:size=-1
            if not 1<=size<=8*1024*1024:self.send_error(413);return
            self.connection.settimeout(120)
            data=self.rfile.read(size)
            if len(data)!=size:self.send_error(400);return
            with upload_lock:
                if uploads.get(parsed.path,'missing') is not None:self.send_error(409);return
                uploads[parsed.path]=data
            self.send_response(204);self.end_headers()
        def log_message(self,*_):pass
    with ThreadingHTTPServer(('127.0.0.1',0),Payload) as server:
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        try:
            with TabletVM(a.machine,artifacts=out,snapshot=True,timeout=2700,allow_initial_reboot=True,pcba_revision=vendor['pcba_revision'],wifi_probe=True,wifi_control=True,wifi_station=True,wifi_ap=True,wifi_firmware=f/'sd_w61x_v1.bin.se',panel_firmware=f/'cumulus_bridge.bit',elan_update=f/'elants_spi.bin',nfc_update=f/'ctn730.fw',bt_firmware=f/'uartspi_n61x_v1.bin.se',service_forward=[(8080,relay_port),(8081,server.server_address[1])]) as vm:
                steps=json.loads((ROOT/'ci/scenarios/wifi-virtual-ap.json').read_text())['steps']
                for step in steps:
                    case.run_step(vm,step)
                    if step.get('name')=='verify-lab-ip-and-gateway':break
                checked(vm,f"printf '%s  /usr/bin/xochitl\\n' {vendor['xochitl_sha256']} | sha256sum -c -")
                # This is an empty, disposable snapshot, not a real tablet.
                # The production daemon explicitly requires the genuine stock
                # rm-sync service to be runtime masked and inactive.
                checked(vm,f'umask 077; mkdir -p {WORK}; test ! -e {WORK}/rmsyncd && test ! -e {WORK}/cloud.json')
                for remote,local in [('rmsyncd','rmsyncd'),('profile','cloud.json'),('relay-proxy','relay-proxy')]:
                    url=f'http://10.11.98.100:8081/{nonce}/{remote}'
                    checked(vm,f'if command -v curl >/dev/null; then curl -fsS --max-time 240 {url} -o {WORK}/{local}; else wget -T 240 -q -O {WORK}/{local} {url}; fi',600)
                checked(vm,f"printf '%s  {WORK}/rmsyncd\\n' {digest} | sha256sum -c - && chmod 700 {WORK}/rmsyncd && chmod 600 {WORK}/cloud.json")
                checked(vm,f"printf '%s  {WORK}/relay-proxy\\n' {proxy_digest} | sha256sum -c - && chmod 700 {WORK}/relay-proxy")
                checked(vm,f'systemd-run --unit=weft-qemu-relay --property=Type=simple {WORK}/relay-proxy')
                vm.wait_guest_command("grep -q '0100007F:1F90 .* 0A' /proc/net/tcp",timeout=300)
                if observer is not None:
                    url=f'http://10.11.98.100:8081/{nonce}/page-observer'
                    checked(vm,f'wget -T 120 -q -O {WORK}/page-observer {url}',240)
                    observer_digest=hashlib.sha256(observer).hexdigest()
                    checked(vm,f"printf '%s  {WORK}/page-observer\\n' {observer_digest} | sha256sum -c - && chmod 700 {WORK}/page-observer")
                # Relay origin is accepted by production Weft unchanged: the
                # loopback listener makes real WLAN TCP connections to QEMU.
                checked(vm,'systemctl stop xochitl.service rm-sync.service && systemctl mask --runtime rm-sync.service',300)
                checked(vm,f'systemd-run --unit=weft-qemu-test --property=Type=simple {WORK}/rmsyncd --cloud-config {WORK}/cloud.json --port 18765 --sync-timings',180)
                try:
                    vm.wait_guest_command('systemctl is-active weft-qemu-test.service && busctl --system status no.remarkable.sync >/dev/null',contains='active',timeout=300)
                except TimeoutError:
                    diagnostic=vm.guest_run("systemctl show weft-qemu-test.service -p ActiveState -p SubState -p ExecMainCode -p ExecMainStatus; journalctl -b -u weft-qemu-test.service --no-pager -o cat -n 25",timeout=120)
                    # Synthetic test token/key material must not be uploaded or
                    # printed; retain only process state and recognized error class.
                    lines=[x for x in diagnostic['stdout'].splitlines() if re.fullmatch(r'(?:ActiveState|SubState|ExecMainCode|ExecMainStatus)=[a-zA-Z0-9-]+',x)]
                    known={'invalid data':'invalid data', 'FIRMWARE MISMATCH':'firmware mismatch','not confirmed masked and inactive':'stock service not excluded','cannot claim the editor D-Bus service':'D-Bus registration failed','Permission denied':'permission denied','No such file':'missing file'}
                    classes=[value for token,value in known.items() if token.lower() in diagnostic['stdout'].lower()]
                    (out/'startup-diagnostic.json').write_text(json.dumps({'state':lines,'error_classes':classes},indent=2)+'\n')
                    raise RuntimeError(f'actual receiver failed startup: {lines}, {classes}') from None
                # Track only bus-daemon match rules, not application data.
                if observer is not None:
                    match_rules=["type='method_call',interface='org.freedesktop.DBus',member='AddMatch'",
                                 "type='method_call',interface='org.freedesktop.DBus',member='RemoveMatch'"]
                    monitor='dbus-monitor --system '+' '.join(shlex.quote(r) for r in match_rules)
                    checked(vm,'systemd-run --unit=dot-weft-match-monitor --property=Type=simple /bin/sh -c '+shlex.quote(monitor+' >/tmp/dot-weft-match.log 2>&1'),120)
                    vm.wait_guest_command('systemctl is-active dot-weft-match-monitor.service | grep -Fx active',timeout=60)
                native.enable_synthetic(vm,ROOT/'ui-inspector/enable-qml.so')
                ctl=UIController(UartClient(vm),vm.tap,vm.drag)
                is_editor=lambda snap:any(n['label']=='Primary pen' for n in snap['nodes'])
                baseline=None
                monitor_started=False
                observer_started=False
                def open_notebook(label,diagnostic):
                    if not isinstance(label,str) or not 0<len(label)<=120:raise ValueError('expected synthetic notebook name')
                    target=lambda snap:[n for n in snap['nodes'] if n['label']==label and n['role']=='control' and n['enabled']]
                    snap=native.wait_ui(ctl,lambda s:len(target(s))==1,timeout=300)
                    ctl.click(snap,target(snap)[0]['id'])
                    return native.wait_ui(ctl,is_editor,timeout=300,diagnostic=out/diagnostic)
                def close_notebook(diagnostic):
                    page=native.wait_ui(ctl,is_editor,timeout=300)
                    close=[n for n in page['nodes'] if n['role']=='control' and n['label']=='close-documentview-button' and n['enabled']]
                    if len(close)!=1:raise ValueError('native document close control not unique')
                    ctl.click(page,close[0]['id'])
                    return native.wait_ui(ctl,lambda snap:any(n['label']=='My files' and n['role']=='control' for n in snap['nodes']),timeout=300,diagnostic=out/diagnostic)
                def dismiss_tutorial(page):
                    if any(n['role']=='label' and n['label']=='Writing tools and styles' for n in page['nodes']):
                        ctl.click(page,native.related_icon(page,'Writing tools and styles')['id'])
                        page=native.wait_ui(ctl,lambda snap:is_editor(snap) and not any(n['label']=='Writing tools and styles' for n in snap['nodes']),timeout=300,diagnostic=out/'native-tooltip-dismissed.json')
                    vm.tap(1100,1400)
                    time.sleep(3)
                    return page
                try:
                    native.wait_ui(ctl,lambda s:any(n['label']=='My files' and n['role']=='control' for n in s['nodes']),timeout=600,diagnostic=out/'native-home.json')
                    emit({'ready':True,'firmware':a.firmware,'binary_sha256':digest,'actual_stock_editor':True})
                    for line in sys.stdin:
                        cmd=json.loads(line);op=cmd.get('op')
                        try:
                            if op=='page':result=read_page(vm,cmd.get('relative'))
                            elif op=='inventory':result=page_inventory(vm,cmd.get('relative'))
                            elif op=='open':
                                page=open_notebook(cmd.get('label'),'native-editor.json')
                                page=dismiss_tutorial(page)
                                result={'controls':len(page['nodes'])}
                            elif op=='baseline':
                                baseline=scanout_roi(vm,'native-first-canvas.ppm')
                                deadline=time.monotonic()+60
                                while time.monotonic()<deadline:
                                    time.sleep(3)
                                    sample=scanout_roi(vm,'native-first-canvas.ppm')
                                    if sample==baseline:break
                                    baseline=sample
                                else:raise TimeoutError('native canvas baseline not stable')
                                result={'sha256':hashlib.sha256(baseline).hexdigest(),'dark_pixels':sum(max(baseline[i:i+3])<160 for i in range(0,len(baseline),3))}
                            elif op=='monitor-reload':
                                if monitor_started:raise ValueError('reload monitor already started')
                                # Filter to the exact native stock reload signal;
                                # never capture auth or text messages.
                                rule="type='signal',interface='no.remarkable.sync.Synchronizer',member='documentFinished'"
                                import shlex
                                command='dbus-monitor --system '+shlex.quote(rule)+' >/tmp/dot-lab-reload.log 2>&1'
                                checked(vm,'systemd-run --unit=dot-weft-reload-monitor --property=Type=simple /bin/sh -c '+shlex.quote(command),120)
                                vm.wait_guest_command('systemctl is-active dot-weft-reload-monitor.service | grep -Fx active',contains='active',timeout=60)
                                monitor_started=True;result=True
                            elif op=='observe-page':
                                if observer is None or observer_started:raise ValueError('page observer not available or already started')
                                path=LIBRARY+'/'+relative_page(cmd.get('relative'))
                                # Bind to the actual service MainPID; no instrumentation in editor process.
                                launch=f'pid=$(systemctl show xochitl.service -p MainPID --value); test "$pid" -gt 1 && systemd-run --unit=dot-weft-page-observer --property=Type=simple --property=StandardOutput=append:/tmp/dot-weft-page-observer.log {WORK}/page-observer {path} "$pid"'
                                checked(vm,launch,120)
                                vm.wait_guest_command("test -s /tmp/dot-weft-page-observer.log && grep -E '^(READY|UNAVAILABLE)' /tmp/dot-weft-page-observer.log",timeout=90)
                                observer_started=True
                                result={'state':checked(vm,"head -n 1 /tmp/dot-weft-page-observer.log",90)}
                            elif op=='observe-page-status':
                                if not observer_started:raise ValueError('page observer not started')
                                path=LIBRARY+'/'+relative_page(cmd.get('relative'))
                                raw=checked(vm,'cat /tmp/dot-weft-page-observer.log',120)
                                lines=[line for line in raw.splitlines() if re.fullmatch(r'(?:READY editor=[0-9]+|UNAVAILABLE (?:init|mark) errno=[0-9]+|EVENT t=[0-9]+ actor=(?:editor|other) mask=[0-9a-f]+ inode=[0-9]+ deleted=[01]|OVERFLOW|ERROR (?:read errno=[0-9]+|version))',line)]
                                stat=checked(vm,f"stat -c 'PAGE_INODE %i' {path}",90)
                                match=re.search(r'^PAGE_INODE ([0-9]+)$',stat,re.MULTILINE)
                                result={'events':lines,'pageInode':int(match.group(1)) if match else None}
                                # Identify only the current editor's unique bus connections.
                                pid=checked(vm,'systemctl show xochitl.service -p MainPID --value',90).strip()
                                listing=vm.guest_run('busctl --system --no-pager --no-legend list',timeout=90)
                                owners=[]
                                for line in listing['stdout'].splitlines():
                                    fields=line.split()
                                    if len(fields)>=2 and re.fullmatch(r':[0-9]+\.[0-9]+',fields[0]) and fields[1]==pid:
                                        owners.append(fields[0])
                                rules=vm.guest_run('cat /tmp/dot-weft-match.log',timeout=120)
                                active=None; edits=[]
                                for line in rules['stdout'].splitlines():
                                    if line.startswith('method call '):
                                        sender=re.search(r'sender=(:[0-9]+\.[0-9]+)',line)
                                        member=re.search(r'member=(AddMatch|RemoveMatch)',line)
                                        active=(sender.group(1),member.group(1)) if sender and member and sender.group(1) in owners else None
                                    elif active and re.match(r'^\s+string "',line):
                                        rule=re.match(r'^\s+string "(.*)"$',line)
                                        if rule:
                                            # Synthetic guest only; retain relevant subscription rules.
                                            value=rule.group(1)
                                            if any(x in value.lower() for x in ('sync','documentfinished',"type='signal'")):
                                                edits.append({'connection':active[0],'operation':active[1],'rule':value})
                                        active=None
                                result['editorMatchEvidence']={'editorPid':pid if pid.isdigit() else None,'connections':owners,'events':edits,'listStatus':listing.get('returncode'), 'monitorStatus':rules.get('returncode')}

                            elif op=='reload-evidence':
                                path=relative_page(cmd.get('relative'))
                                if not monitor_started:raise ValueError('reload monitor not started')
                                raw=checked(vm,'cat /tmp/dot-lab-reload.log',120)
                                from weft_perf_metrics import matching_signals
                                signals=matching_signals(raw,path)
                                result={'document_finished_count':sum('member=documentFinished' in line for line in raw.splitlines() if line.startswith('signal ')),'exact_relative_path_count':len(signals)}
                                owner=vm.guest_run('busctl --system --no-pager call org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus GetNameOwner s no.remarkable.sync',timeout=90)
                                member_owner=re.search(r'"(:[0-9]+\.[0-9]+)"',owner['stdout'])
                                result['serviceOwner']=member_owner.group(1) if member_owner else None
                                result['documentFinishedSenders']=[m.group(1) for line in raw.splitlines() if line.startswith('signal ') and 'member=documentFinished' in line for m in [re.search(r'sender=(:[0-9]+\.[0-9]+)',line)] if m]

                            elif op=='perf-monitor':
                                path=relative_page(cmd.get('relative'))
                                if monitor_started:raise ValueError('reload monitor already started')
                                # Reuse the exact D-Bus monitor as the evidence
                                # source. A line-buffered awk stream forwards
                                # matching native signals directly to host.
                                checked(vm,f'wget -T 30 -q -O - http://10.11.98.100:8081/{nonce}/perf-probe | grep -Fx weft-perf-probe-ok',120)
                                json.loads(checked(vm,'wget -T 30 -q -O - http://127.0.0.1:18765/api/health',120))
                                rule="type='signal',interface='no.remarkable.sync.Synchronizer',member='documentFinished'"
                                monitor='dbus-monitor --system '+shlex.quote(rule)
                                awk='awk -v '+shlex.quote('target='+path)+' -v '+shlex.quote('targethex='+path.encode().hex())+' '+shlex.quote(awk_monitor())
                                target=f'http://10.11.98.100:8081{signal_path}'
                                # HTTP GET delivers only serial/stamp from the
                                # matching synthetic signal, no document bytes.
                                notify='while read -r serial stamp; do wget -T 30 -q -O /dev/null "'+target+'?serial=$serial&stamp=$stamp" || exit 1; done'
                                command=monitor+' | tee /tmp/dot-lab-reload.log | '+awk+' | '+notify
                                # The native UART requires one physical shell
                                # line; preserve the AWK program exactly via
                                # bounded base64 instead of literal line breaks.
                                encoded=base64.b64encode(command.encode()).decode()
                                if len(encoded)>3000:raise ValueError('monitor command exceeds safe UART line size')
                                launch='systemd-run --unit=dot-weft-reload-monitor --property=Type=simple /bin/sh -c "$(printf %s '+encoded+' | (if command -v base64 >/dev/null; then base64 -d; else openssl base64 -d -A; fi))"'
                                checked(vm,launch,120)
                                vm.wait_guest_command('systemctl is-active dot-weft-reload-monitor.service | grep -Fx active',contains='active',timeout=60)
                                # Verify service startup without injecting a
                                # manufactured documentFinished signal.
                                monitor_started=True
                                result={'hostNowMs':time.monotonic_ns()/1e6}
                            elif op=='perf-await':
                                count=cmd.get('count')
                                if type(count) is not int or not 0<=count<=64:raise ValueError('invalid collector cursor')
                                if not monitor_started:raise ValueError('reload monitor not started')
                                result=collector.wait(count,600)
                            elif op=='perf-status':
                                path=relative_page(cmd.get('relative'))
                                if not monitor_started:raise ValueError('reload monitor not started')
                                raw=checked(vm,'cat /tmp/dot-lab-reload.log',120)
                                cpu=checked(vm,'pid=$(systemctl show weft-qemu-test.service -p MainPID --value); getconf CLK_TCK 2>/dev/null && cat /proc/$pid/stat || true',120)
                                result={'signals':matching_signals(raw,path),'callbacks':collector.snapshot(),
                                        'cpu':process_cpu(cpu),
                                        'health':json.loads(checked(vm,'wget -T 30 -q -O - http://127.0.0.1:18765/api/health')),
                                        'hostNowMs':time.monotonic_ns()/1e6}
                            elif op=='perf-fast-page':
                                relative=relative_page(cmd.get('relative'))
                                path=LIBRARY+'/'+relative
                                key=f'/{nonce}/perf-page/{uuid.uuid4().hex}'
                                guest_copy='/tmp/weft-qemu-perf-copy.rm'
                                url=f'http://10.11.98.100:8081{key}'
                                with upload_lock:uploads[key]=None
                                try:
                                    command=(f'if ! test -f {path}; then exit 3; fi; '
                                             f'cp {path} {guest_copy} && '
                                             f"printf 'PAGE_SHA ' && sha256sum {guest_copy} && "
                                             f"curl -fsS --max-time 240 -H 'Expect:' -X POST --data-binary @{guest_copy} {url} && rm -f {guest_copy}")
                                    r=vm.guest_run(command,timeout=300)
                                    if r['returncode']==3:result=None
                                    elif r['returncode']!=0:raise RuntimeError('synthetic page upload failed')
                                    else:
                                        digests=[m.group(1) for line in r['stdout'].splitlines() if (m:=re.fullmatch(r'PAGE_SHA ([0-9a-f]{64})\s+'+guest_copy,line))]
                                        with upload_lock:data=uploads[key]
                                        if data is None or len(digests)!=1 or hashlib.sha256(data).hexdigest()!=digests[0]:raise ValueError('synthetic page upload digest mismatch')
                                        result={'sha256':digests[0],'base64':base64.b64encode(data).decode('ascii')}
                                finally:
                                    with upload_lock:uploads.pop(key,None)
                            elif op=='visual-diff':
                                if baseline is None:raise ValueError('native canvas baseline not captured')
                                current=scanout_roi(vm,'native-second-canvas.ppm')
                                different=sum(baseline[i:i+3]!=current[i:i+3] for i in range(0,len(current),3))
                                result={'changed_pixels':different,'sha256':hashlib.sha256(current).hexdigest()}
                            elif op=='reopen':
                                path=relative_page(cmd.get('relative'))
                                close_notebook('native-before-offline-close.json')
                                closed=read_page(vm,path)
                                page=open_notebook(cmd.get('label'),'native-offline-reopened.json')
                                page=dismiss_tutorial(page)
                                current=scanout_roi(vm,'native-reopened-canvas.ppm')
                                visual={'changed_pixels':sum(baseline[i:i+3]!=current[i:i+3] for i in range(0,len(current),3)) if baseline is not None else None,'sha256':hashlib.sha256(current).hexdigest()}
                                result={'closed':closed,'reopened':read_page(vm,path),'inventory':page_inventory(vm,path),'visual':visual}
                            elif op=='stroke':
                                path=relative_page(cmd.get('relative'))
                                page=native.wait_ui(ctl,is_editor,timeout=300,diagnostic=out/'native-before-stroke.json')
                                page=dismiss_tutorial(page)
                                before=read_page(vm,path)
                                vm.set_pen(3072,0,0)
                                vm.drag([(x,1050) for x in range(700,1301,20)],pen=True,interval=.08)
                                page=native.wait_ui(ctl,lambda snap:any(n['role']=='control' and n['label']=='Undo' and n['enabled'] for n in snap['nodes']),timeout=300,diagnostic=out/'native-after-stroke.json')
                                after_draw=read_page(vm,path)
                                close_notebook('native-after-close.json')
                                result={'before':before,'after_draw':after_draw,'after_close':read_page(vm,path),'inventory':page_inventory(vm,path)}
                            elif op=='offline':
                                checked(vm,'nmcli --colors no -w 30 device disconnect wlan0',180);result=True
                            elif op=='online':
                                try:
                                    checked(vm,'nmcli --colors no -w 90 connection up dot-lab-wifi ifname wlan0',300)
                                    vm.wait_guest_command("nmcli --colors no -g GENERAL.STATE dev show wlan0 | grep -F '100'",timeout=300)
                                    checked(vm,'ping -I wlan0 -c 2 -W 5 10.11.98.2',180)
                                    result=True
                                finally:
                                    # Export only DHCP/ICMP metadata, never
                                    # raw captures (synthetic profile tokens
                                    # travel over the isolated service).
                                    try:
                                        report=load_case('check-network-pcap').report(out/'wifi.pcap')
                                    except (OSError,ValueError):
                                        report={'capture_available':False}
                                    try:
                                        state=vm.guest_run('nmcli --colors no -g GENERAL.STATE,GENERAL.REASON dev show wlan0',timeout=45)
                                        report['device_state']=[line for line in state['stdout'].splitlines() if re.fullmatch(r'[0-9]+(?: \(.*\))?',line)]
                                    except (RuntimeError,TimeoutError):pass
                                    (out/'network-diagnostic.json').write_text(json.dumps(report,indent=2)+'\n')
                            elif op=='health':
                                # Diagnostics are emitted only on guest loopback.
                                result=json.loads(checked(vm,'wget -T 30 -q -O - http://127.0.0.1:18765/api/health'))
                            elif op=='quit':emit({'ok':True,'result':True});break
                            else:raise ValueError('unsupported native operation')
                            emit({'ok':True,'result':result})
                        except (ValueError,RuntimeError,TimeoutError,AssertionError) as exc:emit({'ok':False,'error':str(exc)})
                finally:
                    if observer_started:
                        checked(vm,'systemctl stop dot-weft-page-observer.service || true',120)
                    if monitor_started:
                        checked(vm,'systemctl stop dot-weft-reload-monitor.service',120)
                    native.cleanup(vm)
                    checked(vm,'systemctl stop weft-qemu-test.service weft-qemu-relay.service',180)
                    vm.shutdown(240)
        finally:server.shutdown();worker.join(5)
if __name__=='__main__':main()
