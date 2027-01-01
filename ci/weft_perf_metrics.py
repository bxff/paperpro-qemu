"""Parse only exact page matches from stock D-Bus monitor output.
Returns synthetic signal metadata, no monitor body or credentials."""
import re
HEADER = re.compile(r'^signal time=(\d+\.\d+) .*?serial=(\d+) .*?interface=no\.remarkable\.sync\.Synchronizer; member=documentFinished$')
def matching_signals(raw, path):
    signals=[]
    # dbus-monitor may render printable byte arrays as quoted strings, or hex.
    fields=raw.splitlines()
    for i,line in enumerate(fields):
        h=HEADER.fullmatch(line)
        if not h:
            continue
        body=[]
        for candidate in fields[i+1:]:
            if candidate.startswith(('signal ','method call ','method return ','error ')):break
            body.append(candidate)
        joined='\n'.join(body)
        if ('"'+path+'"') in joined:
            found=True
        else:
            found=False
            for array in re.findall(r'array of bytes\s*\[([^]]*)\]',joined,re.S):
                if not re.fullmatch(r'(?:\s*[0-9a-fA-F]{2}\s*)+',array):continue
                if bytes.fromhex(array)==path.encode():found=True;break
        if found:signals.append({'guestRealtimeSeconds':float(h.group(1)),'serial':int(h.group(2))})
    return signals

def process_cpu(raw):
    """Linux proc PID/stat user/system CPU ticks (14 and 15).
    The command name may contain spaces and parentheses."""
    lines=raw.splitlines()
    if len(lines)!=2:return None
    if not lines[0].isdigit():return None
    hz=int(lines[0])
    if hz<=0:return None
    try:
        pid=int(lines[1].split(' ',1)[0])
        tail=lines[1].rsplit(')',1)[1].split()
        return {'pid':pid,'ticksPerSecond':hz,'userTicks':int(tail[11]),'systemTicks':int(tail[12])}
    except (ValueError,IndexError):
        return None
