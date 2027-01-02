#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Two exact original stock Move AW99703 gates; no proprietary artifacts."""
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
EXPECTED=[
    dict(stage='probe',gpio_enabled=True,brightness_code=0),
    dict(stage='write-1',gpio_enabled=True,brightness_code=1),
    dict(stage='write-515',gpio_enabled=True,brightness_code=515),
    dict(stage='write-1023',gpio_enabled=True,brightness_code=1023),
    dict(stage='write-0',gpio_enabled=True,brightness_code=0),
    dict(stage='unbind',gpio_enabled=False,brightness_code=2047),
    dict(stage='rebind-restored',gpio_enabled=True,brightness_code=0),
]


def main(a):
    if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('RUNNER_OS')!='Linux':
        raise SystemExit('only for disposable Linux GitHub Actions runner')
    temp=Path(os.environ['RUNNER_TEMP']).resolve()
    tree=a.qemu_tree.resolve()
    qemu=tree/'build-lab/qemu-system-aarch64'
    qemu_sha=common.sha(qemu)
    matrix=json.loads((tree/'tests/guest/evidence/imx93-matrix-2027-01-02.json').read_text())
    catalog={r['key']:r for r in matrix['include']}
    local=json.loads((tree/'tests/guest/evidence/imx93-stock-frontlight-representatives-2027-01-02.json').read_text())
    expected_identity={r['version']:{k:r[k] for k in ('original_swu_sha256','original_root_sha256','kernel_sha256','dtb_sha256')} for r in local['cases']}
    result={'scope':'two exact original Move direct-root stock frontlight driver/register parity; no physical illumination, authenticated boot, stock Xochitl or Weft claim',
            'qemu_sha256':qemu_sha,'cases':[]}
    for board,version,size,digest in common.CASES:
        if board!='chiappa':
            continue
        key=f'remarkable-production-image-{version}-{board}-public.swu'
        row={'board':board,'version':version,'original_swu_sha256':digest,'official_download':'not-run','result':'not-run'}
        result['cases'].append(row)
        r=catalog.get(key,{})
        if not r.get('archive_verified') or (r.get('device'),r.get('version'),r.get('size'),r.get('sha256'))!=(board,version,size,digest):
            row['result']='catalog-mismatch';continue
        if expected_identity.get(version,{}).get('original_swu_sha256')!=digest:
            row['result']='native-reference-identity-mismatch';continue
        phase='official-download'
        with tempfile.TemporaryDirectory(prefix='imx93-frontlight-native-',dir=temp) as name:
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
                rc=common.bounded([sys.executable,tree/'tests/guest/prepare-imx93-stock-fixture.py','--archive-root',archive,'--key',key,'--destination',fixture,'--fit-parser',HERE/'imx93-stock-dt-inventory.py','--debugfs',a.debugfs,'--swu',swu,'--ephemeral-hosted-runner'],root,240)
                if rc:raise RuntimeError('stock fixture preparation failed')
                swu.unlink()
                phase='native-frontlight'
                case=root/'case'
                cmd=[sys.executable,tree/'tests/guest/run-imx93-stock-frontlight.py','--archive-root',archive,'--key',key,'--fixture',fixture,'--qemu',qemu,'--qemu-sha256',qemu_sha,'--output',case,'--timeout',180]
                if version=='3.22.0.65':
                    cmd+=['--move-rev-d']
                rc=common.bounded(cmd,root,215)
                row['native_exit']=rc
                report=json.loads((case/'result.json').read_text())
                identity_ok=all(report.get(k)==v for k,v in expected_identity[version].items())
                row['exact_native_identity']=identity_ok
                observed=report.get('register_observations')
                parity=observed==EXPECTED
                row['register_parity']=parity
                if parity:
                    row['register_observations']=EXPECTED
                driver_ok=report.get('stock_driver')=='aw99703-bl'
                initial=report.get('initial_probe_count')
                reprobe=report.get('reprobe_count')
                reprobe_ok=(isinstance(initial,int) and isinstance(reprobe,int) and 0<initial<reprobe)
                row['original_driver']=driver_ok
                row['native_reprobe']=reprobe_ok
                if reprobe_ok:
                    row['initial_probe_count']=initial
                    row['reprobe_count']=reprobe
                row['max2047_default0']=(report.get('max_brightness'),report.get('original_brightness'))==(2047,0)
                row['result']='pass-exact-stock-diagnostic' if (
                    rc==0 and identity_ok and report.get('qemu_sha256')==qemu_sha and
                    (report.get('board'),report.get('version'))==(board,version) and
                    report.get('stock_frontlight')=='pass-exact-stock-diagnostic' and
                    parity and driver_ok and reprobe_ok and row['max2047_default0']) else 'native-gate-failed'
            except Exception as exc:
                row.update(result=phase+'-failed',failure_type=type(exc).__name__)
        print(json.dumps(row),flush=True)
    with a.output.open('x') as f:
        json.dump(result,f,indent=2);f.write('\n')
    return int(len(result['cases'])!=2 or any(r['result']!='pass-exact-stock-diagnostic' for r in result['cases']))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--qemu-tree',type=Path,required=True)
    p.add_argument('--debugfs',type=Path,default=Path('/usr/sbin/debugfs'))
    p.add_argument('--output',type=Path,required=True)
    sys.exit(main(p.parse_args()))
