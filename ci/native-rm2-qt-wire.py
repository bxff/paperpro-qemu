#!/usr/bin/env python3
"""Original stock RM2 Qt6.8.2 registered wire types, no Weft/account/cloud.

The source-built opt-in helper queries actual Qt registries after startup.
Both exact original processes run in a disposable offline QEMU snapshot.
No signals are fabricated, no original executable modified, no vendor data
or private object payload is exported. This diagnostic is not a repaint test.
"""
import argparse,base64,gzip,hashlib,importlib.util,json,os,re,struct,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'ui-inspector')]
from tabletvm import TabletVM
from uart_client import BASE64_FUNCTIONS
def load(name):
    p=ROOT/'ci'/f'{name}.py';s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
native=load('native-ui-case');contract=load('qt-wire-query')
HELPER='/tmp/dot-qt-wire-query.so';MARKER='/tmp/dot-qt-wire-query-ready'
SERVICES={'xochitl':'/usr/bin/xochitl --system','rm-sync':'/usr/bin/rm-sync'}
OUTPUTS={s:f'/tmp/dot-qt-wire-{s}.txt' for s in SERVICES}
STOCK_XOCHITL_SHA='279b9dab3b1f2c2f7c2274c383a50831f20e0f3bb2e1aea36c96254ac7729112'
def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--machine',default='rm2-3271-first');p.add_argument('--helper',type=Path,required=True);p.add_argument('--artifacts',type=Path,required=True);p.add_argument('--repo',type=Path,default=ROOT/'repo');a=p.parse_args()
    raw=a.helper.read_bytes()
    native.helper_abi('remarkable-2',raw)
    if len(raw)>32768 or struct.unpack_from('<I',raw,36)[0]!=0x05000400:raise ValueError('unexpected exact ARMhf helper ABI')
    digest=hashlib.sha256(raw).hexdigest();out=a.artifacts.resolve()
    out.mkdir(parents=True,exist_ok=False)
    with TabletVM(a.machine,repo=a.repo,artifacts=out,snapshot=True,timeout=600,allow_initial_reboot=True,clock='icount1') as vm:
        c=lambda cmd,timeout=90:native.checked(vm,cmd,timeout)
        armed=False
        try:
            vm.wait_guest(300)
            vm.wait_guest_command('systemctl is-active xochitl.service rm-sync.service | grep -c ^active$',contains='2',timeout=180)
            c(f"test $(sha256sum /usr/bin/xochitl | cut -d' ' -f1) = {STOCK_XOCHITL_SHA}")
            c("test \"$(readlink /usr/lib/libQt6Core.so.6)\" = libQt6Core.so.6.8.2 && test \"$(readlink /usr/lib/libQt6DBus.so.6)\" = libQt6DBus.so.6.8.2")
            service_hash=c("sha256sum /usr/bin/rm-sync").split()[0]
            if not re.fullmatch('[0-9a-f]{64}',service_hash):raise ValueError('native rm-sync hash')
            for service,argv in SERVICES.items():
                start=c('systemctl show -p ExecStart --value '+service)
                if 'argv[]='+argv+' ;' not in start:raise ValueError('unrecognized stock process launch')
            paths=' '.join([HELPER,MARKER,HELPER+'.b64',*OUTPUTS.values()])
            c('test '+ ' && test '.join('! -e '+path for path in paths.split()))
            data=base64.b64encode(gzip.compress(raw,mtime=0)).decode('ascii')
            for i in range(0,len(data),500):c(f"umask 077; printf '%s' '{data[i:i+500]}' {'>' if i==0 else '>>'} {HELPER}.b64")
            c('umask 077; '+BASE64_FUNCTIONS+f"dot_b64d < {HELPER}.b64 | gzip -dc > {HELPER}; printf '%s  %s\\n' {digest} {HELPER} | sha256sum -c -")
            c('systemctl stop rm-sync.service xochitl.service',180);armed=True
            for service in SERVICES:
                dropin=f'/run/systemd/system/{service}.service.d/zz-qt-wire-query.conf'
                c(f"mkdir -p /run/systemd/system/{service}.service.d; test ! -e {dropin} && printf '[Service]\\nEnvironment=LD_PRELOAD={HELPER}\\n' > {dropin}")
            c('systemctl daemon-reload; systemctl start --no-block xochitl.service rm-sync.service')
            for s in SERVICES:
                vm.wait_guest_command(f'systemctl is-active {s}.service | grep -Fx active',contains='active',timeout=180)
                c(f"p=$(systemctl show -p MainPID --value {s}); test \"$p\" -gt 1 && grep -Fq {HELPER} /proc/$p/maps")
            vm.wait_guest_command('busctl --system status no.remarkable.sync >/dev/null',timeout=120)
            native.wait_stock_panel(vm,timeout=150,min_uptime=45)
            c(f'umask 077; touch {MARKER}')
            results={}
            for s,report in OUTPUTS.items():
                vm.wait_guest_command(f'grep -Fx END {report}',contains='END',timeout=90)
                results[s]=contract.parse(c(f'test $(wc -c < {report}) -le 2048 && cat {report}'))
            for s in SERVICES:c('systemctl is-active '+s+' | grep -Fx active')
            c(f"test $(sha256sum /usr/bin/xochitl | cut -d' ' -f1) = {STOCK_XOCHITL_SHA} && test $(sha256sum /usr/bin/rm-sync | cut -d' ' -f1) = {service_hash}")
            report={'model':'remarkable-2','firmware':'3.27.1.0','qt_version':'6.8.2','xochitl_sha256':STOCK_XOCHITL_SHA,'rm_sync_sha256':service_hash,'helper_sha256':digest,'scope':'actual stock original process Qt type registries; fixture preload diagnostic only; no signal sends or account','actual_stock_marshalling_registry':results,'abi_controls_pass':True}
            (out/'qt-wire-signatures.json').write_text(json.dumps(report,indent=2)+'\n')
            print(json.dumps(report,indent=2))
        finally:
            if vm.p.poll() is None:
                if armed:
                    vm.guest_run('systemctl stop rm-sync.service xochitl.service; rm -f /run/systemd/system/rm-sync.service.d/zz-qt-wire-query.conf /run/systemd/system/xochitl.service.d/zz-qt-wire-query.conf '+paths+'; systemctl daemon-reload',timeout=120)
                vm.shutdown(120)
if __name__=='__main__':main()
