#!/usr/bin/env python3
"""Original RM1 RNDIS regression over loopback-only emulated USB Ethernet."""
import argparse,hashlib,http.server,importlib.util,json,sys,threading,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from tabletvm import TabletVM
spec=importlib.util.spec_from_file_location('model_boot',ROOT/'ci/model-boot.py');model_boot=importlib.util.module_from_spec(spec);spec.loader.exec_module(model_boot)
PATH='/machine/soc/usb0';PAYLOAD=b'rm1-rndis-exact-payload\n';PROPS=('rndis-host-ready','rndis-host-phase','rndis-enumeration-stage','rndis-control-stage','rndis-guest-frames','rndis-host-frames','rndis-rejected-frames')
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--machine',required=True);p.add_argument('--firmware',required=True);p.add_argument('--artifacts',type=Path,required=True);p.add_argument('--reconnect',action='store_true');p.add_argument('--boot-timeout',type=int,default=110);a=p.parse_args()
 if not 30<=a.boot_timeout<=900:raise ValueError('bounded guest boot timeout required')
 repo=ROOT/'repo';manifest=json.loads((repo/'machines'/a.machine/'machine.json').read_text());v=json.loads((repo/'firmware/versions/remarkable-1'/a.firmware/'ci-vendor.json').read_text());digest=v['xochitl_sha256']
 if manifest['model']!='remarkable-1' or manifest['firmware_version']!=a.firmware or v['model']!='remarkable-1' or v['version']!=a.firmware:raise ValueError('exact RM1 identity mismatch')
 events=[]
 class Handler(http.server.BaseHTTPRequestHandler):
  def do_GET(self):
   if self.path!='/native-rndis':self.send_error(404);return
   events.append(self.path);self.send_response(200);self.send_header('Content-Length',str(len(PAYLOAD)));self.end_headers();self.wfile.write(PAYLOAD)
  def log_message(self,*_):pass
 server=http.server.HTTPServer(('127.0.0.1',0),Handler);worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
 a.artifacts.mkdir(parents=True,exist_ok=True);result={'status':'failed','model':'remarkable-1','firmware':a.firmware,'original_sha256':v['sha256'],'stock_xochitl_sha256':digest,'scope':'isolated native RNDIS control, ARP/ICMP and real guest HTTP (not physical latency)'}
 try:
  with TabletVM(a.machine,repo=repo,artifacts=a.artifacts,timeout=a.boot_timeout+180,snapshot=True,allow_initial_reboot=True,rm1_usb_rndis_forwards=[(8081,server.server_port)]) as vm:
   def checked(cmd,timeout=30):return model_boot.checked(vm,cmd,timeout)
   def qom():return {key:vm.request('qom-get',{'path':PATH,'property':key}) for key in PROPS}
   def active():
    vm.wait_guest_command('test "$(cat /sys/class/udc/ci_hdrc.0/state)" = configured && test "$(cat /sys/class/net/usb0/carrier)" = 1 && ip -4 addr show dev usb0 | grep -F "10.11.99.1/29" && systemctl is-active busybox-udhcpd@usb0.service',timeout=45)
    state=qom();assert state['rndis-host-ready'] is True and state['rndis-host-phase']==6 and state['rndis-enumeration-stage']==5 and state['rndis-control-stage']==0,state
    return state
   def packets():
    before=qom();n=len(events);ping=checked('ping -I usb0 -c 3 -W 2 10.11.99.2');assert '3 packets received' in ping and '0% packet loss' in ping,ping
    body=checked('wget -q -O - http://10.11.99.6:8081/native-rndis');assert body.encode()+b'\n'==PAYLOAD and len(events)==n+1,body
    after=qom();assert after['rndis-guest-frames']>before['rndis-guest-frames'] and after['rndis-host-frames']>before['rndis-host-frames'] and after['rndis-rejected-frames']==0,after
    return {'ping':ping,'payload_sha256':hashlib.sha256(PAYLOAD).hexdigest(),'qom_before':before,'qom_after':after}
   t=time.monotonic();vm.wait_guest(a.boot_timeout);result['guest_ready_seconds']=time.monotonic()-t;result['identity']=checked(model_boot.identity_command('remarkable-1',a.firmware,digest,v));vm.wait_guest_command('systemctl is-active xochitl',contains='active',timeout=30)
   result['native_initial']=active();result['network_initial']=packets()
   if a.reconnect:
    vm.request('set_link',{'name':'rm1-rndis','up':False});vm.wait_guest_command('test "$(cat /sys/class/net/usb0/carrier)" = 0',timeout=30)
    result['disconnected']=qom();assert not result['disconnected']['rndis-host-ready']
    vm.request('set_link',{'name':'rm1-rndis','up':True});result['reconnected']=active();result['network_reconnected']=packets()
   result['status']='passed';print(json.dumps(result,indent=2))
 except Exception as exc:result['error']=str(exc);raise
 finally:
  (a.artifacts/'rm1-rndis.json').write_text(json.dumps(result,indent=2)+'\n');server.shutdown();server.server_close();worker.join(2)
if __name__=='__main__':main()
