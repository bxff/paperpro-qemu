#!/usr/bin/env python3
"""Independent synthetic parser tests; no vendor waveform bytes required."""
import struct
from gallery_waveforms import unpack_container,unpack_rle,tables,transition,report

def fixture():
    b=bytearray(0x38)
    b[32:36]=struct.pack('<I',0x30);b[37]=b[38]=0;b[40]=0xff;b[41]=0xfc
    b[0x30:0x34]=struct.pack('<I',0x34);b[0x34:0x38]=struct.pack('<I',0x38)
    b.extend([0x21,255,0x21,255,0xff]);b[4:8]=struct.pack('<I',len(b))
    tokens=b''.join(bytes((0,0,0,v)) for v in b)
    raw=struct.pack('>4I',len(tokens),1,0x20000,0)+tokens
    return bytes(v^8 for v in raw),bytes(b)
raw,inner=fixture();assert unpack_container(raw)==inner
rows=list(tables(inner));assert len(rows)==1
m,t,phase=rows[0];assert m==t==0 and len(phase)==512
assert transition(phase,0,0)==[1] and transition(phase,1,0)==[2]
assert report(raw)['tables']==[{'mode':0,'temperature_index':0,'frames':1,'drive_symbols':[1,2]}]
assert unpack_rle(bytes([1,1,0xfc,2,3,0xfc,4,0,0xff]),0,0xff,0xfc)==bytes([1,1,2,3,4])
for malformed in (raw[:-1], b'bad'):
    try:unpack_container(malformed)
    except ValueError:pass
    else:raise AssertionError('accepted malformed outer file')
try:unpack_rle(bytes([0xfc,0,1]),0,0xff,0xfc)
except ValueError:pass
else:raise AssertionError('accepted unterminated RLE')
print('PASS: independent synthetic Gallery 3 container, RLE, transition indexing and malformed-input validation')
