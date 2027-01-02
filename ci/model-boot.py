#!/usr/bin/env python3
"""Qualify the actual stock, offline reMarkable guest on a disposable snapshot.

No vendor package is downloaded by this runner. Prepare exact official
firmware and its ci-vendor.json independently, then create the machine.
This is boot/display-readiness evidence only, not a native UI action test.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tabletvm import TabletVM, MODELS, model_geometry


def panel_stats(path, width, height):
    with path.open('rb') as f:
        if f.readline().strip() != b'P6':
            raise ValueError('not QEMU raw RGB screenshot')
        actual = tuple(map(int, f.readline().split()))
        if actual != (width, height) or f.readline().strip() != b'255':
            raise ValueError(f'wrong native panel format/dimensions: {actual}')
        raw = f.read()
    if len(raw) != width * height * 3:
        raise ValueError('truncated QEMU panel image')
    histogram = [0] * 256
    for c in raw:
        histogram[c] += 1
    return {'width': width, 'height': height, 'dark_channels': sum(histogram[:64]),
            'bright_channels': sum(histogram[230:]), 'mean': sum(i*n for i,n in enumerate(histogram))/len(raw)}


def checked(vm, command, timeout=120):
    result = vm.guest_run(command, timeout=timeout)
    if result['returncode']:
        raise RuntimeError(f'stock guest check failed: {result}')
    return result['stdout']


def identity_command(model,version,digest,vendor):
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+){3}',version) or not re.fullmatch(r'[0-9a-f]{64}',digest):
        raise ValueError('invalid exact identity')
    base=f"printf '%s  /usr/bin/xochitl\\n' {digest} | sha256sum -c -"
    if vendor.get('digest_source') in ('verified-private-vendor-archive legacy full CrAU embedded partition SHA','pinned-official-legacy-full-CrAU'):
        platform={'remarkable-1':'reMarkable','remarkable-2':'reMarkable2'}.get(model)
        if platform is None or not vendor.get('rootfs_proof') or vendor.get('bootloader_source')!='exact same original rootfs /boot/u-boot.imx':
            raise ValueError('invalid exact legacy boot proof')
        path='/usr/share/remarkable/update.conf'
        return base+f" && test $(grep -Ec '^#?PLATFORM=' {path}) -eq 1 && grep -E '^#?PLATFORM={platform}$' {path} && test $(grep -c '^REMARKABLE_RELEASE_VERSION=' {path}) -eq 1 && grep -Fx 'REMARKABLE_RELEASE_VERSION={version}' {path}"
    release=vendor.get('release_identity_source','/usr/lib/os-release')
    if release=='/usr/share/remarkable/update.conf':
        if model not in ('remarkable-1','remarkable-2') or vendor.get('digest_source')!='verified-private-vendor-archive':raise ValueError('invalid archived SWU release identity')
        return base+f" && test $(grep -c '^REMARKABLE_RELEASE_VERSION=' {release}) -eq 1 && grep -Fx 'REMARKABLE_RELEASE_VERSION={version}' {release}"
    if release!='/usr/lib/os-release':raise ValueError('unsupported stock release identity path')
    return base+f" && grep -Fx 'IMG_VERSION=\"{version}\"' /usr/lib/os-release"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model', choices=MODELS, required=True)
    p.add_argument('--machine', required=True)
    p.add_argument('--firmware', required=True)
    p.add_argument('--artifacts', type=Path, required=True)
    p.add_argument('--clock', choices=['icount1','icount2','icount3','icount4','host','auto'], default=None)
    p.add_argument('--repo',type=Path,default=ROOT/'repo')
    a = p.parse_args()
    a.repo=a.repo.resolve()
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+){3}', a.firmware):
        p.error('exact four-component firmware version required')
    machine_type, w, h = model_geometry(a.model)
    repo = a.repo
    manifest = json.loads((repo / 'machines' / a.machine / 'machine.json').read_text())
    if manifest.get('model') != a.model or manifest.get('firmware_version') != a.firmware:
        p.error('machine model/firmware mismatch')
    vendor = json.loads((repo/'firmware'/'versions'/a.model/a.firmware/'ci-vendor.json').read_text())
    digest = vendor.get('xochitl_sha256')
    if (vendor.get('model') != a.model or vendor.get('version') != a.firmware
            or not isinstance(digest,str) or not re.fullmatch(r'[0-9a-f]{64}',digest)):
        p.error('invalid exact official firmware manifest')
    with TabletVM(a.machine, repo=repo, artifacts=a.artifacts, timeout=2400, snapshot=True,
                  clock=a.clock, allow_initial_reboot=True,
                  pcba_revision=vendor.get('pcba_revision')) as vm:
        start = time.monotonic()
        vm.wait_guest(1500)
        identity = checked(vm, identity_command(a.model,a.firmware,digest,vendor),timeout=180)
        # Record the actual stock DT model and CPU architecture; the host QEMU
        # machine type alone does not establish the guest's identity.
        system = checked(vm,"uname -m; tr '\\000' '\\n' < /proc/device-tree/model; tr '\\000' '\\n' < /proc/device-tree/compatible")
        vm.wait_guest_command('systemctl is-active xochitl',contains='active',timeout=900)
        checked(vm,'test -d /home/root/.local/share/remarkable/xochitl')
        deadline = time.monotonic()+900
        samples=0
        while time.monotonic()<deadline:
            stats=panel_stats(vm.screenshot('stock-panel.ppm'),w,h)
            # A bright native display with nonempty dark detail; no assumed
            # coordinates, and no claim about particular page semantics.
            if stats['dark_channels']>300 and stats['mean']>150 and stats['bright_channels']>w*h:
                samples+=1
                if samples>=2:break
            else:samples=0
            time.sleep(3)
        else:raise TimeoutError('native panel did not show nonblank stock output')
        result={'status':'passed','test':'stock-offline-boot-and-panel','model':a.model,
            'qemu_machine':machine_type,'firmware':a.firmware,'xochitl_sha256':digest,
            'firmware_sha256':vendor['sha256'],'stock_identity':identity,'guest_system':system,
            'panel':stats,'wall_seconds':round(time.monotonic()-start,3),
            'limitations':['not UI semantic qualification','not network qualification','not physical timing']}
        (vm.artifacts/'model-boot.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(result,indent=2))
    # Context manager quits QEMU; original fixture remains untouched.
if __name__=='__main__':main()
