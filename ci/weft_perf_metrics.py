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

def awk_monitor():
    # POSIX awk script. Match only the exact quoted ASCII path or exact hex
    # bytes inside a bounded array. Flush on path match (not the next signal).
    return r'''
function emit() {
    if (!seen && serial != "" && stamp != "") {
        print serial, stamp
        fflush()
        seen=1
    }
}
function consume(s,  end,tokens,n,i,part) {
    end=index(s,"]")
    if (end) s=substr(s,1,end-1)
    gsub(/[[:space:]]/,"",s)
    if (s !~ /^[0-9a-fA-F]*$/) { collecting=0; return }
    hex=hex tolower(s)
    if (length(hex)>length(targethex)) { collecting=0; return }
    if (end) {
        if (hex==targethex) emit()
        collecting=0
    }
}
/^signal / {
    serial=""; stamp=""; seen=0; collecting=0; hex=""
    if ($0 !~ /interface=no\.remarkable\.sync\.Synchronizer; member=documentFinished$/) next
    for (i=1;i<=NF;i++) {
        if ($i ~ /^serial=[0-9]+$/) serial=substr($i,8)
        if ($i ~ /^time=[0-9]+\.[0-9]+$/) stamp=substr($i,6)
    }
    next
}
/^(method call|method return|error) / { serial=""; collecting=0; next }
serial!="" && !seen {
    if (index($0,"array of bytes \"" target "\"")) { emit(); next }
    if (index($0,"array of bytes [")) {
        hex=""; collecting=1
        consume(substr($0,index($0,"array of bytes [")+16))
        next
    }
    if (collecting) consume($0)
}
'''

class SignalCollector:
    def __init__(self):
        import threading
        self.condition=threading.Condition()
        self.events=[]
    def arrive(self, serial, stamp, now_ns):
        if not re.fullmatch(r'[0-9]{1,10}',serial) or not re.fullmatch(r'[0-9]{1,12}\.[0-9]{1,9}',stamp):
            raise ValueError('malformed monitor event')
        event={'serial':int(serial),'guestRealtimeSeconds':float(stamp),'hostArrivalMs':now_ns/1e6}
        with self.condition:
            key=(event['serial'],event['guestRealtimeSeconds'])
            if any((e['serial'],e['guestRealtimeSeconds'])==key for e in self.events):
                raise ValueError('duplicate monitor event')
            if len(self.events)>=64:raise ValueError('too many monitor events')
            self.events.append(event)
            self.condition.notify_all()
    def snapshot(self):
        with self.condition:return list(self.events)
    def wait(self, count, timeout):
        with self.condition:
            if not self.condition.wait_for(lambda:len(self.events)>count,timeout):
                raise TimeoutError('no exact-page D-Bus callback during observation window')
            return self.events[count]
