#!/usr/bin/env python3
"""Inventory actual stock DT configurations in legacy FIT or AHAB-wrapped FIT.

Only derived metadata is emitted: names, compatibility strings, register
cells, hashes and enabled-node paths. No vendor DT/kernel bytes are copied
to the report. Not a signature verifier and not a declaration of support.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

MAGIC = b'\xd0\x0d\xfe\xed'
MAX_FIT = 128 << 20


def string_list(value):
    if not value or value[-1] != 0:
        raise ValueError('unterminated FDT string')
    return value[:-1].decode('utf-8').split('\0')


def one_string(value):
    values = string_list(value)
    if len(values) != 1:
        raise ValueError('expected one FDT string')
    return values[0]


def parse_fdt(data):
    if len(data) < 40:
        raise ValueError('truncated FDT header')
    magic, size, start, strings, reserve, version, last, _, slen, blen = struct.unpack_from('>10I', data)
    if (magic != 0xd00dfeed or version != 17 or not 16 <= last <= 17
            or not 40 <= size <= len(data) or not 40 <= start <= size
            or not 40 <= strings <= size or not 40 <= reserve < size
            or start+blen>size or strings+slen>size or start%4):
        raise ValueError('invalid FDT header')
    if start < strings+slen and strings < start+blen:
        raise ValueError('overlapping FDT blocks')
    nodes = {}
    stack = []
    pos = start
    end = start+blen
    def word():
        nonlocal pos
        if pos+4>end:raise ValueError('truncated FDT word')
        result=struct.unpack_from('>I',data,pos)[0];pos+=4;return result
    while pos<end:
        token=word()
        if token==1:
            zero=data.find(b'\0',pos,end)
            if zero<0:raise ValueError('unterminated FDT node')
            name=data[pos:zero].decode('utf-8')
            if '/' in name or (not stack and name) or (stack and not name):
                raise ValueError('invalid FDT node')
            pos=(zero+4)&~3
            stack.append(name)
            path='/'.join(stack) or '/'
            if path in nodes:raise ValueError('duplicate FDT node')
            nodes[path]={}
        elif token==2:
            if not stack:raise ValueError('unbalanced FDT end node')
            stack.pop()
        elif token==3:
            if not stack:raise ValueError('FDT property outside node')
            length,offset=word(),word()
            if offset>=slen or pos+length>end:raise ValueError('invalid FDT property')
            p=strings+offset
            zero=data.find(b'\0',p,strings+slen)
            if zero<0:raise ValueError('unterminated FDT property name')
            name=data[p:zero].decode('utf-8')
            props=nodes['/'.join(stack) or '/']
            if name in props:raise ValueError('duplicate FDT property')
            props[name]=data[pos:pos+length]
            pos=(pos+length+3)&~3
        elif token==4:
            continue
        elif token==9:
            if stack or '/' not in nodes:raise ValueError('unbalanced FDT')
            return nodes,size
        else:raise ValueError(f'unknown FDT token {token}')
    raise ValueError('missing FDT end token')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def direct_children(nodes,parent):
    prefix=parent.rstrip('/')+'/'
    return [p for p in nodes if p.startswith(prefix) and '/' not in p[len(prefix):]]


def read_fit(container):
    if len(container)>MAX_FIT:raise ValueError('FIT exceeds inventory limit')
    matches=[]
    offset=0
    while True:
        offset=container.find(MAGIC,offset)
        if offset<0:break
        # Ignore embedded standalone DTBs and coincidental magic. A FIT's
        # root must contain both /images and /configurations, exactly once.
        try:
            fdt,size=parse_fdt(container[offset:])
            if '/images' in fdt and '/configurations' in fdt:
                matches.append((offset,fdt,size))
                offset+=size
                continue
        except (ValueError,UnicodeError):
            pass
        offset+=4
    if len(matches)!=1:raise ValueError('expected one valid FIT in container')
    return matches[0]


def enabled_nodes(nodes):
    result=[]
    enabled={}
    for path,props in nodes.items():
        parent=path.rpartition('/')[0] or '/'
        status=one_string(props['status']) if 'status' in props else 'okay'
        ok=status in ('ok','okay') and (path=='/' or enabled.get(parent,False))
        enabled[path]=ok
        if ok and 'compatible' in props:
            row={'path':path,'compatible':string_list(props['compatible'])}
            if 'reg' in props:
                reg=props['reg']
                if len(reg)%4:raise ValueError('invalid FDT reg cells')
                row['reg_cells']=[f'{v:08x}' for v, in struct.iter_unpack('>I',reg)]
            result.append(row)
    return result


def verified_image(fit,path):
    props=fit.get(path)
    if props is None:raise ValueError(f'missing FIT image: {path}')
    if 'data' not in props:raise ValueError('external-data FIT not supported')
    data=props['data'];verified=False
    for h in direct_children(fit,path):
        p=fit[h]
        if p.get('algo')==b'sha256\0':
            if p.get('value')!=hashlib.sha256(data).digest():
                raise ValueError(f'FIT hash mismatch: {path}')
            verified=True
    if not verified:raise ValueError(f'no SHA256 record: {path}')
    return data


def inventory(container):
    off,fit,size=read_fit(container)
    default=one_string(fit['/configurations']['default'])
    configs=direct_children(fit,'/configurations')
    if '/configurations/'+default not in configs:raise ValueError('missing default configuration')
    trees={};rows=[];kernels={}
    for name in configs:
        cfg=fit[name]
        fdt=one_string(cfg['fdt'])
        kernel=one_string(cfg['kernel'])
        if fdt not in trees:
            blob=verified_image(fit,'/images/'+fdt)
            dtb,length=parse_fdt(blob)
            if length!=len(blob):raise ValueError('noncanonical DTB with trailing bytes')
            trees[fdt]={'sha256':digest(blob),'bytes':length,'model':one_string(dtb['/']['model']),
                'compatible':string_list(dtb['/']['compatible']),'enabled':enabled_nodes(dtb)}
        if kernel not in kernels:
            data=verified_image(fit,'/images/'+kernel)
            props=fit['/images/'+kernel]
            kernels[kernel]={'sha256':digest(data),'bytes':len(data),
                'arch':one_string(props['arch']),'compression':one_string(props['compression']),
                'load':props['load'].hex(),'entry':props['entry'].hex()}
        rows.append({'configuration':name.rsplit('/',1)[1],'fdt':fdt,'kernel':kernel})
    return {'container_sha256':digest(container),'fit_offset':off,'fit_bytes':size,'default':default,
            'configurations':rows,'trees':trees,'kernels':kernels,
            'verification':'embedded SHA256 data checked; AHAB signature not independently verified'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('container',type=Path)
    args=p.parse_args()
    if args.container.stat().st_size>MAX_FIT:p.error('input exceeds size limit')
    print(json.dumps(inventory(args.container.read_bytes()),indent=2))
if __name__=='__main__':main()
