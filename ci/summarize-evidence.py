#!/usr/bin/env python3
"""Summarize synthetic scenario results without packaging guest logs or images."""
import argparse
import hashlib
import json
from pathlib import Path

def summarize(directory):
    source=directory/'results.json'
    raw=source.read_bytes()
    results=json.loads(raw)
    steps=[]
    for result in results:
        if result.get('op')=='not_applicable':
            status='not_applicable'
        elif result.get('skipped'):
            status='skipped'
        elif result.get('passed') is True:
            status='pass'
        else:
            status='fail'
        steps.append({'name':result['name'],'status':status,'seconds':result.get('seconds',0)})
    counts={status:sum(t['status']==status for t in steps)
            for status in ('pass','fail','skipped','not_applicable')}
    return {'run':directory.name,'source_results_sha256':hashlib.sha256(raw).hexdigest(),
            'counts':counts,'steps':steps}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs',nargs='+',type=Path)
    args=parser.parse_args()
    print(json.dumps({'scope':'synthetic functional guest, not physical timing',
                      'runs':[summarize(x) for x in args.runs]},indent=2))
