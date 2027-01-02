#!/usr/bin/env python3
"""Diagnostic stock RM2 WBF decoder and exact observed voltage-lane matcher.
Use only locally supplied WBF. Output aggregate transition metadata, never
expanded vendor LUTs. Reference: Modos-Labs/Glider utils/wbf_waveform_dump.
"""
from collections import defaultdict
from pathlib import Path
import argparse
import hashlib
import json
import zlib

MAX_SIZE=2*1024*1024
STATES=32
STRIDE=STATES*STATES//4
MAX_EXPANDED=32*1024*1024

def pointer(raw,at,check=True):
    if at<0 or at+4>len(raw):raise ValueError('truncated WBF pointer')
    p=raw[at:at+4]
    if check and (sum(p[:3])&255)!=p[3]:raise ValueError('pointer checksum mismatch')
    result=int.from_bytes(p[:3],'little')
    if result>=len(raw):raise ValueError('pointer outside WBF')
    return result

def phase(raw,at,end,toggle):
    start=at;out=bytearray();compressed=True
    while at<len(raw):
        v=raw[at];at+=1
        if v==end:
            if at>=len(raw) or (sum(raw[start:at])&255)!=raw[at]:
                raise ValueError('phase checksum mismatch')
            if not out or len(out)%STRIDE:raise ValueError('phase shape mismatch')
            return bytes(out)
        if v==toggle:
            compressed=not compressed
        elif compressed:
            if at>=len(raw):raise ValueError('truncated RLE count')
            n=raw[at]+1;at+=1
            out.extend([v]*n)
        else:out.append(v)
        if len(out)>MAX_SIZE:raise ValueError('phase exceeds bound')
    raise ValueError('missing phase end')

def catalog(raw):
    if not 48<=len(raw)<=MAX_SIZE or int.from_bytes(raw[4:8],'little')!=len(raw):
        raise ValueError('invalid WBF size')
    if zlib.crc32(b'\0'*4+raw[4:])!=int.from_bytes(raw[:4],'little'):
        raise ValueError('invalid WBF CRC32')
    if raw[36]!=4:raise ValueError('only 32-state, 2-bit WBF is supported')
    modes,temps=raw[37]+1,raw[38]+1
    if modes>16 or temps>32 or modes*temps>256 or raw[40]==raw[41]:raise ValueError('invalid WBF dimensions')
    root=pointer(raw,32,False);decoded={};total=0
    for m in range(modes):
        mode=pointer(raw,root+4*m)
        for t in range(temps):
            p=pointer(raw,mode+4*t)
            if p not in decoded:
                data=phase(raw,p,raw[40],raw[41])
                total+=len(data)
                if total>MAX_EXPANDED:raise ValueError('expanded WBF exceeds bound')
                decoded[p]=data
            yield m,t,decoded[p]

def sequences(raw):
    matches=defaultdict(list)
    for m,t,table in catalog(raw):
        for old in range(STATES):
            for dst in range(STATES):
                i=old+dst*STATES
                # GND and keep are equivalent for the approximate integrator.
                codes=''.join(str((table[f+i//4]>>(2*(i%4)))&3) for f in range(0,len(table),STRIDE)).replace('3','0').strip('0')
                if codes and len(codes)>=4: matches[codes].append((m,t,old,dst))
    return matches

def report(raw,trace):
    matches=sequences(raw)
    lens={len(c) for c in matches};result=[]
    for s in trace['samples']:
        c=s['codes']
        if len(c)!=trace['frames'] or any(x not in '0123?' for x in c):raise ValueError('invalid sampled source lane')
        value=s['before']
        for cmd in c:
            if cmd=='1':value=max(0,value-32)
            elif cmd=='2':value=min(255,value+32)
        normalized=c.replace('3','0')
        hits=[]
        for at in range(len(c)):
            if normalized[at] not in '12':continue
            for n in lens:
                if at+n>len(normalized):continue
                options=matches.get(normalized[at:at+n])
                if options:
                    hits.append((sum(x in '12' for x in normalized[at:at+n]),at,n,options))
        hits.sort(key=lambda x:(-x[0],x[1],-x[2]))
        result.append(dict(x=s['x'],y=s['y'],before=s['before'],after=s['after'],
            linear_replay=value,linear_replay_matches=value==s['after'],
            active=sum(x in '12' for x in c),missing=c.count('?'),
            best=[dict(covered_active=h[0],start=h[1],frames=h[2],
                       modes=sorted({x[0] for x in h[3]}),
                       target_states=sorted({x[3] for x in h[3]}),matches=len(h[3]))
                  for h in hits[:4]]))
    return dict(wbf_sha256=hashlib.sha256(raw).hexdigest(),states=STATES,
                catalog_sequences=len(matches),observed_frames=trace['frames'],samples=result)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('wbf',type=Path);p.add_argument('trace',type=Path);a=p.parse_args()
    print(json.dumps(report(a.wbf.read_bytes(),json.loads(a.trace.read_text())),indent=2))
