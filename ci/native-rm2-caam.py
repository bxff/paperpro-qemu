#!/usr/bin/env python3
"""Isolated opt-in RM2 CAAM register/DMA test with public vectors.

Does not claim secure provisioning, hardware-backed identity or all CAAM opcodes.
"""
import argparse
import base64
import gzip
import hashlib
import hmac
import json
from pathlib import Path
import re
import shlex
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tabletvm import TabletVM
BASE = 0x30900000
RAM = 0x81000000


def qtest(machine, repo, artifacts):
    args = shlex.split(subprocess.check_output(
        ['./eink','run',machine,'--headless','--dry-run'], cwd=repo,text=True))
    for flag in ('-accel','-icount'):
        if flag in args:
            i=args.index(flag);del args[i:i+2]
    args[args.index('-serial')+1]='none'
    args[args.index('-machine')+1]+=',caam=on'
    args+=['-accel','qtest','-qtest','stdio','-monitor','none','-snapshot']
    results=[]
    with (artifacts/'qtest.log').open('w') as log:
        p=subprocess.Popen(args,cwd=repo,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,text=True)
        try:
            events=[]
            def command(s):
                p.stdin.write(s+'\n');p.stdin.flush()
                while True:
                    line=p.stdout.readline()
                    if not line:raise RuntimeError('qtest stopped: '+s)
                    if line.startswith('OK'):return line.split()[1:]
                    if line.startswith('IRQ '):events.append(line.strip())
                    if line.startswith('FAIL'):raise RuntimeError(line)
            def read(addr):return int(command(f'readl {addr:#x}')[0],16)
            def write(addr,v):command(f'writel {addr:#x} {v:#x}')
            def write_bytes(addr,data):command(f'write {addr:#x} {len(data)} 0x{data.hex()}')
            def read_bytes(addr,size):return bytes.fromhex(command(f'read {addr:#x} {size}')[0].removeprefix('0x'))
            assert read(BASE+0xff8)==0x0a160300 and read(BASE+0xffc)==0
            assert read(BASE+0xfe4)>>24==8
            assert read(BASE+0xff0)>>28==3
            assert read(BASE+0x6c0)&(1<<30)==0
            write(BASE+0x6c0,0xffffffff);assert read(BASE+0x6c0)&(1<<30)==0
            write(BASE+0xff8,0);assert read(BASE+0xff8)==0x0a160300
            assert read(BASE+0xfd8)==read(BASE+0xfdc)==0
            command('irq_intercept_in /machine/soc/gpcv2')
            for ring,irq in enumerate((105,106,114)):
                base=BASE+(ring+1)*0x1000
                def reset():
                    write(base+0x6c,1);assert read(base+0x4c)&12==8
                    write(base+0x6c,1);assert read(base+0x4c)==0
                    write(base+4,RAM);write(base+0xc,4)
                    write(base+0x24,RAM+0x1000);write(base+0x2c,4)
                def job(words,data,want,expected_status=0):
                    reset()
                    if data:write_bytes(RAM+0x3000,data)
                    write_bytes(RAM+0x4000,b'\x5a'*64)
                    header=0xb0800000 | (len(words)+1)
                    write_bytes(RAM+0x2000,struct.pack('<'+'I'*(len(words)+1),header,*words))
                    write(RAM,RAM+0x2000);write(base+0x1c,1)
                    assert read(base+0x3c)==1
                    desc,status=struct.unpack('<II',read_bytes(RAM+0x1000,8))
                    assert desc==RAM+0x2000 and status==expected_status,(hex(status),len(words))
                    assert events[-1]==f'IRQ raise {irq}',events[-4:]
                    if want is not None:assert read_bytes(RAM+0x4000,len(want))==want
                    if expected_status:assert read_bytes(RAM+0x4000,64)==b'\x5a'*64
                    write(base+0x34,1);write(base+0x4c,1)
                    assert events[-1]==f'IRQ lower {irq}'
                    assert read(base+0x3c)==0
                data=b'abc'
                job([0x8443000c,0x24100003,RAM+0x3000,0x54200020,RAM+0x4000],data,hashlib.sha256(data).digest())
                results.append({'ring':ring,'sha256_abc':'pass','irq':irq})
                # NIST AES-128 ECB FIPS197 worked example.
                key=bytes.fromhex('000102030405060708090a0b0c0d0e0f')
                plaintext=bytes.fromhex('00112233445566778899aabbccddeeff')
                cipher=bytes.fromhex('69c4e0d86a7b0430d8cdb78070b4c55a')
                job([0x02800010,*struct.unpack('<IIII',key),0x8210040d,0x22100010,RAM+0x3000,0x60300010,RAM+0x4000],plaintext,cipher)
                results[-1]['aes128_ecb']='pass'
                key=b'\x0b'*20;data=b'Hi There'
                job([0x04800014,*struct.unpack('<IIIII',key),0x8443001c,0x24100008,RAM+0x3000,0x54200020,RAM+0x4000],data,hmac.digest(key,data,'sha256'))
                results[-1]['hmac_sha256']='pass'
                job([0x800d0002,0x54200020,RAM+0x4000],b'',None,0x40000004)
                job([0x86140000],b'',None,0x40000004)
                job([0x80500000],b'',None,0x40000004)
                job([0x82501000,0x60300020,RAM+0x4000],b'',None,0x40000004)
                results[-1]['unsupported_secure_requests']='rejected; output unchanged'
            write(BASE+0x4000+4,RAM);assert read(BASE+0x4000+4)==0
            for flag in (1<<28,1<<31):
                for ring in range(3):write(BASE+(ring+1)*0x1000+4,RAM)
                write(BASE+4,flag)
                assert not read(BASE+4)&flag
                for ring in range(3):assert read(BASE+(ring+1)*0x1000+4)==0
                assert read(BASE+0xff8)==0x0a160300
                assert not read(BASE+0x6c0)&(1<<30)
            return {'id':'0x0a16030000000000','era':8,'rings':results,'ring3_absent':True,'software_and_dma_reset':True}
        finally:
            p.terminate()
            try:p.wait(timeout=10)
            except subprocess.TimeoutExpired:p.kill();p.wait()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--machine',required=True);p.add_argument('--repo',type=Path,default=ROOT/'repo')
    p.add_argument('--artifacts',type=Path,required=True)
    p.add_argument('--stock',action='store_true')
    p.add_argument('--guest-ready-timeout',type=int,default=240)
    helpers=p.add_mutually_exclusive_group()
    helpers.add_argument('--sha256-helper',type=Path)
    helpers.add_argument('--aes-helper',type=Path)
    a=p.parse_args()
    manifest=json.loads((a.repo/'machines'/a.machine/'machine.json').read_text())
    if manifest['model']!='remarkable-2':raise ValueError('RM2 required')
    a.artifacts.mkdir(parents=True,exist_ok=True)
    result=qtest(a.machine,a.repo,a.artifacts)
    if a.stock:
        with TabletVM(a.machine,repo=a.repo,artifacts=a.artifacts/'stock',snapshot=True,rm2_caam=True) as vm:
            try:vm.wait_guest(a.guest_ready_timeout)
            except TimeoutError:
                result['stock_boot']='timeout'
                result['qmp_status']=vm.status()
                try:result['cpu_registers']=vm.request('human-monitor-command', {'command-line':'info registers'})
                except Exception as e:result['register_error']=str(e)
                (a.artifacts/'caam.json').write_text(json.dumps(result,indent=2)+'\n')
                raise
            def checked(cmd,timeout=90):
                r=vm.guest_run(cmd,timeout=timeout)
                if r['returncode']:raise RuntimeError(str(r))
                return r['stdout']
            checked('systemctl stop remarkable-enable-slumber.timer remarkable-enable-slumber.service 2>/dev/null || true; if test -w /sys/power/autosleep; then echo off > /sys/power/autosleep; fi')
            result['stock_probe']=checked("dmesg | grep -i -E 'caam|job ring'; grep -B1 -A1 -i caam /proc/crypto || true")
            result['stock_driver_sha256_available']=bool(re.search(r'^driver\s*:\s*sha256-caam\s*$',result['stock_probe'],re.M))
            # Save the verified native registration even if a later UART transfer fails.
            (a.artifacts/'caam.json').write_text(json.dumps(result,indent=2)+'\n')
            result['stock_driver_aes_available']=bool(re.search(r'^driver\s*:\s*ecb-aes-caam\s*$',result['stock_probe'],re.M))
            helper=a.aes_helper or a.sha256_helper
            algorithm='aes' if a.aes_helper else 'sha256'
            if helper is not None and result['stock_driver_'+algorithm+'_available']:
                raw=helper.read_bytes()
                if len(raw)>65536 or raw[:5]!=b'\x7fELF\x01':raise ValueError('expected own ARM32 ELF helper')
                compress=vm.guest_run('command -v gzip')['returncode']==0
                b64=base64.b64encode(gzip.compress(raw,mtime=0) if compress else raw).decode()
                cleanup='rm -f /tmp/dot-caam-kat.b64 /tmp/dot-caam-kat /tmp/dot-caam-kat.chunk'
                checked(cleanup)
                try:
                    for i in range(0,len(b64),128):
                        chunk=b64[i:i+128];digest=hashlib.sha256(chunk.encode()).hexdigest()
                        # Verify each complete UART chunk before appending; no
                        # duplicate append on retry if transmission corrupts.
                        cmd=(f"umask 077; printf '%s' '{chunk}' > /tmp/dot-caam-kat.chunk; "
                             f"printf '%s  /tmp/dot-caam-kat.chunk\\n' '{digest}' | sha256sum -c -")
                        for attempt in range(3):
                            if vm.guest_run(cmd)['returncode']==0:break
                        else:raise RuntimeError('UART chunk integrity failure')
                        checked('cat /tmp/dot-caam-kat.chunk >> /tmp/dot-caam-kat.b64')
                    decode="(if command -v base64 >/dev/null; then base64 -d; else openssl base64 -d -A; fi) < /tmp/dot-caam-kat.b64"
                    if compress:decode+=' | gzip -dc'
                    checked(decode+' > /tmp/dot-caam-kat && chmod 700 /tmp/dot-caam-kat')
                    digest=hashlib.sha256(raw).hexdigest()
                    checked(f"printf '%s  /tmp/dot-caam-kat\\n' {digest} | sha256sum -c -")
                    result['stock_'+algorithm+'_helper_sha256']=digest
                    trace=vm.artifacts/'qemu-stderr.log';before=trace.stat().st_size
                    result['stock_'+algorithm+'_kat']=vm.guest_run('/tmp/dot-caam-kat',timeout=45)['returncode']
                    with trace.open('rb') as stream:
                        stream.seek(before);recent=stream.read().decode(errors='replace')
                    result['stock_'+algorithm+'_descriptor_results']=re.findall(r'imx_caam_result ring=(\d+) status=(0x[0-9a-f]+)',recent)
                    result['stock_'+algorithm+'_descriptor_commands']=re.findall(r'imx_caam_command index=(\d+) command=(0x[0-9a-f]+)',recent)
                except Exception as e:
                    result['stock_'+algorithm+'_kat']='not_run_or_transport_failed'
                    result['stock_'+algorithm+'_transfer_error']=str(e)
                    (a.artifacts/'caam.json').write_text(json.dumps(result,indent=2)+'\n')
                    raise
                finally:checked(cleanup)
    (a.artifacts/'caam.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
