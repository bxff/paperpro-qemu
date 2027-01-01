#!/usr/bin/env python3
"""Discover official published firmware, download a single verified CI fixture.
No firmware is shipped or cached as a public CI artifact.
Source: vendor's public S3 bucket also used by reManager's versions.go.
"""
import argparse
import contextlib
import hashlib
import json
import re
import sys
import subprocess
import tempfile
import shutil
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'repo'))
from eink_emulator.catalogue import load_catalogue
from eink_emulator.firmware import import_package, firmware_directory, firmware_for
from eink_emulator.ftvdb import Release, fetch, file_digest

BUCKET='https://remarkable-software.s3.us-east-2.amazonaws.com/'
NS={'s':'http://s3.amazonaws.com/doc/2006-03-01/'}
DEVICES={'remarkable-paper-pro':'ferrari','remarkable-2':'rm2','remarkable-1':'rm1'}
VERSION=re.compile(r'[0-9]+(?:\.[0-9]+){3}')
SHA256=re.compile(r'[0-9a-f]{64}')


def vendor_request(url, method='GET'):
    return urllib.request.urlopen(urllib.request.Request(url, method=method,
        headers={'User-Agent':'remarkable-emulator-ci/1'}),timeout=60)


def catalogue(model,channel="all"):
    name=DEVICES[model]
    pattern=re.compile(r'(beta/)?remarkable-(?:production-image|production-memfault-image|ct-prototype-image)-([0-9]+(?:\.[0-9]+){3})-'+re.escape(name)+r'-public\.swu')
    result={};token=None;seen=set()
    while True:
        q={'list-type':'2'}
        if token:q['continuation-token']=token
        with vendor_request(BUCKET+'?'+urllib.parse.urlencode(q)) as r:
            page=ET.fromstring(r.read())
        for child in page.findall('s:Contents',NS):
            key=child.findtext('s:Key',namespaces=NS) or ''
            m=pattern.fullmatch(key)
            if not m:continue
            v=m.group(2);lane='beta' if m.group(1) else 'stable'
            if channel!='all' and lane!=channel: continue
            row={'model':model,'version':v,'channel':lane,'key':key,'size':int(child.findtext('s:Size',namespaces=NS)),
                 'modified':child.findtext('s:LastModified',namespaces=NS),'etag':child.findtext('s:ETag',namespaces=NS)}
            if key in result and result[key]!=row:raise ValueError('conflicting firmware object '+key)
            result[key]=row
        if page.findtext('s:IsTruncated',namespaces=NS)!='true':break
        token=page.findtext('s:NextContinuationToken',namespaces=NS)
        if not token or token in seen:raise ValueError('invalid continuation token')
        seen.add(token)
    return sorted(result.values(),key=lambda row:(tuple(int(x) for x in row['version'].split('.')),row['channel']!='stable',row['key']))


def registry_sha256(row):
    # A pinned, exact-object historical digest from Codexctl; beta aliases are
    # deliberately not assumed identical to stable image objects.
    if row.get('model')!='remarkable-paper-pro':return None
    pins=json.loads((ROOT/'evidence'/'codexctl-ferrari-registry.json').read_text())
    return next((p['sha256'] for p in pins if p['key']==row['key'] and p['version']==row['version']),None)


def metadata(row):
    url=BUCKET+urllib.parse.quote(row['key'],safe='/')
    with vendor_request(url,'HEAD') as r:
        digest=r.headers.get('x-amz-meta-sha256','').lower()
        size=int(r.headers['Content-Length'])
        etag=r.headers.get('ETag')
    if size!=row['size'] or (row.get('etag') and row['etag']!=etag):
        raise ValueError('vendor object size or ETag changed')
    pin=registry_sha256(row)
    if digest and not SHA256.fullmatch(digest):raise ValueError('invalid vendor SHA256')
    if pin and not SHA256.fullmatch(pin):raise ValueError('invalid registry SHA256')
    if digest and pin and digest!=pin:raise ValueError('vendor and independently recorded registry SHA256 disagree')
    return {**row,'url':url,'sha256':digest or pin,'digest_source':'vendor' if digest else ('codexctl-pinned' if pin else 'observed-official'), 'etag':etag}


def download_unpinned(row,package):
    # No upstream SHA is available for several historical beta keys. Download
    # from the vendor's own HTTPS endpoint, require the same ETag and length,
    # calculate and retain SHA256. This is observed provenance, not a claim of a
    # pre-existing independently published checksum. Never use an arbitrary mirror.
    if not row['etag']:raise ValueError('no stable vendor object identity')
    package.parent.mkdir(parents=True,exist_ok=True)
    part=package.with_suffix(package.suffix+'.part')
    req=urllib.request.Request(row['url'],headers={'User-Agent':'remarkable-emulator-ci/1','If-Match':row['etag']})
    try:
        with urllib.request.urlopen(req,timeout=120) as response,part.open('wb') as output:
            if response.headers.get('ETag')!=row['etag'] or int(response.headers['Content-Length'])!=row['size']:
                raise ValueError('vendor object changed during download')
            shutil.copyfileobj(response,output,1024*1024)
        if part.stat().st_size!=row['size']:raise ValueError('truncated official download')
        row['sha256']=file_digest(part,'sha256');part.replace(package)
        return package
    finally:
        part.unlink(missing_ok=True)


def stock_identity(rootfs, version):
    os_release=subprocess.check_output(['debugfs','-R','cat /usr/lib/os-release',str(rootfs)],stderr=subprocess.DEVNULL,text=True)
    if f'IMG_VERSION="{version}"' not in os_release.splitlines():
        raise ValueError('imported rootfs does not contain the requested stock firmware')
    with tempfile.TemporaryDirectory(prefix='stock-xochitl-') as td:
        exe=Path(td)/'xochitl'
        subprocess.run(['debugfs','-R',f'dump /usr/bin/xochitl {exe}',str(rootfs)],check=True,stderr=subprocess.DEVNULL)
        if not exe.is_file() or exe.stat().st_size==0:raise ValueError('missing stock Xochitl executable')
        return file_digest(exe,'sha256')

def driver_manifest_capabilities(rootfs):
    """Inspect stock kernel module manifests; absent driver is not a QEMU bug."""
    def read(command):
        return subprocess.check_output(['debugfs','-R',command,str(rootfs)],stderr=subprocess.DEVNULL)
    module_root='/usr/lib/modules'
    listing=read('ls -p '+module_root).decode(errors='replace')
    if not listing.strip():
        module_root='/lib/modules'
        listing=read('ls -p '+module_root).decode(errors='replace')
    names=re.findall(r'/\d+/040755/\d+/\d+/([A-Za-z0-9.+_-]+)//',listing)
    names=[n for n in names if n not in ('.','..')]
    if len(names)!=1:return {'bootlog_driver':None,'mu_driver':None,'apbh_driver':None}
    root=module_root+'/'+names[0]
    parts=[read('cat '+root+'/'+name) for name in ('modules.dep','modules.builtin','modules.alias','modules.builtin.modinfo')]
    # Unknown/missing manifests never justify silently skipping a native test.
    if not all(parts):
        return {'bootlog_driver':None,'mu_driver':None,'apbh_driver':None}
    manifest=b'\n'.join(parts).decode(errors='replace').lower()
    checks={
        'bootlog_driver':r'bootlog\.ko|remarkable,bootlog',
        'mu_driver':r'imx[-_]mailbox\.ko|fsl,imx(?:8mm|6sx)-mu(?:c\*|\s|\x00|$)',
        'apbh_driver':r'mxs[-_]dma\.ko|fsl,imx7d-dma-apbh|fsl,imx28-dma-apbh',
    }
    return {key:bool(re.search(pattern,manifest)) for key,pattern in checks.items()}

def board_identity(rootfs):
    """Find actual board configurations embedded in the vendor's signed FIT."""
    path='/boot/fitImage'
    stat=subprocess.check_output(['debugfs','-R',f'stat {path}',str(rootfs)],stderr=subprocess.DEVNULL,text=True)
    link=re.search(r'Fast link dest: "([A-Za-z0-9._+-]+)"',stat)
    if link:path='/boot/'+link.group(1)
    with tempfile.TemporaryDirectory(prefix='stock-fit-') as td:
        image=Path(td)/'fit'
        subprocess.run(['debugfs','-R',f'dump {path} {image}',str(rootfs)],check=True,stderr=subprocess.DEVNULL)
        if not image.is_file():raise ValueError('stock FIT is missing')
        info=subprocess.check_output(['dumpimage','-l',str(image)],text=True,stderr=subprocess.STDOUT)
        revisions=sorted(set(re.findall(r'Configuration \d+ \(conf-[^\n]*ferrari-rev-([cdef])\.dtb\)',info)))
        if not set(revisions)&{'e','f'}:raise ValueError('FIT does not support modeled E/F Paper Pro revisions')
        revision='F' if 'f' in revisions else 'E'
        # Inspect the selected actual DTB instead of inferring hardware from
        # version numbers. FIT configuration's fdt property identifies image.
        configs=subprocess.check_output(['fdtget','-l',str(image),'/configurations'],text=True).splitlines()
        chosen=[c for c in configs if c.endswith(f'ferrari-rev-{revision.lower()}.dtb')]
        if len(chosen)!=1:raise ValueError('ambiguous selected FIT configuration')
        fdt=subprocess.check_output(['fdtget','-t','s',str(image),'/configurations/'+chosen[0],'fdt'],text=True).strip()
        images=re.findall(r'^ Image (\d+) \(([^\n]+)\)',info,re.MULTILINE)
        indices=[int(n) for n,key in images if key==fdt]
        if len(indices)!=1:raise ValueError('ambiguous FIT DTB image')
        dtb=Path(td)/'selected.dtb'
        subprocess.run(['dumpimage','-T','flat_dt','-p',str(indices[0]),'-o',str(dtb),str(image)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        def compatible(node,expected):
            r=subprocess.run(['fdtget','-t','s',str(dtb),node,'compatible'],text=True,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            return r.returncode==0 and expected in r.stdout.split()
        return {'fit_sha256':file_digest(image,'sha256'),'fit_configurations':revisions,'pcba_revision':revision,
                'selected_dtb_sha256':file_digest(dtb,'sha256'),
                'stock_driver_capabilities':driver_manifest_capabilities(rootfs),
                'board_capabilities':{'boot_time_counter':compatible('/boot-time-counter','remarkable,ferrari-btc'),
                                      'bootlog_node':compatible('/bootlog','remarkable,bootlog'),
                                      'hall_gpio_keys':compatible('/gpio-hall-sensors','gpio-keys')}}


def archived_metadata(model, version, object_key, record, package):
    """Offline owner-supplied verified archive entry, not a public pin claim."""
    if model not in DEVICES or object_key is None or package is None:
        raise ValueError('private archive record requires exact model, object key and package')
    pattern=re.compile(r'(beta/)?remarkable-(?:production-image|production-memfault-image|ct-prototype-image)-'+re.escape(version)+'-'+re.escape(DEVICES[model])+r'-public\.swu')
    if not pattern.fullmatch(object_key):
        raise ValueError('invalid exact archive SWU key')
    if (record.get('status')!='verified' or record.get('format')!='swu' or record.get('key')!=object_key
            or record.get('device')!=DEVICES[model] or record.get('version')!=version
            or record.get('channel')!=('beta' if object_key.startswith('beta/') else 'stable')
            or record.get('verification') not in ('pinned-sha256','vendor-https-size-etag-and-computed-sha256','exact-sha256-canonical-alias')):
        raise ValueError('private archive identity or verification mismatch')
    digest=record.get('sha256')
    url=urllib.parse.urlsplit(record.get('url',''))
    if (not isinstance(digest,str) or not SHA256.fullmatch(digest) or url.scheme!='https'
            or url.netloc!='remarkable-software.s3.us-east-2.amazonaws.com'
            or urllib.parse.unquote(url.path.lstrip('/'))!=object_key or url.query or url.fragment):
        raise ValueError('invalid archived original identity')
    package=Path(package)
    if not package.is_file() or package.is_symlink() or package.stat().st_size!=record.get('size') or file_digest(package,'sha256')!=digest:
        raise ValueError('local package does not match private archived original')
    return {key:record.get(key) for key in ('version','channel','key','size','modified','etag','url','sha256')} | {
        'model':model,'digest_source':'private-verified-archive','archive_verification':record['verification']}


def prepare(model,version,local_package=None,object_key=None,private_archive_record=None):
    if not VERSION.fullmatch(version):raise ValueError('exact four-component version required')
    if private_archive_record is not None:
        selected=archived_metadata(model,version,object_key,private_archive_record,local_package)
    else:
        selected=next((r for r in catalogue(model) if r['version']==version and (object_key is None or r['key']==object_key)),None)
        if selected is None:raise ValueError('version not in official public inventory')
        selected=metadata(selected)
    definition=load_catalogue()[model]
    destination=firmware_directory(model,version)
    marker=destination/'ci-vendor.json'
    if marker.is_file():
        saved=json.loads(marker.read_text())
        if selected['sha256'] and saved['sha256']!=selected['sha256']:raise ValueError('vendor release digest changed')
        if not selected['sha256']:
            if saved.get('key')!=selected['key'] or saved.get('etag')!=selected['etag']:raise ValueError('unverified object alias or changed ETag')
            selected['sha256']=saved['sha256']
        files=firmware_for(model,definition,version)
        if saved['artifacts']!={k:file_digest(v,'sha256') for k,v in files.items()}:
            raise ValueError('prepared firmware contents changed')
        identity=stock_identity(files['rootfs'],version)
        if saved.get('xochitl_sha256',identity)!=identity:raise ValueError('stored editor identity changed')
        board=board_identity(files['rootfs']) if model=='remarkable-paper-pro' else {}
        if saved.get('fit_sha256',board.get('fit_sha256'))!=board.get('fit_sha256'):raise ValueError('stored FIT changed')
        if saved.get('selected_dtb_sha256',board.get('selected_dtb_sha256'))!=board.get('selected_dtb_sha256'):raise ValueError('selected DTB changed')
        if 'xochitl_sha256' not in saved or any(saved.get(k)!=v for k,v in board.items()):
            saved.update(board,xochitl_sha256=identity);marker.write_text(json.dumps(saved,indent=2)+'\n')
        return {**saved,**selected,**board,'artifacts':saved['artifacts'],'xochitl_sha256':identity}
    if destination.exists():raise ValueError('refuse replacing an existing untracked firmware fixture')
    if local_package:
        package=Path(local_package).resolve()
        if not selected['sha256'] or package.stat().st_size!=selected['size'] or file_digest(package,'sha256')!=selected['sha256']:
            raise ValueError('local package does not match official firmware')
    else:
        dest=ROOT/'repo'/'build'/'downloads'/selected['key']
        if selected['sha256']:
            rel=Release(version,0,selected['modified'],'',(selected['url'],),selected['sha256'])
            # Upstream fetch logs to stdout; keep this CLI's JSON output parseable.
            with contextlib.redirect_stdout(sys.stderr):
                package=fetch(rel,dest)
        else:
            package=download_unpinned(selected,dest)
    files=import_package(model,definition,package,destination)
    result={**selected,'artifacts':{k:file_digest(v,'sha256') for k,v in files.items()},'xochitl_sha256':stock_identity(files['rootfs'],version)}
    if model=='remarkable-paper-pro':result.update(board_identity(files['rootfs']))
    marker.write_text(json.dumps(result,indent=2)+'\n')
    if local_package is None:package.unlink()
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',choices=DEVICES,default='remarkable-paper-pro')
    p.add_argument('--version',help='prepare one exact version; catalog only if omitted')
    p.add_argument('--object-key',help='exact vendor object key to distinguish beta and stable')
    p.add_argument('--channel',choices=('all','stable','beta'),default='all')
    p.add_argument('--local-package',type=Path)
    p.add_argument('--private-archive-record',type=Path,help='verified owner-only archive record; offline original SHA check')
    args=p.parse_args()
    if args.local_package and not args.version:p.error('--local-package requires --version')
    if args.object_key and not args.version:p.error('--object-key requires --version')
    record=None
    if args.private_archive_record:
        if not args.version or not args.object_key or not args.local_package:p.error('--private-archive-record requires exact --version, --object-key, --local-package')
        record=json.loads(args.private_archive_record.read_text())
    if args.version:print(json.dumps(prepare(args.model,args.version,args.local_package,args.object_key,record),indent=2))
    else:print(json.dumps({'include':catalogue(args.model,args.channel)},indent=2))

if __name__=='__main__':main()
