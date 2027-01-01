#!/usr/bin/env python3
"""Select a deterministic batch of exact official firmware objects for CI."""
import argparse
import json
from pathlib import Path
SMOKE = {'3.14.1.10', '3.27.1.0', '3.29.1.0'}
FULL_GROUPS = ('native-ui', 'register', 'usb', 'digitizer-nfc', 'wifi', 'bt-panel', 'board-sensors', 'board-power')


def select(catalogue, lane, offset=0, count=256, keys=None, suite="native-ui", groups=None):
    if suite not in {"native-ui", "full"}:
        raise ValueError("invalid suite")
    if lane not in {'all', 'stable', 'beta', 'smoke'}:
        raise ValueError('invalid lane')
    if type(offset) is not int or type(count) is not int or offset < 0 or not 1 <= count <= 256:
        raise ValueError('invalid batch offset or count')
    rows = catalogue['include']
    if len({r['key'] for r in rows}) != len(rows):
        raise ValueError('duplicate exact firmware key')
    selected = [r for r in rows if lane == 'all' or r['channel'] == lane or
                (lane == 'smoke' and r['channel'] == 'stable' and r['version'] in SMOKE)]
    if keys is not None:
        if not isinstance(keys,list) or not keys or any(not isinstance(k,str) for k in keys) or len(set(keys))!=len(keys) or len(keys)>256:
            raise ValueError('expected unique nonempty exact firmware keys')
        if offset!=0 or count!=256:raise ValueError('explicit keys cannot be combined with offset/count')
        known={r['key'] for r in selected}
        if set(keys)-known:raise ValueError('unknown exact firmware key or wrong lane')
        selected=[r for r in selected if r['key'] in set(keys)]
    batch = selected[offset:offset+count]
    if not batch:
        raise ValueError('empty firmware batch')
    if len({(r['channel'],r['version']) for r in batch})!=len(batch):
        raise ValueError('ambiguous channel/version; cannot name CI jobs uniquely')
    default_groups = FULL_GROUPS if suite == 'full' else ('native-ui',)
    if groups is not None:
        if not isinstance(groups,list) or not groups or any(not isinstance(g,str) for g in groups) or len(set(groups))!=len(groups) or set(groups)-set(default_groups):
            raise ValueError('invalid or duplicate explicit hardware groups')
        groups=tuple(g for g in default_groups if g in groups)
    else:groups=default_groups
    if len(batch)*len(groups)>256:
        raise ValueError('full suite exceeds GitHub matrix limit; use smaller explicit batches')
    return {'include': [{**{k:r[k] for k in ('version','channel','key')}, 'group':group} for r in batch for group in groups]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('catalog',type=Path); p.add_argument('--lane',choices=('all','stable','beta','smoke'),default='smoke')
    p.add_argument('--offset',type=int,default=0); p.add_argument('--count',type=int,default=256)
    p.add_argument('--keys',default='',help='JSON array of exact official object keys; optional targeted retries')
    p.add_argument('--suite',choices=('native-ui','full'),default='native-ui')
    p.add_argument('--groups',default='',help='optional exact JSON array of hardware group names')
    a=p.parse_args(); keys=json.loads(a.keys) if a.keys.strip() else None
    groups=json.loads(a.groups) if a.groups.strip() else None
    print(json.dumps(select(json.loads(a.catalog.read_text()),a.lane,a.offset,a.count,keys,a.suite,groups),separators=(',',':')))

if __name__=='__main__':main()
