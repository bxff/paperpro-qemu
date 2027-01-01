#!/usr/bin/env python3
"""Extract exact peripheral fixtures from a verified local stock rootfs.
Outputs metadata only; never commit/upload the extracted firmware binaries.
"""
import argparse, hashlib, json, re, struct, subprocess, tempfile, zlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def ctn_meta(data):
    if not 140 < len(data) <= 1024*1024 or struct.unpack_from('>IH',data)!=(0,2):
        raise ValueError('unsupported CTN binary IHEX version record')
    major,minor=data[6:8]
    idx=8;pages=0;crc=0
    while idx+136<=len(data):
        addr,n=struct.unpack_from('>IH',data,idx)
        if n!=128 or addr>0xffffff:raise ValueError('unsupported CTN address/record size')
        crc=zlib.crc32(data[idx+6:idx+134],crc)
        pages+=1;idx+=136
    if idx+6!=len(data) or struct.unpack_from('>H',data,idx+4)[0]!=0:
        raise ValueError('invalid CTN end record')
    return dict(pages=pages,major=major,minor=minor,crc32=f'{crc:08x}')

def elan_meta(data):
    if len(data)!=180708:raise ValueError('unsupported ELAN image length')
    id_=int.from_bytes(data[0x2c14e:0x2c150],'little')
    remark=int.from_bytes(data[-4:-2],'little')
    if id_!=0x4100 or remark!=0x7915:raise ValueError('unsupported ELAN device identity')
    return dict(bytes=len(data),id=id_,remark=remark,
                version=int.from_bytes(data[0x2bc3a:0x2bc3c],'little'))

def wifi_meta(data):
    # Signed vendor firmware is opaque; only byte-for-byte matching is claimed.
    if not 65536<=len(data)<=8*1024*1024:raise ValueError('unexpected NXP firmware length')
    return dict(bytes=len(data))

def extract(version):
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+){3}',version):raise ValueError('exact version required')
    directory=ROOT/'repo'/'firmware'/'versions'/'remarkable-paper-pro'/version
    marker=json.loads((directory/'ci-vendor.json').read_text())
    rootfs=directory/'rootfs.img'
    if sha(rootfs)!=marker['artifacts']['rootfs']:raise ValueError('rootfs differs from verified stock input')
    target=directory/'peripheral-fixtures';target.mkdir(exist_ok=True)
    result={}
    for name,fn,subdir in [('ctn730.fw',ctn_meta,''),('elants_spi.bin',elan_meta,''),('sd_w61x_v1.bin.se',wifi_meta,'nxp/'),('uartspi_n61x_v1.bin.se',wifi_meta,'nxp/'),('cumulus_bridge.bit',wifi_meta,'')]:
        # Never leave an invalid/partial binary at the final fixture path.
        with tempfile.TemporaryDirectory(prefix='peripheral-fixture-',dir=target) as td:
            dest=Path(td)/name
            for prefix in ('/lib/firmware/','/usr/lib/firmware/'):
                dest.unlink(missing_ok=True)
                subprocess.run(['debugfs','-R',f'dump {prefix}{subdir}{name} {dest}',str(rootfs)],
                               check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                if dest.exists() and dest.stat().st_size:break
            if not dest.exists() or not dest.stat().st_size:raise ValueError(f'firmware file absent: {name}')
            metadata=fn(dest.read_bytes())
            metadata['sha256']=sha(dest)
            dest.replace(target/name)
            result[name]=metadata
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('version')
    print(json.dumps(extract(p.parse_args().version),indent=2))
