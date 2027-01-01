#!/usr/bin/env python3
"""Small read-only Qt QML debug transport client.

Only a locally bound developer-mode endpoint (normally via SSH) is supported.
Only fixed, read-only UI projections and no mutating engine commands are exposed.
The protocol is public in Qt Creator's qmldebugconnection/qpacketprotocol and
baseenginedebugclient source. This client uses QDataStream 5.15 or older.
"""
import argparse, json, socket, struct
from dataclasses import dataclass
MAX_PACKET=16*1024*1024
SERVER='QDeclarativeDebugServer';CLIENT='QDeclarativeDebugClient'
ENGINE='QmlDebugger';INSPECTOR='QmlInspector'

def i32(v):return struct.pack('>i',v)
def blob(b):return struct.pack('>I',len(b))+b
def string(s):return blob(s.encode('utf-16-be'))
def string_list(xs):return i32(len(xs))+b''.join(map(string,xs))
def frame(b):
    if len(b)>MAX_PACKET:raise ValueError('packet too large')
    return struct.pack('<I',len(b)+4)+b

def hello_packet():return frame(string(SERVER)+i32(0)+i32(1)+string_list([ENGINE,INSPECTOR])+i32(19)+b'\x01')
ROOT_PROBE='JSON.stringify({kind:String(contentItem),width:contentItem.width,height:contentItem.height,children:contentItem.children.length,visible:typeof visible==="boolean"?visible:null,active:typeof active==="boolean"?active:null})'
# Only these fixed local expressions can be sent. Do not accept arbitrary JS
# or map a click to programmatic signal emission. Use actual input after rechecking.
UI_SNAPSHOT=r"""JSON.stringify((function(root,wvisible,wactive){
 var out=[],seen=0,lim=1500,W=root.width,H=root.height;
 function finite(v){return typeof v==='number' && isFinite(v);}
 function label(v){return typeof v==='string'?v.trim().slice(0,200):'';}
 function intersect(a,b){var x=Math.max(a[0],b[0]),y=Math.max(a[1],b[1]);return [x,y,Math.min(a[2],b[2]),Math.min(a[3],b[3])];}
 function walk(item,path,depth,clip,enabled){
  if(!item||depth>50||++seen>lim||item.visible===false||item.opacity===0)return;
  enabled=enabled&&item.enabled!==false;
  var r=null,w=item.width,h=item.height;
  if(finite(w)&&finite(h)&&w>0&&h>0&&typeof item.mapToItem==='function'){
   var p0=item.mapToItem(null,0,0),p1=item.mapToItem(null,w,0),p2=item.mapToItem(null,0,h),p3=item.mapToItem(null,w,h);
   r=intersect([Math.min(p0.x,p1.x,p2.x,p3.x),Math.min(p0.y,p1.y,p2.y,p3.y),Math.max(p0.x,p1.x,p2.x,p3.x),Math.max(p0.y,p1.y,p2.y,p3.y)],clip);
  }
  var name=label(item.objectName),text='',type=String(item).split('(')[0],input=typeof item.echoMode==='number';
  var icon=label(item.iconName); if(!icon&&typeof item.icon==='string')icon=label(item.icon);
  if(!icon&&item.icon&&typeof item.icon==='object'){icon=label(item.icon.name);if(!icon&&item.icon.source!==undefined){var iconurl=String(item.icon.source);if(/^(qrc:|:\/).*\.(svg|png)$/.test(iconurl))icon=label(iconurl.split('/').pop());}}
  var src=item.source!==undefined?String(item.source):'';
  if(!src&&item.iconSource!==undefined)src=String(item.iconSource);
  if(!icon&&/^(qrc:|:\/).*\.(svg|png)$/.test(src))icon=src.split('/').pop();
  var action=item.action&&typeof item.action==='object'?item.action:null;
  if(action&&!icon){icon=label(action.iconName);if(!icon&&action.icon&&typeof action.icon==='object'){icon=label(action.icon.name);if(!icon&&action.icon.source!==undefined){var actionurl=String(action.icon.source);if(/^(qrc:|:\/).*\.(svg|png)$/.test(actionurl))icon=label(actionurl.split('/').pop());}}}
  if(!input){
   text=label(item.text)||label(item.title)||label(item.label)||label(item.accessibleName)||label(item.toolTipText)||label(item.toolTip);
   if(!text){try{if(item.Accessible)text=label(item.Accessible.name);}catch(e){}}
   if(!text&&action)text=label(action.text)||label(action.toolTip);
  }
  var scroll=typeof item.flick==='function'&&item.interactive!==false&&((finite(item.contentHeight)&&item.contentHeight>h)||(finite(item.contentWidth)&&item.contentWidth>w));
  var press=typeof item.clicked==='function'||typeof item.pressed==='boolean'||typeof item.toggled==='function'||typeof item.acceptedButtons==='number'||typeof item.tapped==='function';
  if(r&&r[2]>r[0]&&r[3]>r[1]&&(text||name||press||scroll||input||icon)){
   out.push({path:path,role:input?'input':press?'control':scroll?'scroll':'label',type:type,text:text,name:name,icon:icon,enabled:enabled,bounds:[Math.round(r[0]),Math.round(r[1]),Math.round(r[2]-r[0]),Math.round(r[3]-r[1])]});
  }
  var next=(item.clip===true&&r)?r:clip;
  if(next[2]<=next[0]||next[3]<=next[1])return;
  var kids=item.children;if(kids)for(var i=0;i<kids.length&&seen<lim;i++)walk(kids[i],path+'.'+i,depth+1,next,enabled);
 }
 walk(root,'0',0,[0,0,W,H],true);return {width:W,height:H,visited:seen,truncated:seen>=lim,elements:out,window_visible:wvisible,window_active:wactive};
})(contentItem,typeof visible==="boolean"?visible:null,typeof active==="boolean"?active:null))"""

def fixed_projection_packet(ident,root_id,engine_id,kind='snapshot'):
    if kind not in ('snapshot','probe'):raise ValueError('unknown UI projection')
    expr=UI_SNAPSHOT if kind=='snapshot' else ROOT_PROBE
    return frame(string(ENGINE)+blob(blob(b'EVAL_EXPRESSION')+i32(ident)+i32(root_id)+string(expr)+i32(engine_id)))

def query_packet(command,ident,extra=b''):
    if command not in (b'LIST_ENGINES',b'LIST_OBJECTS',b'FETCH_OBJECT'):
        raise ValueError('only read-only inspection commands allowed')
    return frame(string(ENGINE)+blob(blob(command)+i32(ident)+extra))

class Reader:
    def __init__(self,buf):self.buf=buf;self.pos=0
    def take(self,n):
        if n<0 or n>MAX_PACKET or self.pos+n>len(self.buf):raise ValueError('truncated Qt packet')
        s=self.buf[self.pos:self.pos+n];self.pos+=n;return s
    def i32(self):return struct.unpack('>i',self.take(4))[0]
    def u32(self):return struct.unpack('>I',self.take(4))[0]
    def byte(self):return self.take(1)[0]
    def blob(self):
        n=self.u32();return b'' if n==0xffffffff else self.take(n)
    def string(self):return self.blob().decode('utf-16-be')
    def list_count(self):
        n=self.u32();
        if n>100000:raise ValueError('list too large')
        return n
    def string_list(self):return [self.string() for _ in range(self.list_count())]
    def doubles(self):return [struct.unpack('>d',self.take(8))[0] for _ in range(self.list_count())]
    def end(self):return self.pos==len(self.buf)


def decode_frames(raw):
    p=0
    while p+4<=len(raw):
        n=struct.unpack_from('<I',raw,p)[0]
        if n<4 or n>MAX_PACKET:raise ValueError('invalid packet length')
        if p+n>len(raw):break
        yield raw[p+4:p+n];p+=n

def decode_hello(payload):
    r=Reader(payload)
    if r.string()!=CLIENT or r.i32()!=0 or r.i32()!=1:raise ValueError('unexpected hello')
    names=r.string_list(); versions=r.doubles() if not r.end() else []
    stream=r.i32() if not r.end() else 12
    return {'services':dict(zip(names,versions)) if versions else names,'stream_version':stream}



def consume_hello(frames):
    """Qt 6.5 may deliver asynchronous OBJECT_CREATED before its hello.
    Reject other pre-handshake frames, and require the advertised engine.
    Frames after hello remain available to the request-ID decoder.
    """
    for index,payload in enumerate(frames):
        if index>=100000:raise ValueError('too many pre-handshake frames')
        service=Reader(payload).string()
        if service==CLIENT:
            hello=decode_hello(payload)
            if ENGINE not in hello['services']:raise RuntimeError('QML engine service not advertised')
            return hello
        if service!=ENGINE:raise ValueError('unexpected pre-handshake service')
        messages=list(payload_messages(payload))
        if not messages or any(r.blob()!=b'OBJECT_CREATED' or r.i32()!=-1 for r in messages):
            raise ValueError('unexpected pre-handshake engine reply')
    raise ValueError('missing Qt hello')

def payload_messages(payload):
    r=Reader(payload);service=r.string()
    if service!=ENGINE:return
    while not r.end():yield Reader(r.blob())


def decode_engines(payload,ident=1):
    for r in payload_messages(payload):
        typ=r.blob();i=r.i32()
        if typ==b'LIST_ENGINES_R' and i==ident:
            return [{'name':r.string(),'id':r.i32()} for _ in range(r.list_count())]
    return None


def decode_object_header(r):
    # QUrl serializes encoded URL as QByteArray; object ID and parent/context
    # IDs are real Qt debugger IDs. Limit published properties later to UI.
    return {'source':r.blob().decode(errors='replace'),'line':r.i32(),'column':r.i32(),
            'qml_id':r.string(),'object_name':r.string(),'type':r.string(),
            'id':r.i32(),'context_id':r.i32(),'parent_id':r.i32()}


def decode_context(r,depth=0):
    if depth>=128:raise ValueError('context depth limit')
    name=r.string();ident=r.i32();children=[decode_context(r,depth+1) for _ in range(r.list_count())]
    objects=[decode_object_header(r) for _ in range(r.list_count())]
    return {'name':name,'id':ident,'contexts':children,'objects':objects}


def decode_projection(payload,ident):
    for r in payload_messages(payload):
        typ=r.blob();i=r.i32()
        if typ==b'EVAL_EXPRESSION_R' and i==ident:
            qtype=r.u32();null=r.byte()
            if qtype!=10 or null:raise ValueError(f'expected QString QVariant, got {qtype}/{null}')
            return json.loads(r.string())
    return None

def decode_context_response(payload,ident=2):
    for r in payload_messages(payload):
        typ=r.blob();i=r.i32()
        if typ==b'LIST_OBJECTS_R' and i==ident:return decode_context(r)
    return None

def windows_from_context(context):
    """Find native window candidates from the actual object tree, not a page map."""
    found=[]
    def walk(c):
        for obj in c['objects']:
            if 'window' in obj['type'].lower() and obj['parent_id']==-1:
                found.append(obj)
        for child in c['contexts']:walk(child)
    walk(context)
    return found

class Client:
    """Same host-side client over loopback TCP/SSH forwarding, or test stream."""
    def __init__(self,port,timeout=20):
        self.sock=socket.create_connection(('127.0.0.1',port),timeout=timeout)
        self.sock.settimeout(timeout);self.sock.sendall(hello_packet());self.hello=consume_hello(iter(self._recv,None))
        if ENGINE not in self.hello['services']:raise RuntimeError('QML engine service not advertised')
        self.next_id=1
    def close(self):self.sock.close()
    def _read(self,n):
        b=bytearray()
        while len(b)<n:
            data=self.sock.recv(n-len(b))
            if not data:raise EOFError('QML debug connection closed')
            b.extend(data)
        return bytes(b)
    def _recv(self):
        n=struct.unpack('<I',self._read(4))[0]
        if not 4<=n<=MAX_PACKET:raise ValueError('invalid packet length')
        return self._read(n-4)
    def engines(self):
        ident=self.next_id;self.next_id+=1;self.sock.sendall(query_packet(b'LIST_ENGINES',ident))
        while True:
            r=decode_engines(self._recv(),ident)
            if r is not None:return r
    def window_probe(self,root_id,engine_id):
        ident=self.next_id;self.next_id+=1;self.sock.sendall(fixed_projection_packet(ident,root_id,engine_id,'probe'))
        while True:
            result=decode_projection(self._recv(),ident)
            if result is not None:return result
    def snapshot(self,root_id,engine_id):
        ident=self.next_id;self.next_id+=1;self.sock.sendall(fixed_projection_packet(ident,root_id,engine_id))
        while True:
            result=decode_projection(self._recv(),ident)
            if result is not None:return result
    def contexts(self,engine_id):
        ident=self.next_id;self.next_id+=1;self.sock.sendall(query_packet(b'LIST_OBJECTS',ident,i32(engine_id)))
        while True:
            r=decode_context_response(self._recv(),ident)
            if r is not None:return r

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--local-port',type=int,required=True);args=ap.parse_args()
    c=Client(args.local_port)
    try:
        e=c.engines(); print(json.dumps({'engines':e,'contexts':[c.contexts(x['id']) for x in e]},indent=2))
    finally:c.close()
