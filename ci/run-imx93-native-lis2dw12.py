#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Three exact official stock digital accelerometer qualification gates.

Only default watermark1; older Move single and two Pure explicit multi.
No model-default change, physical calibration or full stock UI claim.
No proprietary payload/trace leaves temporary runner storage.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('representatives',HERE/'run-imx93-native-representatives.py')
common=importlib.util.module_from_spec(spec)
spec.loader.exec_module(common)
A=[8192,-4096,16384]
B=[-8192,4096,-16384]


def main(a):
    if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('RUNNER_OS')!='Linux':
        raise SystemExit('only disposable Linux GitHub Actions runner')
    temp=Path(os.environ['RUNNER_TEMP']).resolve()
    tree=a.qemu_tree.resolve()
    qemu=tree/'build-lab/qemu-system-aarch64'
    qemu_sha=common.sha(qemu)
    matrix=json.loads((tree/'tests/guest/evidence/imx93-matrix-2027-01-02.json').read_text())
    catalog={r['key']:r for r in matrix['include']}
    local=json.loads((tree/'tests/guest/evidence/imx93-stock-lis2dw12-representatives-2027-01-02.json').read_text())
    expected={(r['board'],r['version']):r for r in local['cases']}
    result={'scope':'three exact original direct-root digital sensor watermark1 gates, older Move single, Pure explicit multi; no physical or authenticated UI claim',
            'qemu_sha256':qemu_sha,'cases':[]}
    for board,version,size,digest in common.CASES:
        if (board,version) not in expected:
            continue
        reference=expected[board,version]
        mode='single' if board=='chiappa' else 'multi'
        key=f'remarkable-production-image-{version}-{board}-public.swu'
        row={'board':board,'version':version,'original_swu_sha256':digest,
             'watermark':1,'tcg_threads':mode,'official_download':'not-run','result':'not-run'}
        result['cases'].append(row)
        r=catalog.get(key,{})
        if not r.get('archive_verified') or (r.get('device'),r.get('version'),r.get('size'),r.get('sha256'))!=(board,version,size,digest):
            row['result']='catalog-mismatch';continue
        if (reference.get('original_swu_sha256'),reference.get('watermark'),reference.get('tcg_threads'))!=(digest,1,mode):
            row['result']='native-reference-identity-mismatch';continue
        phase='official-download'
        with tempfile.TemporaryDirectory(prefix='imx93-lis2dw12-native-',dir=temp) as name:
            root=Path(name)
            try:
                swu=root/'original.swu'
                common.download(swu,key,size,digest)
                row['official_download']='exact-pass'
                phase='prepare'
                archive=root/'archive';archive.mkdir()
                record={k:r[k] for k in ('device','version','channel','size','sha256')}
                record.update(status='verified',format='swu')
                (archive/'manifest.json').write_text(json.dumps({'objects':{key:record}}))
                fixture=root/'fixture'
                rc=common.bounded([sys.executable,tree/'tests/guest/prepare-imx93-stock-fixture.py',
                    '--archive-root',archive,'--key',key,'--destination',fixture,
                    '--fit-parser',HERE/'imx93-stock-dt-inventory.py','--debugfs',a.debugfs,
                    '--swu',swu,'--ephemeral-hosted-runner'],root,240)
                if rc:raise RuntimeError('stock fixture preparation failed')
                swu.unlink()
                phase='native-lis2dw12'
                case=root/'case'
                cmd=[sys.executable,tree/'tests/guest/run-imx93-stock-lis2dw12.py',
                     '--archive-root',archive,'--key',key,'--fixture',fixture,'--qemu',qemu,
                     '--qemu-sha256',qemu_sha,'--output',case,'--timeout',180,
                     '--watermark',1,'--tcg-threads',mode]
                rc=common.bounded(cmd,root,215)
                row['native_exit']=rc
                report=json.loads((case/'result.json').read_text())
                diagnostic=report.get('diagnostic')
                if isinstance(diagnostic,dict):
                    # Only allow known fixed stage/marker names, bounded counts and booleans.
                    allowed_stages={'boot','tcg-mode','initial-stimulus','direct','trace-setup','buffer-enable','first-capture','first-trace-stop','first-sample-check','second-stimulus','second-capture','second-sample-check','timestamp-check','irq-and-restore','direct-recovery','complete'}
                    allowed_markers={'IIO_READY','DIRECT_A','TEMP_RAW','IIO_SCALE','DIRECT_FS4','IIO_SCALE_RESTORED','IIO_TRACE_AVAILABLE','IIO_IRQ_BEFORE','IIO_SCAN','IIO_BUFFER_ENABLED','IIO_TRACE_END','IIO_A_BYTES','IIO_B_BYTES','IIO_IRQ_AFTER','IIO_BUFFER_RESTORED','DIRECT_RECOVERY'}
                    allowed_kinds={'none','marker-deadline','guest-output-ended','capture-base64-invalid','capture-partial-size','assertion-or-rpc','exception'}
                    clean={}
                    for k,allowed in [('stage',allowed_stages),('waiting_marker',allowed_markers),('last_marker',allowed_markers),('failure_kind',allowed_kinds),('exception_type',{'RuntimeError','ValueError','OSError','BrokenPipeError','TimeoutError','Error','KeyError','JSONDecodeError'})]:
                        if isinstance(diagnostic.get(k),str) and diagnostic[k] in allowed:clean[k]=diagnostic[k]
                    for k in ('stage_elapsed_ms','total_elapsed_ms','irq_before','irq_after','IIO_A_capture_bytes','IIO_B_capture_bytes','second_a','second_b','second_other','second_a_after_b'):
                        if type(diagnostic.get(k)) is int and 0<=diagnostic[k]<=2**31-1:clean[k]=diagnostic[k]
                    for k in ('i2c_trace_available','guest_exited_before_cleanup'):
                        if type(diagnostic.get(k)) is bool:clean[k]=diagnostic[k]
                    row['diagnostic']=clean
                identity=all(report.get(k)==reference[k] for k in
                             ('original_swu_sha256','original_root_sha256','kernel_sha256','dtb_sha256'))
                row['exact_native_identity']=identity
                row['mode_verified']=(report.get('tcg_threads'),report.get('cpu_count'),report.get('distinct_host_vcpu_threads'))==(mode,3,1 if mode=='single' else 3)
                row['original_driver']=(report.get('driver')=='st_lis2dw12_i2c' and
                    report.get('accel_name')=='lis2dw12_accel' and report.get('temp_name')=='lis2dw12_temp')
                row['direct_parity']=(report.get('direct_a')==A and report.get('direct_fs4')==[4096,-2048,8192] and report.get('temp_raw')==16)
                first,second=report.get('first_native_xyz'),report.get('second_native_xyz')
                row['first12_exact']=first==[A]*12
                row['second24_order_exact']=isinstance(second,list) and len(second)==24 and all(v in (A,B) for v in second) and second.count(B)>=8 and second==[A]*second.count(A)+[B]*second.count(B)
                if row['second24_order_exact']:
                    row['native_samples_after_change_a']=second.count(A);row['native_samples_after_change_b']=second.count(B)
                before,after=report.get('native_irq_before'),report.get('native_irq_after')
                row['actual_irq_advanced']=isinstance(before,int) and isinstance(after,int) and 0<=before<after
                if row['actual_irq_advanced']:
                    row['native_irq_before']=before;row['native_irq_after']=after
                row['timestamp_parity']=report.get('native_timestamps_monotonic') is True
                row['scan_format']=report.get('native_scan_format')==['le:s14/16>>2']*3+['le:s64/64>>0']
                row['restored_and_direct_recovery']=report.get('native_buffer_restored') is True and report.get('direct_recovery')==A
                row['result']='pass-exact-stock-diagnostic' if (rc==0 and identity and
                    report.get('qemu_sha256')==qemu_sha and (report.get('board'),report.get('version'))==(board,version) and
                    report.get('watermark')==1 and report.get('stock_iio_direct')=='pass-exact-stock-diagnostic' and
                    report.get('stock_iio_fifo')=='pass-exact-stock-diagnostic' and all(row[k] for k in
                    ('mode_verified','original_driver','direct_parity','first12_exact','second24_order_exact','actual_irq_advanced',
                     'timestamp_parity','scan_format','restored_and_direct_recovery'))) else 'native-gate-failed'
            except Exception as exc:
                row.update(result=phase+'-failed',failure_type=type(exc).__name__)
        print(json.dumps(row),flush=True)
    with a.output.open('x') as f:
        json.dump(result,f,indent=2);f.write('\n')
    return int(len(result['cases'])!=3 or any(r['result']!='pass-exact-stock-diagnostic' for r in result['cases']))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--qemu-tree',type=Path,required=True)
    p.add_argument('--debugfs',type=Path,default=Path('/usr/sbin/debugfs'))
    p.add_argument('--output',type=Path,required=True)
    sys.exit(main(p.parse_args()))
