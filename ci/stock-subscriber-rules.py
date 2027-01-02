"""Conservative actual D-Bus match rule observation, not a Qt handler oracle."""
import collections,json,re
HEADER=re.compile(r'^method call time=[0-9.]+ sender=(:[0-9]+\.[0-9]+) -> destination=org\.freedesktop\.DBus serial=[0-9]+ path=/org/freedesktop/DBus; interface=org\.freedesktop\.DBus; member=(AddMatch|RemoveMatch)$')
PART=re.compile(r"([a-zA-Z0-9_]+)\s*=\s*'([^'\\]*)'")
UNIQUE=re.compile(r':[0-9]+\.[0-9]+')
TARGET={'type':'signal','interface':'no.remarkable.sync.Synchronizer','member':'documentFinished','path':'/Synchronizer'}
def parse(raw,names,owner):
    if not names or not all(UNIQUE.fullmatch(n) for n in names) or not UNIQUE.fullmatch(owner):raise ValueError('invalid native unique names')
    if len(raw)>262144:raise ValueError('oversized D-Bus match capture')
    counts=collections.Counter();events=unparsed=0;lines=raw.splitlines()
    for i,line in enumerate(lines):
        h=HEADER.fullmatch(line)
        if not h or h.group(1) not in names:continue
        events+=1
        if i+1>=len(lines) or not lines[i+1].strip().startswith('string '):unparsed+=1;continue
        try:rule=json.loads(lines[i+1].strip()[7:])
        except (ValueError,TypeError):unparsed+=1;continue
        if not isinstance(rule,str):unparsed+=1;continue
        fields={}
        for field in rule.split(','):
            m=PART.fullmatch(field.strip())
            if not m or m.group(1) in fields:fields={};break
            fields[m.group(1)]=m.group(2)
        if not fields:unparsed+=1;continue
        key=(h.group(1),tuple(sorted(fields.items())))
        counts[key]+=1 if h.group(2)=='AddMatch' else -1
    included=[]
    for (sender,items),count in counts.items():
        if count<=0:continue
        f=dict(items)
        if any(k in f and f[k]!=v for k,v in TARGET.items()):continue
        if 'sender' in f and f['sender'] not in ('no.remarkable.sync',owner):continue
        if 'path_namespace' in f and f['path_namespace'] not in ('/','/Synchronizer'):continue
        # Rules with arg matching or unusual routing qualifiers may match only
        # some payloads. Do not assert exact consumer subscription based on them.
        known={'type','sender','interface','member','path','path_namespace'}
        item={'connection':sender,'count':count,
              'explicit_documentFinished':f.get('member')=='documentFinished',
              'explicit_sync_interface':f.get('interface')==TARGET['interface'],
              'explicit_sync_sender':f.get('sender') in ('no.remarkable.sync',owner),
              'unknown_payload_or_routing_constraints':bool(f.keys()-known)}
        included.append(item)
    return {'xochitl_match_requests_observed':events,'unparsed_requests':unparsed,
            'possible_documentFinished_requested_matches':included,
            'scope':'observed requested AddMatch minus RemoveMatch; not proof bus accepted or a Qt callback ran'}
