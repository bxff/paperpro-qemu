#!/usr/bin/env python3
"""Import exact official modern RM2 SWU into private ephemeral CI workspace.

Only source and pin metadata are public. The runner downloads from the vendor;
never artifact/cache the package, extracted firmware, or stock Xochitl.
"""
import argparse,hashlib,json,subprocess,sys,tempfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'repo'))
from eink_emulator.catalogue import load_catalogue
from eink_emulator.firmware import import_package,firmware_directory
from eink_emulator.ftvdb import file_digest
from eink_emulator.images.rootfs import find_debugfs
HOST='remarkable-software.s3.us-east-2.amazonaws.com'
def read_pin(version):
    j=json.loads((ROOT/'evidence/rm2-official-swu-pins.json').read_text())['versions']
    if version not in j:raise ValueError('no exact official RM2 pin')
    pin=j[version];u=urlsplit(pin['url'])
    if u.scheme!='https' or u.hostname!=HOST or u.username or u.password or u.query or u.fragment or u.path!='/'+pin['key'] or pin['model']!='remarkable-2' or pin['version']!=version:raise ValueError('invalid immutable official RM2 pin')
    return pin
def check_package(package,pin):
    if not package.is_file() or package.stat().st_size!=pin['size'] or file_digest(package,'sha256')!=pin['sha256']:raise ValueError('exact official SWU checksum/size mismatch')
def download(package,pin):
    with urlopen(pin['url'],timeout=90) as source,package.open('xb') as out:
        if source.geturl()!=pin['url']:raise ValueError('unexpected redirect of pinned vendor object')
        remaining=pin['size']
        while remaining:
            data=source.read(min(1024*1024,remaining))
            if not data:raise ValueError('short exact vendor object')
            out.write(data);remaining-=len(data)
        if source.read(1):raise ValueError('oversized vendor object')
    check_package(package,pin)
def verify_fixture(dest,pin):
    for role,name in [('rootfs','rootfs.img'),('bootloader','u-boot.imx')]:
        if file_digest(dest/name,'sha256')!=pin['artifacts'][role]:raise ValueError('exact firmware artifact mismatch '+role)
    rootfs=dest/'rootfs.img'
    release=subprocess.check_output([str(find_debugfs()),'-R','cat /usr/lib/os-release',str(rootfs)],stderr=subprocess.DEVNULL,text=True)
    if f'IMG_VERSION="{pin["version"]}"' not in release.splitlines():raise ValueError('exact firmware release mismatch')
    raw=subprocess.check_output([str(find_debugfs()),'-R','cat /usr/bin/xochitl',str(rootfs)],stderr=subprocess.DEVNULL)
    if not raw.startswith(b'\x7fELF') or hashlib.sha256(raw).hexdigest()!=pin['xochitl_sha256']:raise ValueError('exact original Xochitl mismatch')
def prepare(version,local):
    pin=read_pin(version);dest=firmware_directory('remarkable-2',version);meta=pin|{'digest_source':'pinned-official-object'}
    if dest.exists():
        verify_fixture(dest,pin)
        old=json.loads((dest/'ci-vendor.json').read_text())
        if old['sha256']!=pin['sha256']:raise ValueError('existing local fixture pin mismatch')
        return meta
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.rm2-official-',dir=dest.parent) as td:
        base=Path(td);package=local or base/'stock.swu'
        if local:check_package(package,pin)
        else:download(package,pin)
        staged=base/'prepared'
        import_package('remarkable-2',load_catalogue()['remarkable-2'],package,staged)
        verify_fixture(staged,pin)
        (staged/'ci-vendor.json').write_text(json.dumps(meta,indent=2)+'\n')
        staged.rename(dest)
    return meta
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--version',required=True);p.add_argument('--local-swu',type=Path);a=p.parse_args()
    print(json.dumps(prepare(a.version,a.local_swu),indent=2))
