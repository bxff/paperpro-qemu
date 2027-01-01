#!/usr/bin/env python3
"""Live stock Paper Pro TCP reachability, reconnect, and loopback-only lab service.
Does not install Weft or claim paired sync; this validates the network path.
"""
import argparse
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import sys
import threading
import time
import uuid
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from tabletvm import TabletVM
spec=importlib.util.spec_from_file_location('case',ROOT/'ci'/'run-case.py');case=importlib.util.module_from_spec(spec);spec.loader.exec_module(case)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--machine',required=True);p.add_argument('--firmware',required=True);p.add_argument('--artifacts',required=True,type=Path);p.add_argument('--transport',choices=['usb','wifi'],required=True);a=p.parse_args()
    out=a.artifacts.resolve();out.mkdir(parents=True,exist_ok=False)
    firmware=ROOT/'repo/firmware/versions/remarkable-paper-pro'/a.firmware
    manifest=json.loads((firmware/'ci-vendor.json').read_text());machine=json.loads((ROOT/'repo/machines'/a.machine/'machine.json').read_text());assert machine['firmware_version']==a.firmware
    f=firmware/'peripheral-fixtures';wifi=a.transport=='wifi';tokens=[uuid.uuid4().hex for _ in range(2)];requests=[];results=[]
    hold_token=uuid.uuid4().hex;held=threading.Event();offline=threading.Event();offered=[]
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            token=self.path.removeprefix('/')
            if wifi and token==hold_token:
                self.send_response(200);self.send_header('Content-Length',str(1024*64));self.end_headers()
                try:
                    self.wfile.write(b'a'*1024);self.wfile.flush();held.set()
                    if not offline.wait(120):return
                    for _ in range(63):
                        self.wfile.write(b'b'*1024);self.wfile.flush();offered.append(1024)
                        time.sleep(.05)
                except (BrokenPipeError,ConnectionResetError):pass
                return
            if token not in tokens:self.send_error(404);return
            requests.append((token,self.client_address[0]));body=('paperpro-lab-'+token).encode();self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        def log_message(self,*_):pass
    def persist(state):
        (out/'results.json').write_text(json.dumps({'state':state,'firmware':a.firmware,'transport':a.transport,'requests':requests,'held_connection_offline_bytes_offered':sum(offered),'steps':results},indent=2)+'\n')
    scenario='wifi-virtual-ap.json' if wifi else 'stock-usb-reconnect.json';steps=json.loads((ROOT/'ci/scenarios'/scenario).read_text())['steps']
    checkpoint={'verify-lab-ip-and-gateway':0,'reconnect-gateway':1} if wifi else {'initial-stock-usb-network':0,'reconnected-stock-usb-network':1}
    ip='10.11.98.100' if wifi else '10.11.99.6';guest_port=8080
    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        try:
            with TabletVM(a.machine,snapshot=True,artifacts=out,timeout=3000,allow_initial_reboot=True,pcba_revision=manifest['pcba_revision'],usb=not wifi,wifi_probe=wifi,wifi_control=wifi,wifi_station=wifi,wifi_ap=wifi,wifi_firmware=f/'sd_w61x_v1.bin.se' if wifi else None,panel_firmware=f/'cumulus_bridge.bit',elan_update=f/'elants_spi.bin',nfc_update=f/'ctn730.fw',bt_firmware=f/'uartspi_n61x_v1.bin.se',service_forward=(guest_port,server.server_address[1])) as vm:
                for i,step in enumerate(steps):
                    if step['op']=='poweroff':
                        assert [x[0] for x in requests]==tokens and all(x[1]=='127.0.0.1' for x in requests),requests
                    result=case.run_step(vm,step)
                    if 'equals' in step:assert result==step['equals'],result
                    if 'at_least' in step:assert isinstance(result,(int,float)) and result>=step['at_least'],result
                    name=step.get('name',f'{i:02d}-{step["op"]}');results.append({'name':name,'passed':True,'result':result});persist('in_progress')
                    print(name,flush=True)
                    if name in checkpoint:
                        token=tokens[checkpoint[name]];url=f'http://{ip}:{guest_port}/{token}'
                        cmd=f'if command -v curl >/dev/null; then curl -fsS --max-time 40 {url}; else wget -T 40 -qO- {url}; fi'
                        got=vm.guest_run(cmd,timeout=180);assert got['returncode']==0 and 'paperpro-lab-'+token in got['stdout'],got
                        results.append({'name':'native-http-after-'+name,'passed':True,'result':got});persist('in_progress');print('native HTTP verified',flush=True)
                        if wifi and checkpoint[name]==0:
                            # Leave genuine TCP response bytes pending while the
                            # native Wi-Fi station disconnects, as a live relay
                            # connection would. No credentials or outside host.
                            url=f'http://{ip}:{guest_port}/{hold_token}'
                            cmd=f"systemd-run --unit=dot-wifi-held --property=Type=simple /bin/sh -c 'if command -v curl >/dev/null; then curl -fsS --max-time 150 {url} >/dev/null; else wget -T 150 -qO /dev/null {url}; fi'"
                            start=vm.guest_run(cmd,timeout=180);assert start['returncode']==0,start
                            assert held.wait(90),'native held TCP stream never reached loopback'
                    if wifi and name=='disconnect-native-wifi':
                        offline.set()
                        # Host can write while the native radio is unassociated,
                        # but the device must neither queue stale Ethernet nor
                        # prevent new packets when it reconnects.
                        time.sleep(5)
                        results.append({'name':'offline-held-tcp-traffic','passed':True,'bytes_offered':sum(offered)});persist('in_progress')
                        assert offered,'held TCP never attempted an offline response'
            persist('pass')
        except Exception as e:
            results.append({'name':'failure','passed':False,'error':str(e)});persist('fail');raise
        finally:server.shutdown();t.join(5)
if __name__=='__main__':main()
