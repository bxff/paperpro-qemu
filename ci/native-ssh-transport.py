#!/usr/bin/env python3
"""Authenticate to a disposable genuine stock guest over loopback USB Ethernet.

No physical tablet credentials, no password login, no public listener. The
snapshot receives an ephemeral authorized key and fresh Dropbear host key.
"""
import argparse
import json
from pathlib import Path
import shlex
import socket
import subprocess
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from tabletvm import TabletVM,MODELS

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--machine',required=True);p.add_argument('--firmware',required=True)
    p.add_argument('--model',choices=MODELS,default='remarkable-paper-pro')
    p.add_argument('--artifacts',type=Path,required=True)
    p.add_argument('--weft-host',type=Path);p.add_argument('--weft-arm',type=Path)
    p.add_argument('--repo',type=Path,default=ROOT/'repo');a=p.parse_args()
    a.repo=a.repo.resolve()
    if bool(a.weft_host)!=bool(a.weft_arm):p.error('provide both pinned Weft binaries or neither')
    if a.model=='remarkable-2' and a.weft_host:p.error('ARMv7 Weft qualification is a separate fixture')
    out=a.artifacts.resolve();out.mkdir(parents=True,exist_ok=False)
    f=a.repo/'firmware/versions'/a.model/a.firmware
    manifest=json.loads((f/'ci-vendor.json').read_text());machine=json.loads((a.repo/'machines'/a.machine/'machine.json').read_text())
    assert machine['firmware_version']==a.firmware and machine['model']==a.model
    fixtures=f/'peripheral-fixtures';results=[]
    def record(name,passed=True):
        results.append({'name':name,'passed':passed});print(name,flush=True)
        (out/'results.json').write_text(json.dumps({'status':'in_progress' if passed else 'fail','model':a.model,'firmware':a.firmware,'steps':results},indent=2)+'\n')
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    try:
        with tempfile.TemporaryDirectory(prefix='paperpro-ssh-') as d:
            directory=Path(d);key=directory/'id_lab';known=directory/'known_hosts'
            subprocess.run(['ssh-keygen','-q','-t','ed25519','-N','','-f',str(key)],check=True,capture_output=True)
            pub=key.with_suffix('.pub').read_text().split()[:2]
            assert pub[0]=='ssh-ed25519'
            if a.model=='remarkable-2':
                transport=dict(rm2_usb_ssh_port=port)
            else:
                transport=dict(usb=True,ssh_forward=port,pcba_revision=manifest['pcba_revision'],
                    panel_firmware=fixtures/'cumulus_bridge.bit',elan_update=fixtures/'elants_spi.bin',
                    nfc_update=fixtures/'ctn730.fw',bt_firmware=fixtures/'uartspi_n61x_v1.bin.se')
            with TabletVM(a.machine,repo=a.repo,snapshot=True,
                artifacts=out,timeout=3000,allow_initial_reboot=True,**transport) as vm:
                vm.wait_guest(timeout=1500);record('stock guest booted')
                vm.wait_guest_command('systemctl is-active xochitl | grep -Fx active',timeout=900)
                vm.wait_guest_command('test "$(cat /sys/class/udc/ci_hdrc.0/state)" = configured',timeout=600)
                if a.model=='remarkable-2':
                    vm.wait_guest_command("ip -4 addr show dev usb1 | grep -F '10.11.99.1/27'",timeout=300)
                    check=vm.guest_run('ping -I usb1 -c 3 -W 3 10.11.99.2',timeout=180)
                else:
                    check=vm.guest_run('ip link set usb1 up && ip address replace 10.11.99.1/29 dev usb1 && ping -I usb1 -c 3 -W 3 10.11.99.2',timeout=180)
                assert check['returncode']==0 and ('3 packets received' in check['stdout'] or '3 received' in check['stdout']);record('stock USB Ethernet ready')
                # This is a new disposable guest key, not a replacement of
                # any key belonging to the actual physical device.
                cmd=('set -e; h=$(awk -F: \'$1=="root"{print $6;exit}\' /etc/passwd); test "$h" = /home/root; '
                     'umask 077; mkdir -p "$h/.ssh"; chmod go-w "$h"; chmod 700 "$h/.ssh"; chown root:root "$h" "$h/.ssh"; '
                     'printf "%s\\n" '+shlex.quote(' '.join(pub))+' > "$h/.ssh/authorized_keys"; chmod 600 "$h/.ssh/authorized_keys"; chown root:root "$h/.ssh/authorized_keys"; '
                     'command -v dropbear; command -v dropbearkey; '
                     'dropbearkey -t ed25519 -f /tmp/paperpro-lab-hostkey; '
                     'dropbear -E -s -g -p 10.11.99.1:2222 -r /tmp/paperpro-lab-hostkey -P /tmp/paperpro-lab-sshd.pid; '
                     'dropbearkey -y -f /tmp/paperpro-lab-hostkey')
                got=vm.guest_run(cmd,timeout=300)
                assert got['returncode']==0,got['stdout']
                host=[line.split()[:2] for line in got['stdout'].splitlines() if line.startswith('ssh-ed25519 ')]
                assert len({tuple(x) for x in host})==1,got['stdout']
                known.write_text(f'[127.0.0.1]:{port} '+ ' '.join(host[0])+'\n');record('ephemeral stock Dropbear key pinned from UART')
                args=['ssh','-F','/dev/null','-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes','-o',f'UserKnownHostsFile={known}','-o','GlobalKnownHostsFile=/dev/null','-o','ConnectTimeout=20','-i',str(key),'-p',str(port),'root@127.0.0.1']
                command='uname -m; systemctl is-active xochitl; sha256sum /usr/bin/xochitl'
                result=subprocess.run([*args,command],capture_output=True,text=True,timeout=90)
                assert result.returncode==0,(result.returncode,result.stderr)
                assert result.stdout.splitlines()[:2]==['armv7l' if a.model=='remarkable-2' else 'aarch64','active'],result.stdout
                assert result.stdout.splitlines()[2].split()[0]==manifest['xochitl_sha256'],result.stdout
                record('authenticated host SSH reached original stock guest')
                # A different identity must be refused; no password fallback.
                wrong=directory/'wrong';subprocess.run(['ssh-keygen','-q','-t','ed25519','-N','','-f',str(wrong)],check=True,capture_output=True)
                wrong_args=[str(wrong) if x==str(key) else x for x in args]
                denied=subprocess.run([*wrong_args,'true'],capture_output=True,text=True,timeout=90)
                assert denied.returncode==255 and 'Permission denied' in denied.stderr,denied.stderr
                record('unapproved key rejected')
                if a.weft_host:
                    import importlib.util
                    spec=importlib.util.spec_from_file_location('weft_ui',ROOT/'ci'/'weft-native-ui-transport.py')
                    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
                    module.exercise(vm,directory,key,known,port,a.weft_host.resolve(),a.weft_arm.resolve(),out/'weft-ui',record)
                vm.shutdown(timeout=240);record('guest shut down cleanly')
            (out/'results.json').write_text(json.dumps({'status':'pass','model':a.model,'firmware':a.firmware,'steps':results},indent=2)+'\n')
    except Exception:
        record('failure',False);raise

if __name__=='__main__':main()
