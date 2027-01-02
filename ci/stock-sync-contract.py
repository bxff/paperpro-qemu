#!/usr/bin/env python3
"""Static preclassification of the exact original stock Qt sync XML.
Not a native daemon/boot/sync pass. The actual reviewed Weft --check-dbus-profile
and ordinary cloud roundtrip are separate required gates. No vendor binaries
are written or returned. Criteria mirror reviewed Weft 397bd000 dbus.rs.
"""
import argparse,hashlib,json,re,subprocess,xml.etree.ElementTree as ET
from pathlib import Path
INTERFACE='no.remarkable.sync.Synchronizer'

def contract(raw):
    profiles=[];selected=[]
    for chunk in raw.split(b'\0'):
        for m in re.finditer(rb'<interface[^\x00]*?</interface>',chunk):
            try:node=ET.fromstring(m.group())
            except ET.ParseError:continue
            if node.tag!='interface' or node.get('name')!=INTERFACE:continue
            members={}
            for item in node:
                if item.tag not in ('method','signal'):continue
                name=item.get('name');direction='in' if item.tag=='method' else 'out'
                members.setdefault((item.tag,name),[]).append(tuple((a.get('direction',direction),a.get('type')) for a in item.findall('arg')))
            def has(kind,name,*types):
                d='in' if kind=='method' else 'out'
                return members.get((kind,name))==[tuple((d,t) for t in types)]
            compatible=(has('signal','documentFinished','(ay)','a(ay)','a(ay)') or has('signal','documentFinished','(ay)','(aay)','(aay)'))
            current=(compatible and has('method','execute','(asasasb)') and has('method','releaseEntryLock','(ay)') and (has('method','authTokenChanged','(bay(is))') or has('method','authTokenChanged','(bay((i)s))')) and has('method','networkAvailabilityChanged','b') and has('method','setProtocolFlag','u') and has('method','setAvailableDiskSpace','x') and has('method','requestAbortAndCleanup') and has('signal','syncStatusChanged','(i)','s') and has('signal','syncProgressChanged','(iidiibi)') and has('signal','documentProgress','(ay)','d','(i)') and (has('signal','pathsDeleted','a(ay)') or has('signal','pathsDeleted','(aay)')) and has('signal','inactiveEntriesChanged','a(ay)') and has('signal','entryFailed','(ay)') and has('signal','updateRequired') and has('signal','requestTokenRefresh'))
            legacy=compatible and has('method','execute','s','(asasasb)') and has('method','releaseEntryLock','s') and has('signal','isSyncingChanged','b')
            profiles.append('current' if current else 'legacy' if legacy else 'unsupported')
            selected.append({name:[[t for _,t in args] for args in members.get((kind,name),[])] for kind,name in [('method','execute'),('method','releaseEntryLock'),('signal','documentFinished'),('signal','isSyncingChanged')]})
    return {'expected_xml_profile':profiles[0] if profiles and len(set(profiles))==1 else 'unsupported','interfaces_found':len(profiles),'selected_signatures':selected}

def inspect(image):
    def read(path):
        return subprocess.check_output(['debugfs','-R','cat '+path,str(image)],stderr=subprocess.DEVNULL)
    candidates=[]
    for service,binary in [('rm-sync.service','/usr/bin/rm-sync'),('sync.service','/usr/bin/sync')]:
        unit=read('/lib/systemd/system/'+service)
        if not re.search(rb'^ExecStart='+re.escape(binary.encode())+rb'(?:[ \t].*)?$',unit,re.M):continue
        raw=read(binary)
        if not raw.startswith(b'\x7fELF'):raise ValueError('stock sync executable is not an ELF')
        candidates.append({'service':service,'executable':binary,'executable_sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),**contract(raw)})
    result={'classification':'static-only','native_preflight':'not-run','native_sync':'not-run','stock_candidates':candidates}
    if len(candidates)==1 and candidates[0]['service']=='rm-sync.service' and candidates[0]['expected_xml_profile']!='unsupported':
        result['reviewed_weft_expected_profile']=candidates[0]['expected_xml_profile']
    else:result['reviewed_weft_expected_profile']='unsupported'
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('rootfs',type=Path);a=p.parse_args();print(json.dumps(inspect(a.rootfs),indent=2))
