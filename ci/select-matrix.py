#!/usr/bin/env python3
"""Select a deterministic batch of exact official firmware objects for CI."""
import argparse
import json
from pathlib import Path
SMOKE = {'3.14.1.10', '3.27.1.0', '3.29.1.0'}


def select(catalogue, lane, offset=0, count=256):
    if lane not in {'all', 'stable', 'beta', 'smoke'}:
        raise ValueError('invalid lane')
    if type(offset) is not int or type(count) is not int or offset < 0 or not 1 <= count <= 256:
        raise ValueError('invalid batch offset or count')
    rows = catalogue['include']
    if len({r['key'] for r in rows}) != len(rows):
        raise ValueError('duplicate exact firmware key')
    selected = [r for r in rows if lane == 'all' or r['channel'] == lane or
                (lane == 'smoke' and r['channel'] == 'stable' and r['version'] in SMOKE)]
    batch = selected[offset:offset+count]
    if not batch:
        raise ValueError('empty firmware batch')
    return {'include': [{k:r[k] for k in ('version','channel','key')} for r in batch]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('catalog',type=Path); p.add_argument('--lane',choices=('all','stable','beta','smoke'),default='smoke')
    p.add_argument('--offset',type=int,default=0); p.add_argument('--count',type=int,default=256)
    a=p.parse_args(); print(json.dumps(select(json.loads(a.catalog.read_text()),a.lane,a.offset,a.count),separators=(',',':')))

if __name__=='__main__':main()
