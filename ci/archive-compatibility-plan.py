#!/usr/bin/env python3
"""Plan exact historical firmware qualification from a private, verified archive.

Planning never downloads, boots, publishes, or marks a compatibility test
passed. A content-identical alias is the same model+version+SHA, not merely
a matching version. Unavailable objects and unsupported hardware stay visible.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import time

MODELS = {
    'rm1': ('remarkable-1', 'armv7-unknown-linux-musleabihf'),
    'rm2': ('remarkable-2', 'armv7-unknown-linux-musleabihf'),
    'ferrari': ('remarkable-paper-pro', 'aarch64-unknown-linux-musl'),
    'chiappa': ('remarkable-paper-pro-move', 'aarch64-unknown-linux-musl'),
    'tatsu': ('remarkable-paper-pure', 'aarch64-unknown-linux-musl'),
}
STAGES = ('stock_kernel','peripheral_register','stock_boot', 'native_ui', 'native_transport', 'weft_install', 'weft_two_way_sync')
HEX = re.compile(r'[0-9a-f]{64}')
COMMIT = re.compile(r'[0-9a-f]{40}')
VERSION = re.compile(r'[0-9]+(?:\.[0-9]+){3}')

def stage(status, reason):
    return dict(status=status, reason=reason)

def capabilities(device, version):
    """Current runners, not promises that any planned historical version works."""
    if device == 'ferrari':
        return dict(
            stock_kernel=stage('pending', 'native kernel identity required'),
            peripheral_register=stage('pending', 'existing private register/peripheral-fixture suite'),
            stock_boot=stage('pending', 'existing stock/register runner; exact firmware must qualify'),
            native_ui=stage('pending', 'existing stock UI runner; exact firmware must qualify'),
            native_transport=stage('pending', 'model-specific stock network/SSH checks'),
            weft_install=stage('pending', 'real Weft ARM64 install requires prior stock boot and transport'),
            weft_two_way_sync=stage('pending' if version == '3.29.1.0' else 'blocked_harness_parameterization',
                'existing Paper Pro 3.29.1.0 live bridge' if version == '3.29.1.0' else 'extend exact-version real sync bridge before running'),
        )
    if device == 'rm2':
        return dict(stock_kernel=stage('pending', 'native original kernel identity required'),
            peripheral_register=stage('pending', 'model-specific native RM2 peripheral checks'),
            stock_boot=stage('pending', 'native i.MX7D model; exact version boot unqualified'),
            native_ui=stage('pending', 'model-specific native stock UI fixture, not Paper Pro'),
            native_transport=stage('pending', 'model-specific native RM2 USB/WLAN/SSH checks'),
            weft_install=stage('pending', 'experimental ARMv7 install requires qualified stock transport'),
            weft_two_way_sync=stage('blocked_harness_parameterization', 'ARMv7 live two-way native bridge not yet qualified'))
    if device in ('chiappa', 'tatsu'):
        gates={s: stage('blocked_emulator_qualification', 'i.MX93 model requires exact native stock editor and transport qualification') for s in STAGES}
        gates['stock_kernel']=stage('pending', 'model-specific original i.MX93 direct-kernel harness, not full stock boot')
        gates['peripheral_register']=stage('pending', 'model-specific PMIC/NFC/KMS/WLAN/Type-C gate evidence required')
        return gates
    return {s: stage('blocked_emulator_qualification', 'No qualified native original reMarkable 1 machine runner') for s in STAGES}

def key_ok(key):
    if not isinstance(key,str):return False
    p = Path(key)
    return not p.is_absolute() and '\\' not in key and '\0' not in key and '..' not in p.parts and key.endswith(('.swu', '.signed'))

def build_plan(catalog, manifest, weft_sha, emulator_sha, model_emulators=None):
    if not COMMIT.fullmatch(weft_sha) or not COMMIT.fullmatch(emulator_sha):
        raise ValueError('exact reviewed source commits required')
    model_emulators=model_emulators or {}
    if any(device not in MODELS or not COMMIT.fullmatch(sha) for device,sha in model_emulators.items()):
        raise ValueError('invalid model-specific emulator pin')
    if manifest.get('format') != 'remarkable-original-sha256-v1':
        raise ValueError('unsupported private archive manifest')
    expected = {}
    for c in catalog['objects']:
        key = c['key']
        if not key_ok(key) or key in expected or c['device'] not in MODELS or not VERSION.fullmatch(c['version']):
            raise ValueError('invalid or duplicate catalogue object')
        expected[key] = c
    available = manifest['objects']
    extra = set(available) - set(expected)
    if extra:
        raise ValueError('archive includes objects absent from catalogue; refresh catalogue')
    rows = []
    groups = defaultdict(list)
    for key, c in sorted(expected.items()):
        device, version = c['device'], c['version']
        model, target = MODELS[device]
        row = dict(key=key, device=device, model=model, version=version, channel=c['channel'],
                   target=target, archive_status='missing', sha256=None, bytes=c['size'], job_id=None)
        item = available.get(key)
        if item is not None:
            if any(item.get(k) != c.get(k) for k in ('key', 'device', 'version', 'size', 'channel')):
                raise ValueError('archive identity mismatch: ' + key)
            if item.get('status') == 'verified':
                digest=item.get('sha256')
                if not isinstance(digest,str) or not HEX.fullmatch(digest):
                    raise ValueError('invalid verified archive digest: ' + key)
                row.update(archive_status='verified_available',sha256=digest)
                groups[(device,version,digest)].append(row)
            else:
                row['archive_status']='not_verified'
        rows.append(row)
    jobs=[]
    for (device,version,digest), aliases in sorted(groups.items()):
        canonical=min(aliases,key=lambda r:(r['channel'] not in ('stable','legacy-stable'),r['key']))
        if len(set(r['bytes'] for r in aliases))!=1:raise ValueError('digest aliases have inconsistent byte lengths')
        pin=model_emulators.get(device,emulator_sha if device=="ferrari" else None)
        identity=dict(device=device,version=version,sha256=digest,weft_sha=weft_sha,emulator_sha=pin)
        stages=capabilities(device,version) if pin is not None else {gate:stage("blocked_no_model_source_pin","reviewed model-specific emulator source required") for gate in STAGES}
        job_id=hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        for r in aliases:r['job_id']=job_id
        jobs.append(dict(identity,job_id=job_id,model=canonical['model'],target=canonical['target'],
                         canonical_key=canonical['key'],aliases=sorted(r['key'] for r in aliases),
                         bytes=canonical['bytes'],stages=stages))
    summary={device:dict(keys=sum(r['device']==device for r in rows),
                         available=sum(r['device']==device and r['archive_status']=='verified_available' for r in rows),
                         unique_jobs=sum(j['device']==device for j in jobs),
                         archive_states=dict(Counter(r['archive_status'] for r in rows if r['device']==device)))
             for device in MODELS}
    unresolved=[dict(device=r.get('device'),version=r.get('version'),reason=r.get('reason','unresolved registry entry'),
                     status='blocked_no_resolved_archive_key') for r in catalog.get('unresolved_registry_entries',[])]
    return dict(schema=1,weft_sha=weft_sha,emulator_sha=emulator_sha,model_emulators=model_emulators,summary=summary,
                catalogue_keys=len(rows),available_keys=sum(r['archive_status']=='verified_available' for r in rows),
                unique_exact_jobs=len(jobs),rows=rows,jobs=jobs,unresolved=unresolved,
                qualification_complete=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--catalog',type=Path,required=True)
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--weft-sha',required=True)
    p.add_argument('--emulator-sha',required=True)
    p.add_argument('--model-emulator-sha',action='append',default=[],metavar='DEVICE=SHA')
    p.add_argument('--private-output',type=Path,required=True)
    a=p.parse_args()
    pins={}
    for value in a.model_emulator_sha:
        device,sep,sha=value.partition('=')
        if not sep or device in pins:p.error('one DEVICE=SHA per model')
        pins[device]=sha
    plan=build_plan(json.loads(a.catalog.read_text()),json.loads(a.manifest.read_text()),a.weft_sha,a.emulator_sha,pins)
    # Owner-only output by default. Do not put this plan in public artifacts.
    plan['created_utc']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
    fd=os.open(a.private_output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as output:json.dump(plan,output,indent=2);output.write('\n')
    print(json.dumps({k:plan[k] for k in ('catalogue_keys','available_keys','unique_exact_jobs','summary','qualification_complete')},indent=2))

if __name__=='__main__':main()
