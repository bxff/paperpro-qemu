#!/usr/bin/env python3
"""Sequential native firmware validation with bounded local disk consumption.

This uses only synthetic guests. Each fresh case owns its exact fixtures and
base; pre-existing machines, firmware, and shared bases are never deleted.
Failures are preserved for diagnosis and halt the batch. No publishing.
"""
from __future__ import annotations
import argparse, gzip, hashlib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT / 'repo'
MODEL = 'remarkable-paper-pro'


def run(args, out, *, output=None):
    out.mkdir(parents=True, exist_ok=True)
    with (out / 'driver.log').open('a') as log:
        print('command:', ' '.join(map(str, args)), file=log, flush=True)
        if output:
            with (out / output).open('w') as f:
                subprocess.run(args, cwd=ROOT, stdout=f, stderr=log, check=True)
        else:
            subprocess.run(args, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=True)


def write_json(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, indent=2) + '\n')
    tmp.replace(path)


def compress_ppm(out):
    for p in out.rglob('*.ppm'):
        target = p.with_suffix('.ppm.gz')
        with p.open('rb') as src, gzip.open(target, 'wb', compresslevel=3) as dst:
            shutil.copyfileobj(src, dst)
        with gzip.open(target, 'rb') as src:
            if hashlib.file_digest(src, 'sha256').hexdigest() != hashlib.sha256(p.read_bytes()).hexdigest():
                raise ValueError('compressed screenshot integrity failure')
        p.unlink()


def cleanup_generated(machine, firmware, prior_bases):
    # All paths are derived from this case, not supplied arbitrary paths.
    d = REPO / 'machines' / machine
    manifest = json.loads((d / 'machine.json').read_text())
    base = (REPO / manifest['base']).resolve()
    cache = (REPO / 'build/images').resolve()
    if base.parent != cache or not base.name.startswith(MODEL + '-') or base.suffix != '.qcow2':
        raise ValueError('unexpected base location; preserve all fixtures')
    if d.is_symlink() or firmware.is_symlink():
        raise ValueError('refuse cleanup of linked fixtures')
    # Native TabletVM exited with success, so this machine is stopped. Ensure
    # there is no other machine using the same base or an unexpected overlay.
    for other in (REPO / 'machines').glob('*/machine.json'):
        if other.parent == d:
            continue
        o = json.loads(other.read_text())
        if (REPO / o['base']).resolve() == base:
            raise ValueError('base shared with another machine; preserve')
    img = REPO / 'qemu/build/qemu-img'
    for other in cache.glob('*.qcow2'):
        if other.resolve() == base:
            continue
        info = json.loads(subprocess.check_output([str(img), 'info', '--output=json', '--backing-chain', str(other)], text=True))
        if any(Path(entry['filename']).resolve() == base for entry in info):
            raise ValueError('base is another cache backing file; preserve')
    shutil.rmtree(d)
    if base not in prior_bases:
        base.unlink(); base.with_suffix('.json').unlink(missing_ok=True)
    shutil.rmtree(firmware)


def qualify(row, output, cleanup):
    version = row['version']; key = row['key']
    suffix = hashlib.sha256(key.encode()).hexdigest()[:10]
    machine = 'matrix-' + version.replace('.', '-') + '-' + suffix
    out = output / (version + '-' + row['channel'] + '-' + suffix)
    out.mkdir(parents=True, exist_ok=False)
    state = {'key': key, 'version': version, 'channel': row['channel'], 'status': 'running', 'started': time.time()}
    write_json(out / 'status.json', state)
    firmware = REPO / 'firmware/versions' / MODEL / version
    try:
        if firmware.exists() or (REPO / 'machines' / machine).exists():
            raise ValueError('refusing to reuse/clean a pre-existing firmware or machine')
        prior_bases = {p.resolve() for p in (REPO / 'build/images').glob('*.qcow2')}
        py = sys.executable
        run([py, 'ci/firmware-matrix.py', '--version', version, '--object-key', key], out, output='firmware.json')
        identity = json.loads((out / 'firmware.json').read_text())
        if identity['key'] != key or identity['version'] != version:
            raise ValueError('downloaded firmware identity differs from requested object')
        run([py, 'ci/extract-peripheral-fixtures.py', version], out, output='peripheral-fixtures.json')
        fixtures = firmware / 'peripheral-fixtures'
        args = [py, 'ci/native-ui-case.py', '--fresh', '--firmware', version,
                '--machine', machine, '--artifacts', str(out / 'native-ui'),
                '--empty-add-selector', 'Action:2:1', '--empty-add-selector', 'QQuickMouseArea_QML_:3:1', '--empty-add-selector', 'QQuickMouseArea:3:1', '--empty-add-selector', 'QQuickMouseArea:2:1']
        for option, file in [('--elan-update','elants_spi.bin'), ('--nfc-update','ctn730.fw'),
                             ('--panel-firmware','cumulus_bridge.bit'), ('--wifi-firmware','sd_w61x_v1.bin.se'),
                             ('--bt-firmware','uartspi_n61x_v1.bin.se')]:
            if (fixtures / file).is_file(): args += [option, str(fixtures / file)]
        if version.startswith('3.14.'):
            args += ['--minimum-uptime','120','--dismiss-label','Close','--dismiss-tooltip','Quick settings']
        run(args, out)
        editor = json.loads((out/'native-ui/editor.json').read_text())
        state.update(status='pass', xochitl_sha256=identity['xochitl_sha256'], firmware_sha256=identity['sha256'],
                     semantic_nodes=len(editor['nodes']), finished=time.time())
        compress_ppm(out)
        write_json(out/'status.json',state)
        if cleanup:
            cleanup_generated(machine, firmware, prior_bases)
        return True
    except Exception as e:
        state.update(status=('pass-cleanup-blocked' if state['status']=='pass' else 'fail'), error=str(e), finished=time.time())
        write_json(out/'status.json', state)
        # Preserve a failed test for investigation; the caller should explicitly
        # diagnose it, rather than treat fixture cleanup as validation success.
        return False


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--catalog',type=Path,default=ROOT/'evidence/paperpro-firmware-catalog-all.json')
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--object-key',action='append',required=True,help='exact vendor keys, sequentially in supplied order')
    p.add_argument('--clean-generated',action='store_true',help='remove only successful, freshly generated synthetic fixtures')
    a=p.parse_args(); output=a.output.resolve()
    if not output.is_relative_to((ROOT/'ci-artifacts').resolve()):p.error('output must be inside ci-artifacts')
    rows={r['key']:r for r in json.loads(a.catalog.read_text())['include']}
    for key in a.object_key:
        if key not in rows:p.error('key absent from catalog: '+key)
        if not qualify(rows[key],output,a.clean_generated):return 1
    return 0

if __name__=='__main__':raise SystemExit(main())
