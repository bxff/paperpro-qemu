#!/usr/bin/env python3
"""Decode only D-Bus framing/header metadata from dbus-monitor --binary.
No body data, account credentials, or raw vendor logs exported. Reject
unrecognized/truncated frames. Used only for synthetic disposable stock tests.
"""
import re,struct
MAX_CAPTURE=2*1024*1024

def align(pos,n):return (pos+n-1)&-n

def headers(raw,*,include_peers=False):
    if len(raw)>MAX_CAPTURE:raise ValueError('oversized D-Bus capture')
    pos=0;result=[];execute_serials=set()
    while pos<len(raw):
        if len(raw)-pos<16 or raw[pos] not in (ord('l'),ord('B')) or raw[pos+3]!=1:raise ValueError('invalid D-Bus fixed header')
        order='<' if raw[pos]==ord('l') else '>'
        typ,flags=raw[pos+1:pos+3];body,serial,fields=struct.unpack_from(order+'III',raw,pos+4)
        start=pos;end=16+fields;total=align(end,8)+body
        if not 1<=typ<=4 or serial==0 or pos+total>len(raw):raise ValueError('invalid D-Bus message extent')
        i=16;out={'type':typ,'flags':flags,'serial':serial}
        while i<end:
            i=align(i,8)
            if i+2>end:raise ValueError('invalid/truncated D-Bus header field')
            code=raw[start+i];i+=1
            n=raw[start+i];i+=1
            if i+n>=end or raw[start+i+n]!=0:raise ValueError('invalid header variant signature')
            sig=raw[start+i:start+i+n];i+=n+1
            if code in {1,2,3,4,5,6,7,8,9} and sig!={1:b'o',2:b's',3:b's',4:b's',5:b'u',6:b's',7:b's',8:b'g',9:b'u'}[code]:raise ValueError('incorrect standard header field type')
            if sig in (b's',b'o'):
                i=align(i,4)
                if i+4>end:raise ValueError('truncated header string size')
                n=struct.unpack_from(order+'I',raw,start+i)[0];i+=4
                if i+n>=end or raw[start+i+n]!=0:raise ValueError('invalid header string')
                value=raw[start+i:start+i+n].decode('utf-8');i+=n+1
            elif sig==b'g':
                if i>=end:raise ValueError('truncated header signature')
                n=raw[start+i];i+=1
                if i+n>=end or raw[start+i+n]!=0:raise ValueError('invalid header signature')
                value=raw[start+i:start+i+n].decode('ascii');i+=n+1
            elif sig==b'u':
                i=align(i,4)
                if i+4>end:raise ValueError('truncated header uint32')
                value=struct.unpack_from(order+'I',raw,start+i)[0];i+=4
            else:raise ValueError('unknown D-Bus header variant')
            name={1:'path',2:'interface',3:'member',4:'error',5:'reply_serial',6:'destination',7:'sender',8:'signature',9:'unix_fds'}.get(code)
            if name:
                if name in out:raise ValueError('duplicate D-Bus header field')
                out[name]=value
        # Retain only the exact sync protocol metadata needed for comparisons.
        # Unique ephemeral peers only; never leak unrelated well-known names.
        peers=tuple(k for k in ('sender','destination') if include_peers and re.fullmatch(r':[0-9]+\.[0-9]+',out.get(k,'')))
        if out.get('interface')=='no.remarkable.sync.Synchronizer' and out.get('member') in ('execute','isSyncingChanged','syncProgressChanged','batchFinished','finished','documentFinished','pathsDeleted'):
            result.append({k:out[k] for k in ('type','serial','member','signature','reply_serial')+peers if k in out})
            if out.get('member')=='execute' and typ==1:execute_serials.add(serial)
        elif typ in (2,3) and out.get('reply_serial') in execute_serials:
            result.append({k:out[k] for k in ('type','serial','signature','reply_serial')+peers if k in out})
        pos+=total
    return result
