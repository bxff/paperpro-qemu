"""Exact requested Legacy execute/reply/signal evidence from guest D-Bus.
Guest realtime deltas are diagnostic only, not physical pipeline timing.
"""
import re
from decimal import Decimal
HEAD=re.compile(r'^(method call|method return|signal|error) time=([0-9]+\.[0-9]+) sender=(:[0-9]+\.[0-9]+) -> destination=(\(null destination\)|[^ ]+) serial=([0-9]+)(?: (.*))?$')
MEMBER=re.compile(r'(?:^|; )member=([a-zA-Z0-9_]+)$')
REPLY=re.compile(r'(?:^| )reply_serial=([0-9]+)(?: |$)')
def parse(raw,owner):
    if len(raw)>262144 or not re.fullmatch(r':[0-9]+\.[0-9]+',owner):raise ValueError('invalid execute trace inputs')
    messages=[]
    for line in raw.splitlines():
        m=HEAD.fullmatch(line)
        if not m:continue
        kind,stamp,sender,dest,serial,rest=m.groups();rest=rest or ''
        member=MEMBER.search(rest);reply=REPLY.search(rest)
        messages.append({'type':kind,'time':Decimal(stamp),'sender':sender,'destination':dest,'serial':int(serial),'member':member.group(1) if member else None,'reply_serial':int(reply.group(1)) if reply else None})
    calls=[m for m in messages if m['type']=='method call' and m['member']=='execute' and m['destination'] in (owner,'no.remarkable.sync')]
    if len(calls)!=1:raise ValueError('expected exactly one native execute call')
    call=calls[0]
    replies=[m for m in messages if m['type'] in ('method return','error') and m['sender']==owner and m['destination']==call['sender'] and m['reply_serial']==call['serial']]
    if len(replies)!=1 or replies[0]['type']!='method return':raise ValueError('missing unique successful native execute reply')
    reply=replies[0];signals=[m for m in messages if m['type']=='signal' and m['sender']==owner and m['time']>=call['time'] and m['member'] in ('isSyncingChanged','finished','pathsDeleted','documentFinished','syncProgressChanged')]
    names=[m['member'] for m in signals]
    if names!=['isSyncingChanged','isSyncingChanged','finished','pathsDeleted']:raise ValueError('empty execute signal sequence not isolated')
    if reply['time']<call['time'] or any(b['time']<a['time'] for a,b in zip(signals,signals[1:])):raise ValueError('guest clock order invalid')
    return {'call_serial':call['serial'],'reply_serial':reply['serial'],'reply_before_first_signal':messages.index(reply)<messages.index(signals[0]),'reply_to_first_signal_guest_ms':float((signals[0]['time']-reply['time'])*1000),'call_to_reply_guest_ms':float((reply['time']-call['time'])*1000),'signal_members':names,'timing_scope':'guest D-Bus monitor realtime, synthetic empty execute; not physical/browser latency'}
