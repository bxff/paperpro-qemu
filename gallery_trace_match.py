#!/usr/bin/env python3
"""Correlate sampled physical drive codes with locally supplied vendor LUTs.

This is diagnostic only: a matching voltage sequence is not an optical color
measurement. Do not assign a target state unless all admissible matches agree.
The low-three-bit code mapping is an explicit hypothesis, not established by
this program. No firmware tables are emitted; only match metadata.
"""
import argparse,collections,json
from pathlib import Path
from gallery_waveforms import unpack_container,tables,transition

def match_trace(raw,trace):
    catalog=collections.defaultdict(list)
    for mode,temp,phase in tables(unpack_container(raw)):
        for old in range(32):
            for target in range(32):
                codes=''.join(str(v&7) for v in transition(phase,old,target)).strip('0')
                if len(codes)>=4 and sum(c!='0' for c in codes)>=4:
                    catalog[codes].append((mode,temp,old,target))
    by_first=collections.defaultdict(list)
    for codes,matches in catalog.items():by_first[codes[0]].append((codes,matches))
    results=[]
    for sample in trace['samples']:
        s=sample['codes']
        if len(s)!=trace['frames'] or any(c not in '01234567' for c in s):raise ValueError('invalid sample')
        active=sum(c!='0' for c in s)
        fits=[]
        for start,c in enumerate(s):
            if c=='0':continue
            for codes,matches in by_first[c]:
                if s.startswith(codes,start):
                    coverage=sum(c!='0' for c in codes)
                    fits.append((coverage,start,len(codes),matches))
        fits.sort(key=lambda f:(-f[0],f[1],-f[2]))
        best=[]
        for coverage,start,span,matches in fits[:5]:
            best.append(dict(start=start,span=span,covered_active=coverage,
                             matches=len(matches),modes=sorted({x[0] for x in matches}),
                             target_states=sorted({x[3] for x in matches})))
        results.append(dict(x=sample['x'],y=sample['y'],active=active,best=best))
    return dict(mapping_hypothesis='vendor symbol & 7',catalog_sequences=len(catalog),samples=results)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('waveform',type=Path);p.add_argument('trace',type=Path)
    a=p.parse_args();print(json.dumps(match_trace(a.waveform.read_bytes(),json.loads(a.trace.read_text())),indent=2))
