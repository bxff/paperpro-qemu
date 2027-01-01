#!/usr/bin/env python3
"""IW612 bootloader and basic HCI regression via actual imx UART3/GPIO."""
import json,os,shlex,struct,subprocess,sys,tempfile
from pathlib import Path
vendor=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else None
os.chdir(Path(__file__).resolve().parent/'repo')
name=sys.argv[1] if len(sys.argv)>1 else 'paperpro-scc-qtest'
fixture=tempfile.NamedTemporaryFile(prefix='iw612-bt-',suffix='.bin')
image=vendor.read_bytes() if vendor else bytes(range(256))*3
fixture.write(image);fixture.flush()
argv=shlex.split(subprocess.check_output(['./eink','run',name,'--headless','--dry-run','--','-nic','none'],text=True).strip())
argv[argv.index('mon:stdio')]='null'
argv[argv.index('-machine')+1]+=f',bt-firmware={vendor or fixture.name}'
qtestdir=tempfile.TemporaryDirectory(prefix='rm-bt-qtest-')
pipe=Path(qtestdir.name)/'qtest';os.mkfifo(str(pipe)+'.in');os.mkfifo(str(pipe)+'.out')
rx=os.fdopen(os.open(str(pipe)+'.out',os.O_RDWR),'r',1)
tx=os.fdopen(os.open(str(pipe)+'.in',os.O_RDWR),'w',1)
p=subprocess.Popen(argv+['-accel','qtest','-snapshot','-monitor','none','-qmp','stdio','-chardev',f'pipe,id=qt,path={pipe}','-qtest','chardev:qt','-qtest-log','/dev/null'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
assert 'QMP' in json.loads(p.stdout.readline())
def qmp(cmd,args=None):
    p.stdin.write(json.dumps({'execute':cmd,'arguments':args or {},'id':cmd})+'\n');p.stdin.flush()
    while True:
        r=json.loads(p.stdout.readline())
        if r.get('id')==cmd:
            assert 'return' in r,r
            return r['return']
qmp('qmp_capabilities')
uart=0x30880000
def q(cmd):
    tx.write(cmd+'\n');tx.flush()
    while True:
        line=rx.readline().strip()
        if line.startswith('IRQ '):continue
        assert line.startswith('OK'),(cmd,line,p.poll())
        return line.split()[1:]
def w(addr,val):q(f'writel {addr:#x} {val:#x}')
def r(addr):return int(q(f'readl {addr:#x}')[0],16)
def crc8(buf):
    crc=255
    for b in buf:
        crc^=b
        for _ in range(8):crc=((crc<<1)^(7 if crc&128 else 0))&255
    return crc
def crc32_be(buf):
    crc=0
    for b in buf:
        crc^=b<<24
        for _ in range(8):crc=((crc<<1)^(0x04c11db7 if crc&0x80000000 else 0))&0xffffffff
    return struct.pack('>I',crc)
def receive(n):
    out=bytearray()
    for _ in range(20000):
        if r(uart+0x98)&1:
            out.append(r(uart)&255)
            if len(out)==n:return bytes(out)
        else:q('clock_step 1000000')
    raise AssertionError(('UART receive timeout',len(out),n,out.hex()))
def send(buf):
    for b in buf:w(uart+0x40,b)
def ack():send(bytes([0x7a,crc8(b'\x7a')]))
def req(size,offset,payload=b'',delay=False):
    frame=receive(10)
    assert frame[0]==0xa7 and frame[-1]==crc8(frame[:-1]),frame.hex()
    assert struct.unpack('<HIH',frame[1:-1])==(size,offset,0),frame.hex()
    assert len(payload)==size
    if delay:
        q('clock_step 300000000')
        assert not (r(uart+0x98)&1),'unexpected duplicate normal firmware request'
    ack();send(payload)
def hci(op,payload=b''):
    send(b'\x01'+struct.pack('<HB',op,len(payload))+payload)
    h=receive(3);assert h[:2]==b'\x04\x0e',h.hex()
    data=receive(h[2]);assert data[:3]==b'\x01'+struct.pack('<H',op),data.hex()
    return data[3:]
try:
    # Actual controller input GPIOs: shared WIFI_3V3 and independent BT reset.
    w(uart+0x80,1);w(uart+0x84,7)
    w(0x30230000,1<<5);w(0x30230004,1<<5)
    w(0x30200000,1<<6);w(0x30200004,1<<6)
    def init_download(delay=False):
        sig=receive(5)
        assert sig[:4]==b'\xab\x01\x76\xc0' and sig[4]==crc8(sig[:4]),sig.hex()
        ack()
        cmd=struct.pack('<III',7,0x70,0);req(16,0,cmd+crc32_be(cmd),delay=delay)
        cmd=struct.pack('<III',5,0,52);req(16,16,cmd+crc32_be(cmd))
        regs=b''.join(struct.pack('<II',a,v) for a,v in zip(range(0x7f00008f,0x7f000095),(0x00c00000,1,0x22,1,0xc7,0xc7)))
        req(52,32,regs+crc32_be(regs))
    init_download(delay=True)
    if not vendor:
        chunk=image[:512];bad=bytes([chunk[0]^1])+chunk[1:]
        req(len(chunk),84,bad)
        q('clock_step 300000000')
        assert not (r(uart+0x98)&1),'mismatched firmware received next request'
        # Actual board GPIO hardware reset recovers from rejected bytes.
        w(0x30230000,0);w(0x30230000,1<<5)
        init_download(delay=True)
    for off in range(0,len(image),512):
        chunk=image[off:off+512];req(len(chunk),84+off,chunk)
    req(0,84+len(image))
    assert hci(0x0c03)==b'\0'
    assert hci(0x1009)==b'\0'+bytes([7,0,0,0x4d,0x52,2])
    assert hci(0x0c16,struct.pack('<H',0x7d00))==b'\0'
    assert hci(0x0c15)==b'\0'+struct.pack('<H',0x7d00)
    assert hci(0x0c16,b'\0\0')==b'\x12'
    assert hci(0xdead)==b'\x01'
    assert hci(0xfc09,struct.pack('<I',3000000))==b'\0'
    assert hci(0xfc09,struct.pack('<I',1234))==b'\x12'
    # Actual UART HCI command-status and async classic discovery events;
    # default is empty. The optional peer is explicit and never paired.
    def event(code):
        h=receive(3);assert h[:2]==bytes([4,code]),h.hex()
        return receive(h[2])
    def status(op,payload,expected=0):
        send(b'\x01'+struct.pack('<HB',op,len(payload))+payload)
        assert event(0x0f)==bytes([expected,1])+struct.pack('<H',op)
    path='/chardevs/ferrari.bluetooth'
    def peer(present):
        qmp('qom-set',{'path':path,'property':'peer-present','value':present})
    inquiry=bytes([0x33,0x8b,0x9e,1,1])
    addr=bytes([8,0,0,0x4d,0x52,2])
    assert not qmp('qom-get',{'path':path,'property':'peer-present'})
    assert hci(0x0c01,b'\xff'*8)==b'\x00'
    status(0x0401,inquiry)
    q('clock_step 1300000000')
    assert event(1)==b'\x00'
    peer(True)
    status(0x0401,inquiry)
    result=event(2);assert len(result)==15 and result[:7]==b'\x01'+addr
    assert event(1)==b'\x00'
    status(0x0419,addr+b'\x01\x00\x00\x00')
    name=event(7)
    assert len(name)==255 and name[:7]==b'\x00'+addr and name[7:].rstrip(b'\x00')==b'Weft virtual discovery peer'
    status(0x0419,bytes([9])+addr[1:]+b'\x01\x00\x00\x00')
    assert event(7)[0]==4
    peer(False)
    status(0x0401,inquiry)
    assert hci(0x0402)==b'\x00'
    q('clock_step 1300000000')
    assert not (r(uart+0x98)&1),'canceled inquiry emitted an event'
    status(0x0401,b'\x00'*5,0x12)
    # No link or pairing capability is invented.
    assert hci(0x0405,bytes(13))==b'\x01'
    print('PASS: isolated Bluetooth HCI inquiry/name, empty scans, cancellation, unknown peer and no-link semantics')
    print(f'PASS: real UART3/GPIO IW612 boot signature, CRC8/CRC32 controls, {len(image)} exact firmware bytes and bounded HCI commands')
finally:
    qmp("quit");p.wait(timeout=10);rx.close();tx.close();fixture.close();qtestdir.cleanup()
