#!/usr/bin/env python3
"""Import the exact official RM1 2.10.2.356 original; never publish firmware."""
import argparse,hashlib,importlib.util,json,sys,tempfile
from pathlib import Path
from urllib.request import urlopen
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('legacy_prepare',ROOT/'ci/prepare-private-legacy-firmware.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
VERSION='2.10.2.356';KEY='omaha/rm1/2.10.2.356_reMarkable-Lp90j3g4at-.signed';URL='https://remarkable-software.s3.us-east-2.amazonaws.com/'+KEY
SIZE=65682521;SHA='d12390956ceea52a3cf6c8e412e8e489c2b4ef262f9cba66695bfc43d7cb1dff';ROOTFS='995fa166e749f999b7f37f67d193fd701c923197e79c42d9db7e3b1427af74e5';BOOT='59cf8aaa5a433583e005ca085653b9d8651030967bf7037a9001e2d00522cf9b';XOCHITL='d8e96d3d62f2c5a3b75b6b2f20595146a79674719463ba4b81f14196675fc1de'
def verify_package(p):
 if p.stat().st_size!=SIZE or m.legacy.digest(p)!=SHA:raise ValueError('wrong exact official package')
def download(p):
 with urlopen(URL,timeout=90) as source,p.open('xb') as out:
  if source.geturl()!=URL:raise ValueError('unexpected vendor redirect')
  remaining=SIZE
  while remaining:
   data=source.read(min(remaining,1024*1024))
   if not data:raise ValueError('short official package')
   out.write(data);remaining-=len(data)
  if source.read(1):raise ValueError('oversized official package')
 verify_package(p)
def verify(dest):
 root=dest/'rootfs.img';boot=dest/'u-boot.imx'
 if m.legacy.digest(root)!=ROOTFS or m.legacy.digest(boot)!=BOOT:raise ValueError('wrong pinned original partition or embedded bootloader')
 m.verify_release(root,'rm1',VERSION);m.verify_bootloader(root,boot);m.validate_firmware({'rootfs':root,'bootloader':boot})
 raw=m.original_file(root,'/usr/bin/xochitl',64*1024*1024)
 if not raw.startswith(b'\x7fELF') or hashlib.sha256(raw).hexdigest()!=XOCHITL:raise ValueError('wrong original Xochitl')
def prepare(local):
 dest=m.firmware_directory('remarkable-1',VERSION)
 if dest.exists():
  verify(dest);meta=json.loads((dest/'ci-vendor.json').read_text())
  if meta['sha256']!=SHA or meta['model']!='remarkable-1' or meta['version']!=VERSION:raise ValueError('existing original identity mismatch')
  return meta
 dest.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(prefix='.rm1-official-',dir=dest.parent) as td:
  base=Path(td);p=local or base/'stock.signed'
  if local:verify_package(p)
  else:download(p)
  staged=base/'prepared';staged.mkdir();proof=m.legacy.extract(p,staged/'rootfs.img',SHA);m.verify_bootloader(staged/'rootfs.img',staged/'u-boot.imx');verify(staged)
  meta={'model':'remarkable-1','version':VERSION,'channel':'legacy-stable','key':KEY,'url':URL,'size':SIZE,'sha256':SHA,'digest_source':'pinned-official-legacy-full-CrAU','rootfs_proof':proof,'artifacts':{'rootfs':ROOTFS,'bootloader':BOOT},'xochitl_sha256':XOCHITL,'bootloader_source':'exact same original rootfs /boot/u-boot.imx','native_qualification':'not-run'}
  (staged/'ci-vendor.json').write_text(json.dumps(meta,indent=2)+'\n');staged.rename(dest);return meta
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--local-signed',type=Path);a=p.parse_args();print(json.dumps(prepare(a.local_signed),indent=2))
