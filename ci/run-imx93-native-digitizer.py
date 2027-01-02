#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Two original stock direct-root ELAN native gates; no proprietary artifacts."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('representatives',HERE/'run-imx93-native-representatives.py')
common=importlib.util.module_from_spec(spec);spec.loader.exec_module(common)
FIRMWARE={
    'chiappa':('elants_spi.bin','b8bab9de0df9c643621be333ed7b20e2f8fab6831a6dd6891b534757f0466ab7'),
    'tatsu':('elants_spi_d1he_lt.bin','3ac05f9fcfff16420028c99ea50108b31f4e79b3f121e33fdaeae5ed3788698a'),
}

def main(a):
    if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('RUNNER_OS')!='Linux':
        raise SystemExit('only use in disposable Linux GitHub Actions runner')
    temp=Path(os.environ['RUNNER_TEMP']).resolve()
    tree=a.qemu_tree.resolve(); qemu=tree/'build-lab/qemu-system-aarch64'
    matrix=json.loads((tree/'tests/guest/evidence/imx93-matrix-2027-01-02.json').read_text())
    catalog={r['key']:r for r in matrix['include']}
    result={'scope':'exact current original stock direct-root ELAN evdev; no stock Xochitl, secure boot, factory calibration, firmware upgrade or MCU executable claim','qemu_sha256':common.sha(qemu),'cases':[]}
    for board,version,size,digest in common.CASES:
        if version!='3.29.1.0':continue
        filename,firmware_sha=FIRMWARE[board]
        key=f'remarkable-production-image-{version}-{board}-public.swu'
        row={'board':board,'version':version,'original_swu_sha256':digest,'digitizer_firmware_sha256':firmware_sha,'official_download':'not-run','result':'not-run'}
        result['cases'].append(row)
        r=catalog.get(key,{})
        if not r.get('archive_verified') or (r.get('device'),r.get('version'),r.get('size'),r.get('sha256'))!=(board,version,size,digest):
            row['result']='catalog-mismatch';continue
        phase='official-download'
        with tempfile.TemporaryDirectory(prefix='imx93-elan-native-',dir=temp) as name:
            root=Path(name)
            try:
                swu=root/'original.swu'; common.download(swu,key,size,digest)
                row['official_download']='exact-pass';phase='prepare'
                archive=root/'archive';archive.mkdir()
                record={k:r[k] for k in ('device','version','channel','size','sha256')}
                record.update(status='verified',format='swu')
                (archive/'manifest.json').write_text(json.dumps({'objects':{key:record}}))
                fixture=root/'fixture'
                rc=common.bounded([sys.executable,tree/'tests/guest/prepare-imx93-stock-fixture.py','--archive-root',archive,'--key',key,'--destination',fixture,'--fit-parser',HERE/'imx93-stock-dt-inventory.py','--debugfs',a.debugfs,'--swu',swu,'--ephemeral-hosted-runner'],root,240)
                if rc:raise RuntimeError('stock fixture preparation failed')
                swu.unlink();phase='digitizer-firmware'
                firmware=root/'digitizer.private'
                subprocess.run([str(a.debugfs),'-R',f'dump /lib/firmware/{filename} {firmware}',str(fixture/'direct-card.img')],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                if firmware.stat().st_size!=130020 or common.sha(firmware)!=firmware_sha:raise RuntimeError('stock digitizer firmware mismatch')
                phase='native-evdev';case=root/'case'
                cmd=[sys.executable,tree/'tests/guest/run-imx93-stock-digitizer.py','--board',board,'--qemu',qemu,'--kernel',fixture/'kernel.img','--dtb',fixture/'stock.dtb','--card',fixture/'direct-card.img','--firmware',firmware,'--firmware-sha256',firmware_sha,'--output',case,'--timeout',180]
                if (fixture/'nfc.private').is_file():cmd+=['--nfc-firmware',fixture/'nfc.private']
                rc=common.bounded(cmd,root,215);row['native_exit']=rc
                report=json.loads((case/'result.json').read_text())
                row['native']={k:report.get(k) for k in ('native_distinct_devices','native_pen','native_touch','marker_events','touch_events')}
                row['result']='pass-exact-stock-diagnostic' if (rc==0 and report.get('original_digitizer_firmware_sha256')==firmware_sha and report.get('native_distinct_devices') is True and report.get('native_pen')==report.get('native_touch')=='pass-exact-stock-diagnostic' and report.get('marker_events',0)>0 and report.get('touch_events',0)>0) else 'native-gate-failed'
            except Exception as e:
                row.update(result=phase+'-failed',failure_type=type(e).__name__)
        print(json.dumps(row),flush=True)
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    return int(len(result['cases'])!=2 or any(c['result']!='pass-exact-stock-diagnostic' for c in result['cases']))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--qemu-tree',type=Path,required=True);p.add_argument('--debugfs',type=Path,default=Path('/usr/sbin/debugfs'));p.add_argument('--output',type=Path,required=True);sys.exit(main(p.parse_args()))
