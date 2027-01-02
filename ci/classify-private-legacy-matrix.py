#!/usr/bin/env python3
"""Classify original RM1/RM2 D-Bus contracts from the private verified archive.
One exact object restored per scratch directory, metadata results only, resumable.
This is static inventory, never a native firmware or Weft compatibility pass.
The archive and all vendor binaries remain private and are not published.
"""
import argparse,gzip,hashlib,importlib.util,json,re,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
ANCHOR='397bd0004900847f7656fc4d646f463d8eda87a5'
def load(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/(name+'.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
legacy=load('extract-legacy-rootfs');contract=load('stock-sync-contract')
def modern(src,dst,model,expected):
    if legacy.digest(src)!=expected:raise ValueError('outer SHA mismatch')
    found=False;manifest=None
    with src.open('rb') as f:
        while True:
            hdr=f.read(110)
            if len(hdr)!=110 or hdr[:6] not in (b'070701',b'070702'):raise ValueError('invalid SWU CPIO header')
            fields=[int(hdr[i:i+8],16) for i in range(6,110,8)];size,name_size=fields[6],fields[11]
            if not 1<=name_size<=4096:raise ValueError('invalid CPIO name size')
            name=f.read(name_size)
            if len(name)!=name_size or name[-1]!=0:raise ValueError('invalid CPIO name')
            f.seek((-f.tell())%4,1)
            if name==b'TRAILER!!!\0':break
            if f.tell()+size>src.stat().st_size:raise ValueError('truncated CPIO member')
            end=f.tell()+size
            if name==b'sw-description\0':
                if manifest is not None or size>1024*1024:raise ValueError('invalid repeated SWU manifest')
                manifest=f.read(size)
            elif name.endswith(('-'+model+'-public.ext4.gz\0').encode()):
                if found or not 0<size<=256*1024*1024 or fields[1]&0o170000!=0o100000:raise ValueError('wrong or duplicate rootfs payload')
                found=True
                # Limit input to the exact CPIO member via a separate private compressed file.
                compressed=dst.with_suffix('.gz')
                with compressed.open('xb') as out:
                    remaining=size
                    while remaining:
                        chunk=f.read(min(remaining,1024*1024))
                        if not chunk:raise ValueError('truncated rootfs')
                        remaining-=len(chunk);out.write(chunk)
                total=0
                with gzip.open(compressed,'rb') as inp,dst.open('xb') as out:
                    for chunk in iter(lambda:inp.read(1024*1024),b''):
                        total+=len(chunk)
                        if total>legacy.MAX_PARTITION:raise ValueError('rootfs exceeds bound')
                        out.write(chunk)
                compressed.unlink()
            f.seek(end);f.seek((-end)%4,1)
    if not found or manifest is None or ('reMarkable'+model[-1]).encode() not in manifest:raise ValueError('SWU lacks exact expected model/rootfs')
    return {'outer_sha256':expected,'rootfs_sha256':legacy.digest(dst),'rootfs_bytes':dst.stat().st_size,'rootfs_digest_source':'locally derived from exact archived original'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--archive',type=Path,required=True);p.add_argument('--scratch',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--model',choices=['rm1','rm2'],required=True);p.add_argument('--version',action='append',default=[]);p.add_argument('--limit',type=int,default=1000);p.add_argument('--retry-failed',action='store_true');a=p.parse_args()
    archive=a.archive.resolve();index=json.loads((archive/'metadata/ci-index.json').read_text())
    if not index['full_archive_restore_verified']:raise ValueError('archive not fully verified')
    rows=[x for x in index['entries'] if x['model_id']==a.model and (not a.version or x['version'] in a.version)]
    unique={}
    for row in rows:
        sha=row['original_sha256']
        if not re.fullmatch('[0-9a-f]{64}',sha) or row['availability']!='verified-local' or not row['full_restore_sha256_verified']:raise ValueError('bad archive row')
        unique.setdefault(sha,[]).append(row)
    report={'reviewed_weft_sha':ANCHOR,'model':a.model,'static_only':True,'originals':{}}
    if a.output.exists():
        report=json.loads(a.output.read_text())
        if (report['reviewed_weft_sha'],report['model'],report['static_only'])!=(ANCHOR,a.model,True):raise ValueError('wrong resume report')
    a.scratch.mkdir(parents=True,exist_ok=True)
    # Preserve aliases added by a later broader selection and permit an explicit retry of failed extraction.
    for sha,aliases in unique.items():
        if sha not in report['originals']:continue
        existing=report['originals'][sha]['aliases']
        for row in aliases:
            alias={'version':row['version'],'channel':row['channel'],'key':row['official_object_key']}
            if alias not in existing:existing.append(alias)
        if a.retry_failed and report['originals'][sha]['status']!='static-classified':del report['originals'][sha]
    for n,(sha,aliases) in enumerate((item for item in unique.items() if item[0] not in report['originals']),1):
        if n>a.limit:break
        row=aliases[0];record={'aliases':[{'version':r['version'],'channel':r['channel'],'key':r['official_object_key']} for r in aliases],'firmware_sha256':sha,'authoritative_native_preflight':'not-run','native_sync':'not-run'}
        try:
            with tempfile.TemporaryDirectory(prefix='stock-profile-',dir=a.scratch) as td:
                src=Path(td)/'stock';dst=Path(td)/'rootfs.img'
                subprocess.run([sys.executable,str(archive/'restore.py'),'--key',row['official_object_key'],'--output',str(src)],cwd=archive,check=True,stdout=subprocess.DEVNULL)
                if src.stat().st_size!=row['original_size_bytes']:raise ValueError('archive restored size mismatch')
                record.update(legacy.extract(src,dst,sha) if row['format']=='signed' else modern(src,dst,a.model,sha))
                record.update(contract.inspect(dst));record['status']='static-classified'
        except (OSError,subprocess.SubprocessError,ValueError) as e:
            record['status']='failed-static-extraction-or-classification';record['error_class']=type(e).__name__
        report['originals'][sha]=record
        tmp=a.output.with_suffix('.tmp');tmp.write_text(json.dumps(report,indent=2)+'\n');tmp.replace(a.output)
        print(row['version'],a.model,record['status'],record.get('reviewed_weft_expected_profile','unknown'),flush=True)
    tmp=a.output.with_suffix('.tmp');tmp.write_text(json.dumps(report,indent=2)+'\n');tmp.replace(a.output)
if __name__=='__main__':main()
