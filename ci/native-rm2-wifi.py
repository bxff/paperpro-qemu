#!/usr/bin/env python3
"""Prove real stock CYW43455 SDIO probe and firmware transfer, optionally association.
The radio is a FullMAC protocol device; not RF or an execution engine for vendor firmware.
"""
import argparse
import contextlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import threading
import uuid
import importlib.util
import hashlib
import subprocess
import json
import re
import socket
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tabletvm import TabletVM

def stock_blob_identity(rootfs,name):
    # Resolve only relative basename links within original vendor firmware
    # directory; avoid extracting or caching any proprietary file.
    seen=set()
    for _ in range(8):
        if not re.fullmatch(r'[A-Za-z0-9_.-]+',name) or name in ('.','..') or name in seen:
            raise ValueError('unexpected stock firmware link')
        seen.add(name)
        path='/lib/firmware/brcm/'+name
        stat=subprocess.check_output(['debugfs','-R','stat '+path,str(rootfs)],
                                     stderr=subprocess.DEVNULL,text=True)
        link=re.search(r'Fast link dest: "([^"]+)"',stat)
        if link:
            name=link.group(1);continue
        size=re.search(r'Type: regular.*?(?:\n.*?)*?Size: (\d+)',stat)
        if not size:raise ValueError('stock firmware is not a regular file')
        raw=subprocess.check_output(['debugfs','-R','cat '+path,str(rootfs)],stderr=subprocess.DEVNULL)
        if len(raw)!=int(size.group(1)) or not raw:raise ValueError('stock firmware length mismatch')
        return len(raw),hashlib.sha256(raw).hexdigest()
    raise ValueError('stock firmware link depth exceeded')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--machine',required=True)
    p.add_argument('--artifacts',type=Path,required=True)
    p.add_argument('--associate',action='store_true')
    p.add_argument('--user-network',action='store_true',help='restricted native slirp DHCP, ICMP and loopback HTTP')
    p.add_argument('--reconnect',action='store_true',help='repeat native association and DHCP/HTTP')
    p.add_argument('--irq-trace',action='store_true')
    p.add_argument('--clock',choices=('host','icount1','icount2'),default='icount1')
    p.add_argument('--repo',type=Path,default=ROOT/'repo')
    a=p.parse_args()
    a.repo=a.repo.resolve()
    if a.user_network and not a.associate:p.error('--user-network needs --associate')
    if a.reconnect and not a.user_network:p.error('--reconnect needs --user-network')
    manifest=json.loads((a.repo/'machines'/a.machine/'machine.json').read_text())
    if manifest['model']!='remarkable-2':p.error('requires exact RM2 fixture')
    vendor=json.loads((a.repo/'firmware/versions/remarkable-2'/manifest['firmware_version']/'ci-vendor.json').read_text())
    rootfs=a.repo/'firmware/versions/remarkable-2'/manifest['firmware_version']/'rootfs.img'
    identities={name:stock_blob_identity(rootfs,'brcmfmac43455-sdio.'+suffix)
                for name,suffix in (('firmware','bin'),('clm','clm_blob'))}
    expected=vendor['xochitl_sha256']
    if not re.fullmatch('[0-9a-f]{64}',expected):p.error('invalid stock executable hash')
    with contextlib.ExitStack() as stack:
        tokens=[uuid.uuid4().hex for _ in range(2 if a.reconnect else 1)]
        requests=[]
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                token=self.path.removeprefix('/')
                if token not in tokens:self.send_error(404);return
                requests.append((token,self.client_address[0]))
                body=('rm2-lab-'+token).encode()
                self.send_response(200);self.send_header('Content-Length',str(len(body)))
                self.end_headers();self.wfile.write(body)
            def log_message(self,*_):pass
        if a.user_network:
            server=stack.enter_context(ThreadingHTTPServer(('127.0.0.1',0),Handler))
            worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
            stack.callback(worker.join,5);stack.callback(server.shutdown)
            network={'rm2_wifi_service_port':server.server_address[1]}
        else:
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
            network={'rm2_wifi_socket_port':port}
        with TabletVM(a.machine,repo=a.repo,artifacts=a.artifacts,timeout=1200,snapshot=True,
                      **network,allow_initial_reboot=True,clock=a.clock,rm2_wifi_identity=identities,rm2_wifi_irq_trace=a.irq_trace) as vm:
          with (contextlib.nullcontext() if a.user_network else socket.create_connection(('127.0.0.1',port),timeout=10)):
            vm.wait_guest(900)
            def checked(cmd,timeout=180):
                result=vm.guest_run(cmd,timeout=timeout)
                if result['returncode']:raise RuntimeError(result)
                return result['stdout']
            data={'model':'remarkable-2','firmware':manifest['firmware_version'],
                  'stock_xochitl_sha256':expected,'status':'failed'}
            try:
                checked(f"printf '%s  /usr/bin/xochitl\\n' {expected} | sha256sum -c -")
                checked("modprobe brcmfmac || test -d /sys/module/brcmfmac")
                data['sdio']=checked("for d in /sys/bus/sdio/devices/*; do test -e \"$d/vendor\" || continue; cat \"$d/vendor\" \"$d/device\"; done")
                data['firmware_files']=checked("find -L /lib/firmware/brcm -name '*43455*bin' -type f -exec sha256sum {} \\; 2>/dev/null | sort -u")
                import time
                deadline=time.monotonic()+100
                while time.monotonic()<deadline:
                    trace=(vm.artifacts/'qemu-stderr.log').read_text(errors='replace')
                    if 'bcm43455_clm_transfer' in trace or (trace.count('bcm4343w_power on=0')>1 and 'bcm43455_firmware_transfer' in trace):break
                    time.sleep(2)
                transfers=re.findall(r'bcm43455_firmware_transfer bytes=(\d+) sha256=([0-9a-f]{64})',trace)
                if not transfers:raise RuntimeError('no firmware transfer proof')
                matches=[{'bytes':int(n),'sha256':h} for n,h in transfers if (int(n),h)==identities['firmware'] and h in data['firmware_files']]
                if not matches:raise RuntimeError('firmware digest not matched to any stock bin, including aligned bus-length alternatives')
                data['firmware_transfers']=matches
                data['status']='exact-firmware-transferred'
                data['clm_files']=checked("find -L /lib/firmware/brcm -name '*43455*clm_blob' -type f -exec sha256sum {} \\; 2>/dev/null | sort -u")
                clm=re.findall(r'bcm43455_clm_transfer bytes=(\d+) sha256=([0-9a-f]{64})',trace)
                data['clm_transfers']=[{'bytes':int(n),'sha256':h} for n,h in clm if (int(n),h)==identities['clm'] and h in data['clm_files']]
                if not data['clm_transfers']:raise RuntimeError('CLM exact stock blob transfer not proven')
                vm.wait_guest_command("test -d /sys/class/net/wlan0",timeout=180)
                data['native_interface']=checked("ip link show wlan0")
                data['status']='probe-and-firmware-passed'
                if a.associate:
                    checked("ip link set wlan0 up; printf '%s\\n' 'ctrl_interface=/tmp/dot-wpa' 'network={' 'ssid=\"Kindle-QEMU\"' 'key_mgmt=NONE' '}' >/tmp/dot-rm2-wpa.conf; wpa_supplicant -B -Dnl80211 -iwlan0 -c/tmp/dot-rm2-wpa.conf -f/tmp/dot-wpa.log")
                    vm.wait_guest_command("wpa_cli -p /tmp/dot-wpa -i wlan0 status | grep -Fx wpa_state=COMPLETED",timeout=180)
                    data['association']=checked("wpa_cli -p /tmp/dot-wpa -i wlan0 status")
                    data['status']='association-passed'
                    if a.user_network:
                        def native_exchange(token):
                            # Use actual stock DHCP client; no guest static address.
                            result={'dhcp':checked('udhcpc -i wlan0 -q -n -t 5',timeout=180)}
                            result['network']=checked("ip -4 addr show dev wlan0; ip route show dev wlan0; ip -4 addr show dev wlan0 | grep -F '10.11.98.'")
                            result['ping']=checked('ping -I wlan0 -c 3 -W 5 10.11.98.2',timeout=180)
                            url='http://10.11.98.100:8080/'+token
                            result['http']=checked(f'if command -v curl >/dev/null; then curl -fsS --max-time 40 {url}; else wget -T 40 -qO- {url}; fi')
                            if result['http'].strip()!='rm2-lab-'+token:raise RuntimeError('wrong HTTP body')
                            return result
                        data['exchanges']=[native_exchange(tokens[0])]
                        if a.reconnect:
                            checked('wpa_cli -p /tmp/dot-wpa -i wlan0 disconnect | grep -Fx OK')
                            vm.wait_guest_command('wpa_cli -p /tmp/dot-wpa -i wlan0 status | grep -Fx wpa_state=DISCONNECTED',timeout=180)
                            checked('wpa_cli -p /tmp/dot-wpa -i wlan0 reconnect | grep -Fx OK')
                            vm.wait_guest_command('wpa_cli -p /tmp/dot-wpa -i wlan0 status | grep -Fx wpa_state=COMPLETED',timeout=180)
                            data['exchanges'].append(native_exchange(tokens[1]))
                        data['status']='network-pending-pcap'
            finally:
                data['native_driver_log']=vm.guest_run("dmesg | grep -Ei 'brcmf|mmc1|sdio' | tail -100",timeout=180)['stdout']
                (vm.artifacts/'rm2-wifi.json').write_text(json.dumps(data,indent=2)+'\n')
                print(json.dumps(data,indent=2),flush=True)
        if a.user_network:
            spec=importlib.util.spec_from_file_location('pcap',ROOT/'ci/check-network-pcap.py')
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            report=module.report(a.artifacts/'wifi.pcap')
            data['network_pcap']=report
            data['http_loopback_requests']=requests
            complete=sum(module.require_dhcp({'dhcp_transactions':{x:txn}},'10.11.98.0/24')
                         for x,txn in report['dhcp_transactions'].items())
            data['completed_dhcp_transactions']=complete
            if (complete<len(tokens)
                or report['icmp_roundtrips']<3*len(tokens)
                or requests!=[(t,'127.0.0.1') for t in tokens]):
                data['status']='packet-verification-failed'
                (a.artifacts/'rm2-wifi.json').write_text(json.dumps(data,indent=2)+'\n')
                raise RuntimeError('incomplete native isolated network proof')
            data['status']='native-network-passed'
            (a.artifacts/'rm2-wifi.json').write_text(json.dumps(data,indent=2)+'\n')
            print(json.dumps(data,indent=2),flush=True)
if __name__=='__main__':main()
