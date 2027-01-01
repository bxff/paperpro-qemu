#!/usr/bin/env python3
"""Inspect a locally supplied Gallery 3 waveform file without distributing it.

Decodes the outer compressed container and the per-mode/per-temperature
transition tables. 32×32 transitions are indexed by old/new five-bit states.
The returned values are vendor 4-bit drive symbols, NOT physical RGB pixels.
Keep waveform input and expanded LUTs out of source control.
"""
import argparse, hashlib, json, struct
from pathlib import Path

MAX_CONTAINER=1_048_576
MAX_TABLE=16*1024*1024
STATE_COUNT=32
TRANSITIONS=STATE_COUNT**2


def unpack_container(raw):
    if len(raw)<16: raise ValueError('short waveform container')
    buf=bytes(b^8 for b in raw)
    payload_len,version,kind,_=struct.unpack('>4I',buf[:16])
    if payload_len!=len(buf)-16 or version!=1 or kind!=0x20000:
        raise ValueError('unexpected waveform container header')
    payload=buf[16:]; out=bytearray()
    # Each token contains a little-endian distance, copy length, and a
    # trailing literal. The final token can omit its literal; the inner
    # header's declared size determines whether zero padding is needed.
    for at in range(0,len(payload),4):
        token=payload[at:at+4]
        if len(token)<3:raise ValueError('incomplete compression token')
        distance=int.from_bytes(token[:2],'little'); count=token[2]
        if count and not 0<distance<=len(out):raise ValueError('invalid backward reference')
        if len(out)+count+1>MAX_CONTAINER:raise ValueError('expanded waveform too large')
        for _ in range(count):out.append(out[-distance])
        if len(token)==4:out.append(token[3])
    if len(out)<48:raise ValueError('short decoded waveform')
    declared=int.from_bytes(out[4:8],'little')
    if declared!=len(out):raise ValueError(f'decoded length {len(out)} != header {declared}')
    return bytes(out)


def offset(buf,at):
    if at<0 or at+4>len(buf):raise ValueError('offset table outside waveform')
    n=int.from_bytes(buf[at:at+4],'little')&0xffffff
    if n>=len(buf):raise ValueError('offset outside waveform')
    return n


def unpack_rle(buf,start,stop,toggle):
    """Decode standard packed phase run lengths; reject malformed streams."""
    p=start;out=bytearray()
    while p<len(buf):
        value=buf[p];p+=1
        if value==stop:return bytes(out)
        if value==toggle:
            end=buf.find(bytes([toggle]),p)
            if end<0:raise ValueError('unterminated literal waveform block')
            out.extend(buf[p:end]);p=end+1
        else:
            if p>=len(buf):raise ValueError('truncated waveform run')
            count=buf[p]+1;p+=1;out.extend([value]*count)
        if len(out)>MAX_TABLE:raise ValueError('waveform phase table too large')
    raise ValueError('missing waveform terminator')


def tables(buf):
    root=offset(buf,32);modes=buf[37]+1;temperatures=buf[38]+1
    if modes>64 or temperatures>64 or buf[40]==buf[41]:raise ValueError('unsupported table dimensions')
    # Layout observed from exact stock firmware's public-facing phase API:
    # index = previous 5-bit state | (target 5-bit state << 5), per frame.
    for mode in range(modes):
        mode_ptr=offset(buf,root+4*mode)
        for temp in range(temperatures):
            phase=unpack_rle(buf,offset(buf,mode_ptr+4*temp),buf[40],buf[41])
            if not phase or len(phase)%(TRANSITIONS//2):raise ValueError('invalid phase dimensions')
            yield mode,temp,phase


def transition(phase,previous,target):
    if not(0<=previous<STATE_COUNT and 0<=target<STATE_COUNT):raise ValueError('state out of range')
    index=previous|(target<<5);stride=TRANSITIONS//2;off=index//2
    return [(phase[i+off]>>(4*(index%2)))&15 for i in range(0,len(phase),stride)]


def report(raw):
    buf=unpack_container(raw);rows=[]
    for m,t,data in tables(buf):
        codes=sorted({byte&15 for byte in data}|{byte>>4 for byte in data})
        rows.append({'mode':m,'temperature_index':t,'frames':len(data)//(TRANSITIONS//2),'drive_symbols':codes})
    return {'sha256':hashlib.sha256(raw).hexdigest(),'decoded_bytes':len(buf),'states':STATE_COUNT,
            'temperature_thresholds':list(buf[48:48+buf[38]+2]),'tables':rows}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('file',type=Path);a=p.parse_args()
    print(json.dumps(report(a.file.read_bytes()),indent=2))
