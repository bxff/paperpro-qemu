#!/usr/bin/env python3
"""Prepare an exact archived legacy RM1/RM2 full CrAU image for later boot.
Use its own verified rootfs and embedded original bootloader, never a newer
model/version bootloader. This is private preparation, not native qualification.
"""
import argparse,hashlib,importlib.util,json,re,struct,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'repo'))
from eink_emulator.firmware import firmware_directory
from eink_emulator.images.remarkable import validate_firmware
from eink_emulator.images.rootfs import find_debugfs
def module(name):
    p=ROOT/'ci'/f'{name}.py';s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
legacy=module('extract-legacy-rootfs')
def exact_row(archive,model,version,key):
    j=json.loads((archive/'metadata/ci-index.json').read_text())
    if not j['full_archive_restore_verified']:raise ValueError('archive not fully verified')
    rows=[r for r in j['entries'] if r['model_id']==model and r['version']==version and r['official_object_key']==key and r['format']=='signed']
    if len(rows)!=1:raise ValueError('legacy original is not unique')
    row=rows[0]
    if row['availability']!='verified-local' or not row['full_restore_sha256_verified'] or not re.fullmatch('[0-9a-f]{64}',row['original_sha256']):raise ValueError('legacy original not verified')
    return row
def original_file(rootfs,path,limit):
    raw=subprocess.check_output([str(find_debugfs()),'-R','cat '+path,str(rootfs)],stderr=subprocess.DEVNULL)
    if not 0<len(raw)<=limit:raise ValueError('missing or oversized original legacy file '+path)
    return raw
def validate_release_text(conf,model,version):
    expected={'rm1':'reMarkable','rm2':'reMarkable2'}[model]
    names=[m.group(1) for m in re.finditer(r'^#?PLATFORM=([^\r\n]+)$',conf,re.M)]
    versions=[m.group(1) for m in re.finditer(r'^REMARKABLE_RELEASE_VERSION=([^\r\n]+)$',conf,re.M)]
    if names!=[expected] or versions!=[version]:raise ValueError('exact legacy stock model/version identity mismatch')
def verify_release(rootfs,model,version):
    validate_release_text(original_file(rootfs,'/usr/share/remarkable/update.conf',65536).decode('utf-8'),model,version)
def validate_embedded_boot(raw):
    if not 0x2c<=len(raw)<=4*1024*1024 or struct.unpack_from('<I',raw)[0]!=0x402000d1:raise ValueError('not stock embedded legacy IVT bootloader')
def verify_bootloader(rootfs,boot):
    raw=original_file(rootfs,'/boot/u-boot.imx',4*1024*1024)
    validate_embedded_boot(raw)
    if boot.exists():
        if boot.read_bytes()!=raw:raise ValueError('embedded legacy bootloader mismatch')
    else:boot.write_bytes(raw)
def prepare(archive,model,version,key,scratch):
    row=exact_row(archive,model,version,key);name={'rm1':'remarkable-1','rm2':'remarkable-2'}[model]
    dest=firmware_directory(name,version);marker=dest/'ci-vendor.json'
    if dest.exists():
        j=json.loads(marker.read_text())
        if j['sha256']!=row['original_sha256'] or j['model']!=name or j['version']!=version:raise ValueError('existing legacy fixture identity mismatch')
        for role,f in [('rootfs','rootfs.img'),('bootloader','u-boot.imx')]:
            if legacy.digest(dest/f)!=j['artifacts'][role]:raise ValueError('existing legacy fixture bytes changed')
        verify_release(dest/'rootfs.img',model,version);verify_bootloader(dest/'rootfs.img',dest/'u-boot.imx')
        return j
    dest.parent.mkdir(parents=True,exist_ok=True);scratch.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='legacy-pinned-',dir=scratch) as td:
        package=Path(td)/'stock.signed'
        subprocess.run([sys.executable,str(archive/'restore.py'),'--key',key,'--output',str(package)],cwd=archive,check=True,stdout=subprocess.DEVNULL)
        if package.stat().st_size!=row['original_size_bytes']:raise ValueError('legacy original size changed')
        with tempfile.TemporaryDirectory(prefix='.legacy-import-',dir=dest.parent) as tt:
            staged=Path(tt)/'prepared';staged.mkdir();rootfs=staged/'rootfs.img';boot=staged/'u-boot.imx'
            proof=legacy.extract(package,rootfs,row['original_sha256'])
            verify_release(rootfs,model,version);verify_bootloader(rootfs,boot)
            validate_firmware({'bootloader':boot,'rootfs':rootfs})
            xochitl=original_file(rootfs,'/usr/bin/xochitl',64*1024*1024)
            if not xochitl.startswith(b'\x7fELF'):raise ValueError('missing original legacy Xochitl ELF')
            out={'model':name,'version':version,'channel':row['channel'],'key':key,'size':row['original_size_bytes'],'url':row['official_source_url'],'sha256':row['original_sha256'],'digest_source':'verified-private-vendor-archive legacy full CrAU embedded partition SHA','rootfs_proof':proof,'artifacts':{'rootfs':legacy.digest(rootfs),'bootloader':legacy.digest(boot)},'xochitl_sha256':hashlib.sha256(xochitl).hexdigest(),'bootloader_source':'exact same original rootfs /boot/u-boot.imx','native_qualification':'not-run'}
            (staged/'ci-vendor.json').write_text(json.dumps(out,indent=2)+'\n');staged.rename(dest);return out
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--archive',type=Path,required=True);p.add_argument('--model',choices=('rm1','rm2'),required=True);p.add_argument('--version',required=True);p.add_argument('--key',required=True);p.add_argument('--scratch',type=Path,required=True);a=p.parse_args()
    print(json.dumps(prepare(a.archive.resolve(),a.model,a.version,a.key,a.scratch.resolve()),indent=2))
