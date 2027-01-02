#!/usr/bin/env python3
"""Export only source, synthetic tests and public firmware metadata.

No firmware, extracted vendor binaries, guest images, debug blobs, raw guest
logs, credentials or build output are copied. Does not publish anything.
"""
import argparse
from pathlib import Path
import hashlib
import json
import shutil

ROOT=Path(__file__).resolve().parents[1]

def files():
    fixed=['peripheral-models.patch','cloud-lab-guest.patch','rm2-models.patch','rm2-input.patch','rm2-runtime-timing.patch','rm2-modern-getty.patch','rm2-waveform-container.patch','rm2_waveform_trace.py','tabletvm.py','MULTIMODEL.md','evidence/multimodel-stock-inventory-2027-01-02.json','evidence/rm2-native-3271-2027-01-02.json','evidence/rm2-thermal-3271-2027-01-02.json','evidence/rm2-source-parity-2027-01-02.json','evidence/rm2-caam-3271-2027-01-02.json','evidence/rm2-native-input-3271-2027-01-02.json','evidence/rm2-legacy-profile-304-2027-01-02.json','evidence/rm2-native-weft-3271-2027-01-02.json','evidence/rm2-legacy-clean-wire-2027-01-02.json','evidence/rm2-stock-qt-wire-2027-01-02.json','evidence/rm2-native-signed-subscriber-3271-2027-01-02.json','evidence/rm2-signed-xochitl-registry-3271-2027-01-02.json','evidence/rm2-official-swu-pins.json','evidence/rm2-native-677-execute-3271-2027-01-02.json','evidence/rm2-legacy-execute-ab-2027-01-02.json','evidence/rm2-stock-live-subscriber-gate-2027-01-02.json','evidence/rm2-native-weft-32921-2027-01-02.json','evidence/rm2-review-source-parity-2027-01-02.json',
           'gallery_waveforms.py','gallery_trace_match.py','classify-dt.py',
           '.gitignore','README.md','BUILD.md','EMULATION-AUDIT.md','LICENSE','LICENSES/GPL-2.0.txt','LICENSES/MIT.txt','LICENSES/README.md','ci/WEFT-PERFORMANCE.md','evidence/codexctl-ferrari-registry.json',
           'evidence/paperpro-firmware-catalog-all.json','evidence/firmware-catalog-head-2027-01-01.json','evidence/backtest-2027-01-01-31430.json',
           'evidence/enabled-dt-nodes.tsv','evidence/enabled-dt-classified.tsv',
           'evidence/native-results-2026-12-31.json','evidence/native-matrix-initial-2027-01-01.json','evidence/native-matrix-qualified-2027-01-01.json','evidence/representative-hardware-qualified-2027-01-01.json','evidence/native-weft-tablet-cli-3291.json','evidence/native-wifi-held-reconnect-3291.json','evidence/native-launch-power-3141.json','evidence/native-weft-roundtrip-3291.json','evidence/launch-native-ui.json','evidence/native-service-transport-3291.json','evidence/native-usb-service-transport-3291.json','evidence/native-ssh-3291.json','evidence/modern-native-reopen.json',
           'evidence/qml-context-minimal.json','evidence/qml-ui-raw.json',
           'evidence/qml-ui-after-raw.json']
    fixed.extend(str(x.relative_to(ROOT)) for x in ROOT.glob('rm1-rndis-*.patch'))
    fixed.extend(('rm1-stock-getty-layout.patch','evidence/rm1-hosted-first-2027-01-02.json'))
    fixed.extend(('evidence/rm1-native-stock-onboarding-2102356-2027-01-02.json','evidence/rm1-native-rndis-2102356-2027-01-02.json','.github/workflows/native-rm1-rndis.yml'))
    fixed.extend(str(x.relative_to(ROOT)) for x in ROOT.glob('test-*.py'))
    for pattern in ('ci/*.py','ci/*.sh','ci/*.ts','ci/*.c','ci/*.S','ci/scenarios/*.json',
                    'ui-inspector/*.py','ui-inspector/*.S','ui-inspector/*.sh',
                    'ui-inspector/README.md'):
        fixed.extend(str(x.relative_to(ROOT)) for x in ROOT.glob(pattern))
    result={name:name for name in fixed}
    source='ci/github-firmware-matrix.yml' if (ROOT/'ci/github-firmware-matrix.yml').is_file() else '.github/workflows/firmware-matrix.yml'
    result[source]='.github/workflows/firmware-matrix.yml'
    integration='ci/github-weft-native.yml' if (ROOT/'ci/github-weft-native.yml').is_file() else '.github/workflows/weft-native.yml'
    if (ROOT/integration).is_file():result[integration]='.github/workflows/weft-native.yml'
    rm2='ci/github-weft-native-rm2.yml' if (ROOT/'ci/github-weft-native-rm2.yml').is_file() else '.github/workflows/weft-native-rm2.yml'
    if (ROOT/rm2).is_file():result[rm2]='.github/workflows/weft-native-rm2.yml'
    adapter='ci/github-weft-tablet-ui.yml' if (ROOT/'ci/github-weft-tablet-ui.yml').is_file() else '.github/workflows/weft-tablet-ui.yml'
    if (ROOT/adapter).is_file():result[adapter]='.github/workflows/weft-tablet-ui.yml'
    perf='ci/github-weft-perf.yml' if (ROOT/'ci/github-weft-perf.yml').is_file() else '.github/workflows/weft-perf.yml'
    if (ROOT/perf).is_file():result[perf]='.github/workflows/weft-perf.yml'
    return result

def export(out):
    out=out.resolve()
    if out.exists():raise ValueError('refuse to replace an existing export')
    out.mkdir(parents=True)
    manifest={}
    for source,dest in sorted(files().items()):
        src=ROOT/source
        if not src.is_file() or src.is_symlink():raise ValueError('missing or linked source '+source)
        data=src.read_bytes()
        if b'\x00' in data:raise ValueError('unexpected binary fixture '+source)
        data.decode('utf-8')
        target=out/dest;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(src,target)
        manifest[dest]=hashlib.sha256(data).hexdigest()
    (out/'SOURCE-MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('destination',type=Path)
    print('Exported',len(export(p.parse_args().destination)),'text source and metadata files; not published.')
