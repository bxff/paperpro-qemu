#!/usr/bin/env python3
"""Stock Paper Pro/real Weft receiver test bridge, synthetic isolated guest only.
Fixed JSON operations; no arbitrary guest commands. No real account or secrets.
"""
import argparse,base64,hashlib,importlib.util,json,re,sys,threading,time,uuid
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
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

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('machine','firmware','relay'):p.add_argument('--'+name,required=True)
    for name in ('profile','binary','relay-proxy','artifacts'):p.add_argument('--'+name,required=True,type=Path)
    a=p.parse_args();relay_port=private_origin(a.relay);profile=json.loads(a.profile.read_bytes());assert profile['sync']['relay'].rstrip('/')==a.relay.rstrip('/')
    profile['sync']['relay']='http://127.0.0.1:8080';profile_bytes=json.dumps(profile).encode();binary=a.binary.read_bytes();proxy=a.relay_proxy.read_bytes()
    if len(binary)>64*1024*1024 or len(binary)<4096 or binary[:4]!=b'\x7fELF' or binary[4:6]!=b'\x02\x01' or int.from_bytes(binary[18:20],'little')!=183:raise ValueError('expected bounded AArch64 Linux ELF')
    if not 4096<=len(proxy)<=16*1024*1024 or proxy[:4]!=b'\x7fELF' or proxy[4:6]!=b'\x02\x01' or int.from_bytes(proxy[18:20],'little')!=183:raise ValueError('expected isolated AArch64 relay bridge ELF')
    proxy_digest=hashlib.sha256(proxy).hexdigest()
    digest=hashlib.sha256(binary).hexdigest();out=a.artifacts.resolve();out.mkdir(parents=True,exist_ok=False)
    firmware=ROOT/'repo/firmware/versions/remarkable-paper-pro'/a.firmware;vendor=json.loads((firmware/'ci-vendor.json').read_text())
    machine=json.loads((ROOT/'repo/machines'/a.machine/'machine.json').read_text());assert machine['firmware_version']==a.firmware
    f=firmware/'peripheral-fixtures';nonce=uuid.uuid4().hex;payloads={f'/{nonce}/rmsyncd':binary,f'/{nonce}/profile':profile_bytes,f'/{nonce}/relay-proxy':proxy}
    class Payload(BaseHTTPRequestHandler):
        def do_GET(self):
            data=payloads.get(self.path)
            if data is None:self.send_error(404);return
            self.send_response(200);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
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
                native.enable_synthetic(vm,ROOT/'ui-inspector/enable-qml.so')
                ctl=UIController(UartClient(vm),vm.tap,vm.drag)
                try:
                    native.wait_ui(ctl,lambda s:any(n['label']=='My files' and n['role']=='control' for n in s['nodes']),timeout=600,diagnostic=out/'native-home.json')
                    emit({'ready':True,'firmware':a.firmware,'binary_sha256':digest,'actual_stock_editor':True})
                    for line in sys.stdin:
                        cmd=json.loads(line);op=cmd.get('op')
                        try:
                            if op=='page':result=read_page(vm,cmd.get('relative'))
                            elif op=='open':
                                label=cmd.get('label');assert isinstance(label,str) and 0<len(label)<=120
                                target=lambda snap:[n for n in snap['nodes'] if n['label']==label and n['role']=='control' and n['enabled']]
                                snap=native.wait_ui(ctl,lambda s:len(target(s))==1,timeout=300,diagnostic=out/'native-library.json');ctl.click(snap,target(snap)[0]['id'])
                                page=native.wait_ui(ctl,lambda s:any(n['label']=='Primary pen' for n in s['nodes']),timeout=300,diagnostic=out/'native-editor.json');result={'controls':len(page['nodes'])}
                            elif op=='stroke':
                                # The actual first-run stock writing tutorial
                                # blocks ink; dismiss it using its native Qt
                                # ancestor, just as the qualified native ink
                                # case does. The notebook must still be open.
                                is_editor=lambda snap:any(n['label']=='Primary pen' for n in snap['nodes'])
                                page=native.wait_ui(ctl,is_editor,timeout=300,diagnostic=out/'native-before-stroke.json')
                                if any(n['role']=='label' and n['label']=='Writing tools and styles' for n in page['nodes']):
                                    ctl.click(page,native.related_icon(page,'Writing tools and styles')['id'])
                                    page=native.wait_ui(ctl,lambda snap:is_editor(snap) and not any(n['label']=='Writing tools and styles' for n in snap['nodes']),timeout=300,diagnostic=out/'native-tooltip-dismissed.json')
                                vm.tap(1100,1400)
                                time.sleep(3)
                                vm.set_pen(3072,0,0)
                                vm.drag([(x,1050) for x in range(700,1301,20)],pen=True,interval=.08)
                                page=native.wait_ui(ctl,lambda snap:any(n['role']=='control' and n['label']=='Undo' and n['enabled'] for n in snap['nodes']),timeout=300,diagnostic=out/'native-after-stroke.json')
                                close=[n for n in page['nodes'] if n['role']=='control' and n['label']=='close-documentview-button' and n['enabled']]
                                if len(close)!=1:raise ValueError('native document close control not unique')
                                ctl.click(page,close[0]['id'])
                                native.wait_ui(ctl,lambda snap:any(n['label']=='My files' and n['role']=='control' for n in snap['nodes']),timeout=300,diagnostic=out/'native-after-close.json')
                                result=True
                            elif op=='offline':
                                checked(vm,'nmcli --colors no -w 30 device disconnect wlan0',180);result=True
                            elif op=='online':
                                checked(vm,'nmcli --colors no -w 90 connection up dot-lab-wifi ifname wlan0',300);vm.wait_guest_command("nmcli --colors no -g GENERAL.STATE dev show wlan0 | grep -F '100'",timeout=300);result=True
                            elif op=='health':
                                # Diagnostics are emitted only on guest loopback.
                                result=json.loads(checked(vm,'curl -fsS --max-time 30 http://127.0.0.1:18765/api/health'))
                            elif op=='quit':emit({'ok':True,'result':True});break
                            else:raise ValueError('unsupported native operation')
                            emit({'ok':True,'result':result})
                        except (ValueError,RuntimeError,TimeoutError,AssertionError) as exc:emit({'ok':False,'error':str(exc)})
                finally:
                    native.cleanup(vm)
                    checked(vm,'systemctl stop weft-qemu-test.service weft-qemu-relay.service',180)
                    vm.shutdown(240)
        finally:server.shutdown();worker.join(5)
if __name__=='__main__':main()
