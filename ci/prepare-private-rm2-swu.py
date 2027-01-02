#!/usr/bin/env python3
"""Prepare one exact modern archived RM2 SWU fixture, no network/download.
Requires verified private archive, never public artifact vendor content.
"""
import argparse,hashlib,json,re,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'repo'))
from eink_emulator.catalogue import load_catalogue
from eink_emulator.firmware import import_package,firmware_directory
from eink_emulator.ftvdb import file_digest

def prepare(archive,version,key):
    if not re.fullmatch(r'\d+(?:\.\d+){3}',version):raise ValueError('requires exact version')
    index=json.loads((archive/'metadata/ci-index.json').read_text())
    if not index['full_archive_restore_verified']:raise ValueError('archive not fully verified')
    matches=[r for r in index['entries'] if r['model_id']=='rm2' and r['version']==version and r['official_object_key']==key and r['format']=='swu']
    if len(matches)!=1:raise ValueError('exact modern RM2 archive row not unique')
    row=matches[0]
    if not row['full_restore_sha256_verified'] or row['availability']!='verified-local':raise ValueError('archive row not verified')
    dest=firmware_directory('remarkable-2',version);marker=dest/'ci-vendor.json'
    if dest.exists():
        saved=json.loads(marker.read_text())
        if saved['sha256']!=row['original_sha256']:raise ValueError('existing fixture mismatches exact archive SHA')
        for role,name in [('rootfs','rootfs.img'),('bootloader','u-boot.imx')]:
            if file_digest(dest/name,'sha256')!=saved['artifacts'][role]:raise ValueError('existing fixture changed')
        return saved
    with tempfile.TemporaryDirectory(prefix='rm2-exact-swu-',dir=ROOT/'repo/build') as td:
        package=Path(td)/'stock.swu'
        subprocess.run([sys.executable,str(archive/'restore.py'),'--key',key,'--output',str(package)],cwd=archive,check=True,stdout=subprocess.DEVNULL)
        if package.stat().st_size!=row['original_size_bytes'] or file_digest(package,'sha256')!=row['original_sha256']:raise ValueError('exact archived SWU SHA or size mismatch')
        files=import_package('remarkable-2',load_catalogue()['remarkable-2'],package,dest)
        rootfs=files['rootfs']
        release=subprocess.check_output(['debugfs','-R','cat /usr/lib/os-release',str(rootfs)],stderr=subprocess.DEVNULL,text=True)
        if f'IMG_VERSION="{version}"' not in release.splitlines():raise ValueError('stock version identity mismatch')
        raw=subprocess.check_output(['debugfs','-R','cat /usr/bin/xochitl',str(rootfs)],stderr=subprocess.DEVNULL)
        if not raw.startswith(b'\x7fELF'):raise ValueError('stock Xochitl not found')
        out={'model':'remarkable-2','version':version,'channel':row['channel'],'key':key,'sha256':row['original_sha256'],'size':row['original_size_bytes'],'digest_source':'verified-private-vendor-archive','url':row['official_source_url'],'artifacts':{k:file_digest(v,'sha256') for k,v in files.items()},'xochitl_sha256':hashlib.sha256(raw).hexdigest()}
        marker.write_text(json.dumps(out,indent=2)+'\n');return out
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--archive',type=Path,required=True);p.add_argument('--version',required=True);p.add_argument('--key',required=True);a=p.parse_args();print(json.dumps(prepare(a.archive.resolve(),a.version,a.key),indent=2))
