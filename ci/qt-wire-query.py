"""Validate a bounded actual Qt registered signature report (no body data)."""
import re
NAMES=('QByteArray','QString','bool','dot_lab_no_such_qt_type','entry::Id','entry::file::Paths','rmsync::BatchStatus','rmsync::ProgressStats','rmsync::ExecuteRequest')
CONTROLS={'QByteArray':'ay','QString':'s','bool':'b','dot_lab_no_such_qt_type':'UNREGISTERED'}
def parse(raw):
    if len(raw)>2048:raise ValueError('oversized Qt signature report')
    lines=raw.splitlines()
    if len(lines)!=len(NAMES)+1 or lines[-1]!='END':raise ValueError('incomplete Qt signature report')
    out={}
    for expected,line in zip(NAMES,lines):
        name,sep,sig=line.partition('=')
        if sep!='=' or name!=expected or name in out or not re.fullmatch(r'(?:[a-z(){}]{1,63}|UNREGISTERED|NO_SIGNATURE|INVALID_SIGNATURE)',sig):
            raise ValueError('invalid Qt signature row')
        out[name]=sig
    if any(out[k]!=v for k,v in CONTROLS.items()):raise ValueError('Qt ABI controls failed')
    return out
