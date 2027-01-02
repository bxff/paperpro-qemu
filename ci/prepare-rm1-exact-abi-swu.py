#!/usr/bin/env python3
"""Import the pinned official RM1 SWU in ephemeral CI only."""
import hashlib, json, subprocess, sys, tempfile
from pathlib import Path
from urllib.request import urlopen
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"repo"))
from eink_emulator.catalogue import load_catalogue
from eink_emulator.firmware import import_package, firmware_directory
from eink_emulator.ftvdb import file_digest
from eink_emulator.images.rootfs import find_debugfs
MODEL="remarkable-1"; VERSION="3.30.0.119"
KEY="remarkable-production-image-3.30.0.119-rm1-public.swu"
URL="https://remarkable-software.s3.us-east-2.amazonaws.com/"+KEY
SIZE=89362944
SHA="f8afd485c2d14b561b4777602e52c110e544b212210396bf05e8f04b9b3c2b73"
ROOT_SHA="beb8e41ac772c5d86382fe086b3dc923bfb3f857926a77f7da1fb723e8dd966d"
X_SHA="9383c5ef0837dc33a5185c026f20ba806772f8957a181f016ec8dc391e1bd2db"
S_SHA="4fd7ce01da760cac730dd64fe8c1256471e01fe4a410da9af8572503b82483f8"
def prepare():
    dest=firmware_directory(MODEL,VERSION)
    if dest.exists(): raise ValueError("refuse reused firmware fixture")
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".rm1-official-",dir=dest.parent) as tmp:
        tmp=Path(tmp); pkg=tmp/"stock.swu"; staged=tmp/"prepared"
        with urlopen(URL,timeout=90) as source,pkg.open("xb") as out:
            if source.geturl()!=URL: raise ValueError("unexpected redirect")
            remaining=SIZE
            while remaining:
                block=source.read(min(remaining,1024*1024))
                if not block: raise ValueError("short original object")
                out.write(block);remaining-=len(block)
            if source.read(1): raise ValueError("oversized original object")
        if pkg.stat().st_size!=SIZE or file_digest(pkg,"sha256")!=SHA:raise ValueError("exact original object mismatch")
        files=import_package(MODEL,load_catalogue()[MODEL],pkg,staged)
        root=files["rootfs"]; boot=files["bootloader"]
        if root.stat().st_size!=249561088 or file_digest(root,"sha256")!=ROOT_SHA:raise ValueError("exact original rootfs mismatch")
        def guest(path):
            return subprocess.check_output([str(find_debugfs()),"-R","cat "+path,str(root)],stderr=subprocess.DEVNULL)
        for path,digest in (("/usr/bin/xochitl",X_SHA),("/usr/bin/rm-sync",S_SHA)):
            data=guest(path)
            if not data.startswith(b"\x7fELF") or hashlib.sha256(data).hexdigest()!=digest:raise ValueError("exact original executable mismatch "+path)
        if not boot.is_file() or not boot.stat().st_size or file_digest(boot,"sha256")!=hashlib.sha256(guest("/boot/u-boot.imx")).hexdigest():raise ValueError("bootloader differs from exact rootfs")
        osrelease=guest("/usr/lib/os-release").splitlines()
        update=guest("/usr/share/remarkable/update.conf").splitlines()
        actual=[x for x in osrelease if x.startswith(b"IMG_VERSION=")]
        legacy=[x for x in update if x.startswith(b"REMARKABLE_RELEASE_VERSION=")]
        if actual and actual!=[f'IMG_VERSION="{VERSION}"'.encode()]:raise ValueError("unexpected stock release")
        if legacy and legacy!=[f"REMARKABLE_RELEASE_VERSION={VERSION}".encode()]:raise ValueError("unexpected stock release")
        if not (actual or legacy):raise ValueError("missing exact release identity")
        identity="/usr/lib/os-release" if actual else "/usr/share/remarkable/update.conf"
        meta={"model":MODEL,"version":VERSION,"sha256":SHA,"size":SIZE,"key":KEY,"url":URL,"digest_source":"pinned-official-object","release_identity_source":identity,"xochitl_sha256":X_SHA,"stock_sync_sha256":S_SHA,"artifacts":{"rootfs":ROOT_SHA,"bootloader":file_digest(boot,"sha256")}}
        (staged/"ci-vendor.json").write_text(json.dumps(meta,indent=2)+"\n")
        staged.rename(dest)
        print(json.dumps(meta,indent=2))
if __name__=="__main__":prepare()
