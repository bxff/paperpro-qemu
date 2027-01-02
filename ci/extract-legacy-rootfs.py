#!/usr/bin/env python3
"""Extract a local exact full CrAU v1 rootfs; no downloads or vendor bits.
Schema: chromiumos/platform/update_engine update_metadata.proto blob
6c2b88892ee930ae15574c7f07ad0ccc68e3d9a8. Only original data-replacement
operations are implemented; reject deltas, unsupported operations or bad hashes.
The outer payload SHA must come from the verified authorized local archive.
"""
import argparse,bz2,hashlib,json,struct
from pathlib import Path

MAX_PARTITION=1024*1024*1024
MAX_OP=64*1024*1024

def varint(raw,i):
    value=0
    for shift in range(0,70,7):
        if i>=len(raw):raise ValueError('truncated protobuf varint')
        b=raw[i];i+=1;value|=(b&127)<<shift
        if not b&128:
            if value>=1<<64:raise ValueError('protobuf varint overflow')
            return value,i
    raise ValueError('protobuf varint too long')

def fields(raw):
    i=0
    while i<len(raw):
        tag,i=varint(raw,i);field,wire=tag>>3,tag&7
        if not field:raise ValueError('invalid protobuf field')
        if wire==0:value,i=varint(raw,i)
        elif wire==2:
            n,i=varint(raw,i)
            if i+n>len(raw):raise ValueError('truncated protobuf field')
            value=raw[i:i+n];i+=n
        elif wire in (1,5):
            n=8 if wire==1 else 4
            if i+n>len(raw):raise ValueError('truncated protobuf fixed field')
            value=raw[i:i+n];i+=n
        else:raise ValueError('unsupported protobuf encoding')
        yield field,wire,value

def one(rows,number,wire,default=None):
    matches=[(w,v) for n,w,v in rows if n==number]
    if not matches:return default
    if len(matches)!=1 or matches[0][0]!=wire:raise ValueError('bad protobuf scalar')
    return matches[0][1]

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def extract(src,dst,expected):
    if digest(src)!=expected:raise ValueError('outer original payload SHA256 mismatch')
    with src.open('rb') as f:
        if f.read(4)!=b'CrAU':raise ValueError('not a CrAU payload')
        raw=f.read(16)
        if len(raw)!=16:raise ValueError('truncated CrAU header')
        version,n=struct.unpack('>QQ',raw)
        if version!=1 or not 1<=n<=16*1024*1024:raise ValueError('requires bounded CrAU v1')
        manifest=f.read(n)
        if len(manifest)!=n:raise ValueError('truncated manifest')
        rows=list(fields(manifest));block=one(rows,3,0,4096)
        if block!=4096 or one(rows,12,0,0)!=0 or one(rows,8,2) is not None:raise ValueError('requires full original 4KiB rootfs payload')
        partition=list(fields(one(rows,9,2,b'')));size=one(partition,1,0);sha=one(partition,2,2)
        if not isinstance(size,int) or not 1<=size<=MAX_PARTITION or not isinstance(sha,bytes) or len(sha)!=32:raise ValueError('missing rootfs size/hash')
        data_base=20+n;data_end=data_base+one(rows,4,0,src.stat().st_size-data_base)
        if not data_base<=data_end<=src.stat().st_size:raise ValueError('invalid signature offset')
        occupied=[];ops=0;operation_count=sum(k==1 for k,_,_ in rows);short_final_extent=False
        try:
            with dst.open('xb') as out:
                out.truncate(size)
                for field,wire,op in rows:
                    if field!=1:continue
                    if wire!=2:raise ValueError('invalid rootfs operation')
                    op=list(fields(op));typ=one(op,1,0);offset=one(op,2,0,0);length=one(op,3,0,0)
                    if typ not in (0,1) or any(k in (4,5) for k,_,_ in op):raise ValueError('unsupported/base-dependent install operation')
                    extents=[]
                    for k,w,extent in op:
                        if k!=6:continue
                        if w!=2:raise ValueError('invalid destination extent')
                        x=list(fields(extent));start=one(x,1,0);count=one(x,2,0)
                        if start is None or count is None or not 0<count or start*block>=size:raise ValueError('out-of-bounds destination extent')
                        extents.append((start*block,count*block))
                    total=sum(count for _,count in extents)
                    if not 0<total<=MAX_OP or not 0<length<=MAX_OP or not data_base<=data_base+offset<=data_base+offset+length<=data_end:raise ValueError('invalid operation size/offset')
                    f.seek(data_base+offset);blob=f.read(length)
                    if len(blob)!=length:raise ValueError('truncated operation')
                    blob_sha=one(op,8,2)
                    if blob_sha is not None and blob_sha!=hashlib.sha256(blob).digest():raise ValueError('operation blob SHA256 mismatch')
                    if typ==1:
                        decoder=bz2.BZ2Decompressor();data=decoder.decompress(blob,max_length=total+1)
                        if not decoder.eof or decoder.unused_data:raise ValueError('invalid bzip2 operation framing or length')
                    else:data=blob
                    # Original early full CrAU packages may describe the final
                    # nominal compression-chunk extent beyond the logical
                    # partition. Accept only the observed single last bzip2
                    # replacement whose decoded bytes end EXACTLY at the
                    # embedded partition size. No out-of-range data is written.
                    overflow=any(start+count>size for start,count in extents)
                    if overflow:
                        if (typ!=1 or ops+1!=operation_count or len(extents)!=1
                                or len(data)!=size-extents[0][0]):raise ValueError('out-of-bounds destination extent')
                        extents=[(extents[0][0],len(data))];total=len(data);short_final_extent=True
                    if not len(data)<=total or len(data)<=total-block:raise ValueError('invalid replacement length')
                    data=data.ljust(total,b'\0');pos=0
                    for start,count in extents:
                        out.seek(start);out.write(data[pos:pos+count]);pos+=count;occupied.append((start,start+count))
                    ops+=1
                if not ops:raise ValueError('no rootfs install operations')
            spans=sorted(occupied)
            if any(a[1]>b[0] for a,b in zip(spans,spans[1:])):raise ValueError('overlapping rootfs extents')
            result=digest(dst)
            if result!=sha.hex():raise ValueError('extracted rootfs manifest SHA256 mismatch')
        except BaseException:
            # Only remove our newly created file; never overwrite input/destination.
            if 'out' in locals():dst.unlink(missing_ok=True)
            raise
    return {'outer_sha256':expected,'rootfs_sha256':result,'rootfs_bytes':size,'operations':ops,'short_final_extent':short_final_extent}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('payload',type=Path);p.add_argument('output',type=Path);p.add_argument('--sha256',required=True);a=p.parse_args()
    print(json.dumps(extract(a.payload,a.output,a.sha256),indent=2))
