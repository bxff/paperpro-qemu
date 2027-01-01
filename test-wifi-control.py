#!/usr/bin/env python3
"""SDIO enumeration of optional NXP SD9177 endpoint via real USDHC2.
Tests genuine CMD53 data traffic, bounded command responses and interrupt lifecycle.
"""
import os, shlex, subprocess, sys, struct, tempfile
from pathlib import Path
os.chdir(Path(__file__).resolve().parent/'repo')
name=sys.argv[1] if len(sys.argv)>1 else 'paperpro-scc-qtest'
ap='--ap' in sys.argv
station='--station' in sys.argv or ap
nic='user,model=paperpro-wifi,restrict=on,net=10.11.98.0/24,host=10.11.98.2,dhcpstart=10.11.98.4' if ap else 'none'
argv=shlex.split(subprocess.check_output(['./eink','run',name,'--headless','--dry-run','--','-nic',nic],text=True).strip())
fixture = tempfile.NamedTemporaryFile(prefix="w61x-test-",suffix=".bin")
firmware=bytes(range(256))*2
fixture.write(firmware);fixture.flush()
argv[argv.index('mon:stdio')]='null';argv[argv.index('-machine')+1]+=f',wifi-probe=on,wifi-control=on,wifi-firmware={fixture.name}' 
if station:argv[argv.index('-machine')+1]+=',wifi-station=on'
if ap:argv[argv.index('-machine')+1]+=',wifi-ap=on'
p=subprocess.Popen(argv+['-accel','qtest','-snapshot','-monitor','none','-qtest','stdio','-qtest-log','/dev/null'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
def qt(s):
    p.stdin.write(s+'\n');p.stdin.flush()
    while True:
        ln=p.stdout.readline().strip()
        if ln.startswith('IRQ '):
            irq_events.append(ln);continue
        assert ln.startswith('OK'),(s,ln,p.poll())
        return ln.split()[1:]
irq_events=[]
base=0x30b50000
def w(a,v):qt(f'writel {base+a:#x} {v:#x}')
def r(a):return int(qt(f'readl {base+a:#x}')[0],16)
def pin(n,v):qt(f'set_irq_in /machine/wifi-card power-reset {n} {v}')
def cmd(c,arg=0,response=2,expect_error=False):
    w(0x30,0xffffffff); w(8,arg);w(0x0c,(c<<24)|(response<<16));
    irq=r(0x30)
    if expect_error: assert irq & (1<<16),(c,hex(irq))
    else: assert irq&1 and not irq&(1<<16),(c,hex(irq))
    return r(0x10)
def rd(addr,fn=0):return cmd(52,(fn<<28)|(addr<<9))
def wr(addr,val,fn=0):return cmd(52,(1<<31)|(fn<<28)|(addr<<9)|val)

def xfer(addr, *, data=None, length=512, expect_error=False):
    if data is not None:
        assert len(data)==length
    w(0x30,0xffffffff)
    blocks=length//512 if length>512 else 1
    assert length<=512 or length%512==0
    w(4,(512 if length>512 else length) | (blocks<<16))
    arg=(1<<28)|(addr<<9)|((1<<27)|blocks if length>512 else length&0x1ff)
    if data is not None: arg|=1<<31
    w(8,arg)
    # SDHCI data present, normal R5, PIO read/write single block.
    w(0x48,2|(16 if data is None else 0)|(32 if length>512 else 0))
    w(0x0c,(53<<24)|(1<<21)|(2<<16))
    response=r(0x10)
    if expect_error:
        assert response & 0x800, hex(response)
        w(0x2c, r(0x2c) | (1<<26)) # reset the data circuit after rejected command
        return
    assert response==0,hex(response)
    w(0x30,1) # USDHC command-complete acknowledgement starts PIO
    qt("clock_step 1000000")
    assert r(0x24)&(0x400 if data is not None else 0x800),hex(r(0x24))
    if data is not None:
        for i in range(0,length,4):w(0x20, int.from_bytes(data[i:i+4],'little'))
        return
    return b''.join(r(0x20).to_bytes(4,'little') for _ in range((length+3)//4))[:length]

def host_cmd(cmd,seq,payload=b"",malformed=False):
    size=8+len(payload)
    header=struct.pack("<HHHHHH",size+4,1,cmd,size+(1 if malformed else 0),seq,0)
    count=((len(header)+len(payload)+511)//512)*512
    xfer(0x18000,data=(header+payload).ljust(count,b"\0"),length=count)
def read_reply(require_download=True):
    regs=xfer(0,length=196)
    n=int.from_bytes(regs[0xc0:0xc2],"little")
    assert (regs[0x0c]&0xc0==0xc0 if require_download else regs[0x0c]&0x40) and n>=12,(regs[0x0c],n)
    assert rd(0xc0,1)==(n&0xff)
    reply=xfer(0x18000,length=((n+511)//512)*512)[:n]
    assert rd(0xc0,1)==0
    count,kind,cmd,size,seq,status=struct.unpack("<HHHHHH",reply[:12])
    assert count==n and kind==1 and size==n-4
    return cmd,seq,status,reply[12:]
try:
    w(0x2c,0x7);w(0x34,0xffffffff);pin(0,0);pin(1,0)
    pin(0,1);pin(1,1)
    assert cmd(5)==0x90ff8000
    assert cmd(3)==0x10000
    cmd(7,0x10000)
    assert wr(2,2)==2
    assert wr(4,3)==3
    assert wr(0xd9,1,1)==1
    assert rd(0xe8,1)==0 and rd(0xe9,1)==0
    xfer(0x10000,data=firmware)
    assert rd(0xe8,1)==0xdc and rd(0xe9,1)==0xfe
    assert wr(0x04,0xff,1)==0xff
    assert wr(0x08,0xc3,1)==0xc3
    assert wr(0xc4,4,1)==4
    assert wr(0xc5,1,1)==1
    qt("irq_intercept_out /machine/wifi-card irq")
    irq_events.clear()
    # GET_HW_SPEC before function init cannot magically work.
    host_cmd(3,7,b"\0"*63)
    assert read_reply()==(0x8003,7,1,b"")
    host_cmd(0xa9,79,b"")  # actual launch stock header-only FUNC_INIT
    assert read_reply()==(0x80a9,79,0,b"")
    init_tlvs=struct.pack("<HHB3xHHHH",0x0263,4,1,0x026f,4,4096,0)
    # Legacy stock sends only BootTimeCfg: no host RX capacity TLV.
    host_cmd(0xa9,80,init_tlvs[:8])
    assert read_reply()==(0x80a9,80,0,b"")
    host_cmd(3,800,b"\0"*63)
    assert read_reply()[:3]==(0x8003,800,0)
    # Unknown/malformed legacy TLV must still fail, not a blanket size match.
    host_cmd(0xa9,801,struct.pack("<HHB3x",0x0262,4,1))
    assert read_reply()==(0x80a9,801,1,b"")
    host_cmd(0xa9,8,init_tlvs)
    assert read_reply()==(0x80a9,8,0,b"")
    cal_bytes=b"synthetic-calibration"
    cal_set=struct.pack("<HHH",1,2,len(cal_bytes))+cal_bytes
    host_cmd(0x8f,81,cal_set)
    assert read_reply()==(0x808f,81,0,cal_set)
    host_cmd(0x8f,82,struct.pack("<HHH",0,2,0))
    assert read_reply()==(0x808f,82,0,struct.pack("<HHH",0,2,len(cal_bytes))+cal_bytes)
    host_cmd(0x8f,83,struct.pack("<HHH",1,2,len(cal_bytes)+1)+cal_bytes)
    assert read_reply()==(0x808f,83,1,b"")
    host_cmd(3,9,b"\0"*63)
    c,seq,status,body=read_reply()
    assert (c,seq,status,len(body))==(0x8003,9,0,63)
    assert body[8:14]==bytes([2,0x52,0x4d,0,0,1])
    assert int.from_bytes(body[34:38],"little")==((1<<8)|(1<<29) if station else 0)
    if station:
        def check(cmd,seq,request,expected,status=0):
            host_cmd(cmd,seq,request)
            assert read_reply()==(cmd|0x8000,seq,status,expected),(hex(cmd),seq)
        pair=lambda x,y:struct.pack("<HH",x,y)
        # Legacy native scan setup: exact indexed custom management IE ABI.
        ie=lambda index,mask,data:struct.pack("<HHH",index,mask,len(data))+data
        mgmt=lambda action,data:struct.pack("<HHH",action,0x169,len(data))+data
        cap=struct.pack("<5H",0x1aa,6,1,256,26)
        value=ie(3,0x10,bytes([221,4,0,0x50,0xf2,4]))
        check(0xf2,200,mgmt(1,value),mgmt(1,value))
        check(0xf2,201,mgmt(0,struct.pack("<H",3)),mgmt(0,value)+cap)
        # Malformed/truncated, out-of-range or duplicate records are rejected
        # without modifying the previously stored IE.
        check(0xf2,202,mgmt(1,ie(3,0x10,b"\xdd\x08")+value),b"",1)
        check(0xf2,203,mgmt(1,value+value),b"",1)
        check(0xf2,204,mgmt(1,ie(26,0x10,b"\x00\x00")),b"",1)
        check(0xf2,205,mgmt(0,struct.pack("<H",3)),mgmt(0,value)+cap)
        cleared=ie(3,0,b"")
        check(0xf2,206,mgmt(1,cleared),mgmt(1,cleared))
        check(0xf2,207,mgmt(0,struct.pack("<H",3)),mgmt(0,cleared)+cap)
        check(0x74,90,pair(0,0),pair(0,1))
        check(0xd9,91,struct.pack("<HHHH",1,4096,0,0),struct.pack("<HHHH",1,4096,1,0))
        check(0x16,92,struct.pack("<HHHI",1,37,4,42),struct.pack("<HHHI",1,37,4,42))
        check(0x16,93,struct.pack("<HHH",0,37,4)+b"\0"*4,struct.pack("<HHHI",0,37,4,42))
        ps=struct.pack("<HHHHH",0xff,1,0x171,2,100)
        check(0xe4,94,ps,ps)
        check(0xe4,95,pair(0,1),pair(0,1))
        check(0xe4,96,pair(0xfe,1),pair(0xfe,0))
        rate=pair(0,0)+pair(0x153,36)+b"\0"*36+pair(0x151,4)+b"\0"*4
        check(0xd6,97,rate,rate[:8]+bytes([0xf,0])+rate[10:])
        check(0x1e,98,b"\0"*6,b"\0"*6)
        check(0xdf,99,struct.pack("<HHH",1,1,0),struct.pack("<HHH",1,1,4096))
        check(0x28,100,struct.pack("<I",3),struct.pack("<I",3))
        check(0x4d,101,pair(0,0)+b"\0"*4,b"\0\0"+bytes([2,0x52,0x4d,0,0,1]))
        check(0x1c,102,pair(0,0),pair(0,1))
        if ap:
            host_cmd(6,103,b"\x01"+b"\xff"*6)
            c,seq,status,body=read_reply()
            assert (c,seq,status)==(0x8006,103,0) and body[2]==1
            assert body[5:11]==bytes([2,0x52,0x4d,0,0,6]) and b"Weft-Lab" in body
            check(6,130,b"\x01"+b"\xff"*6+pair(0,5)+b"Other",b"\0"*3)
            check(6,131,b"\x01"+bytes([2,0x52,0x4d,0,0,9]),b"\0"*3)
        else:
            check(0x06,103,b"\x01"+b"\xff"*6,b"\0"*3)
        check(0x12,104,b"\0"*8,b"",1) # no configured AP, no join
        check(0x1c,105,pair(1,0),pair(1,0))
        check(0x06,106,b"\x01"+b"\xff"*6,b"",1)
        ps14=pair(0xff,0x10)+pair(0x172,14)+struct.pack("<7H",0,1,0,1,0,1,10)
        check(0xe4,107,ps14,ps14)
        check(0xe4,108,pair(0,0),pair(0,0x10))
        check(0x20,109,struct.pack("<4H",0xc,0,0,0),struct.pack("<4H",0xc,1,0,1))
        check(0x20,110,struct.pack("<4H",3,2,0,0),b"",1)
        check(0x7f,111,b"\0"*3,b"\0"*3)
        check(0x119,112,struct.pack("<HI",1,3),struct.pack("<HI",1,3))
        check(0x119,113,struct.pack("<HI",0,0),struct.pack("<HI",0,3))
        check(0x119,114,struct.pack("<HI",1,4),b"",1)
        wmm=bytes([3,0xa5,0,0,0x27,0xa5,0,0,0x42,0x54,188,0,0x62,0x43,102,0])
        check(0x23a,115,b"\0"*18,b"\0\0"+wmm)
        params=bytearray(wmm);params[0]=4
        check(0x23a,116,b"\x01\x00"+bytes(params),b"\x01\x00"+bytes(params))
        check(0x23a,117,b"\0"*18,b"\0\0"+bytes(params))
        params[4]=4 # duplicate AC index rejected
        check(0x23a,118,b"\x01\0"+bytes(params),b"",1)
        check(0x23a,132,b"\x02\0"+b"\0"*16,b"\x02\0"+wmm)
        multicast=pair(1,1)+bytes([1,0,94,0,0,1])+b"\0"*186
        check(0x10,119,multicast,multicast)
        check(0x10,120,b"\0"*196,pair(0,1)+multicast[4:])
        bad=bytearray(multicast);bad[4]=2
        check(0x10,121,bytes(bad),b"",1)
        domain=pair(1,7)+struct.pack("<H",6)+b"US "+bytes([1,11,20])
        check(0x5b,122,domain,domain)
        check(0x5b,123,b"\0"*2,b"\0\0"+domain[2:])
        check(0x5b,124,domain[:-1],b"",1)
        domain_extra=domain+pair(0x1ab,2)+b"\x01\0"+pair(0x12a,2)+b"\0\0"
        check(0x5b,133,domain_extra,domain_extra)
        check(0x5b,134,b"\0"*2,b"\0\0"+domain_extra[2:])
        check(0x5b,135,domain_extra+pair(0x12a,2)+b"\0\0",b"",1)
        check(0xd1,125,struct.pack("<HHI",1,0,0),struct.pack("<HHI",1,0,0))
        check(0xd1,126,struct.pack("<HHI",1,0,1),b"",1)
        ciu=lambda action,offset,value:struct.pack("<HHHHI",action,8,0,offset,value)
        check(0x27c,158,ciu(0,0x2328,0),ciu(0,0x2328,0))
        check(0x27c,159,ciu(1,0x2328,0x2000),ciu(1,0x2328,0x2000))
        check(0x27c,160,ciu(0,0x2328,0),ciu(0,0x2328,0x2000))
        check(0x27c,161,ciu(1,0x2328,0x4000),b"",1)
        check(0x27c,162,ciu(0,0x2330,0),b"",1)
        check(0x243,155,pair(0,0),pair(0,0))
        check(0x243,156,pair(1,0),pair(1,0))
        check(0x243,157,bytes([1,0,1,7]),b"",1)
        check(0x10c,136,struct.pack("<HI",1,0x2000),struct.pack("<HI",1,0x2000))
        check(0x10c,137,struct.pack("<HI",0,0),struct.pack("<HI",0,0x2000))
        check(0x10c,138,struct.pack("<HI",1,0x10000),b"",1)
        def ext_scan(seq,tlv,found):
            host_cmd(0x107,seq,b"\0"*4+tlv)
            regs=xfer(0,length=196)
            n=int.from_bytes(regs[0xc0:0xc2],"little")
            assert regs[0x0c]&0x80 and n>=15
            event=xfer(0x18000)[:n]
            assert struct.unpack_from("<HHHH",event)==(n,3,0x58,0)
            assert event[8:12]==b"\0"*4 and event[14]==found
            assert int.from_bytes(event[12:14],"little")==n-15
            if found:
                typ,size=struct.unpack_from("<HH",event,15)
                assert typ==0x156 and event[19:25]==bytes([2,0x52,0x4d,0,0,6])
                assert b"Weft-Lab" in event[19:19+size]
                assert struct.unpack_from("<HH",event,19+size)==(0x157,16)
                assert event[19+size+10]==6
            else:assert n==15
            assert rd(0xc0,1)==16 # queued actual command reply follows event
            assert read_reply(False)==(0x8107,seq,0,b"\0"*4)
        check(0x1c,139,pair(1,1),pair(1,1))
        ext_scan(140,pair(0,8)+b"Weft-Lab",int(ap))
        ext_scan(141,pair(0,5)+b"Other",0)
        ext_scan(142,pair(0x123,6)+bytes([2,0x52,0x4d,0,0,9]),0)
        check(0x107,143,b"\x01\0\0\0",b"",1)
        ext_scan(144,pair(0x101,7)+bytes([0,1,0,0,0,0,0]),0)
        ext_scan(145,pair(0x101,7)+bytes([0,6,0,0,0,0,0]),int(ap))
        ext_scan(146,pair(0x1ce,1)+b"\x02",0)
        roc=lambda action,chan,duration:struct.pack("<HBBBBI",action,0,0,0,chan,duration)
        check(0x10d,147,roc(1,6,100),roc(1,6,100))
        check(0x10d,148,roc(0,0,0),roc(0,6,100))
        qt("clock_step 200000000")
        regs=xfer(0,length=196)
        assert regs[0x0c]&0x40 and int.from_bytes(regs[0xc0:0xc2],"little")==10
        assert xfer(0x18000)[:10]==struct.pack("<HHIH",10,3,0x5f,0)
        check(0x10d,149,roc(0,0,0),roc(0,0,0))
        check(0x10d,150,roc(1,13,100),b"",1)
        check(0x10d,151,roc(1,1,100),roc(1,1,100))
        check(0x10d,152,roc(4,0,0),roc(4,0,0))
        qt("clock_step 200000000");assert rd(0xc0,1)==0
        print("PASS: native remain-on-channel set/get, timed event, cancellation and unavailable channel rejection")
        print("PASS: actual SDIO extended scan event before command response, exact BSS TLVs and filters")
        if ap:
            check(0x1c,127,pair(1,1),pair(1,1))
            bssid=bytes([2,0x52,0x4d,0,0,6])
            sta=bytes([2,0x52,0x4d,0,0,1])
            check(0x10c,153,struct.pack("<HI",1,0x800),struct.pack("<HI",1,0x800))
            check(0x10d,154,roc(1,6,2400),roc(1,6,2400))
            regs=xfer(0,length=196)
            assert int.from_bytes(regs[0x14:0x18],"little")&1
            def auth_tx(target,algorithm=0):
                payload=struct.pack("<HHH",36,0xb0,0)+target+sta+target+b"\0\0"+b"\xff"*6+struct.pack("<HHH",algorithm,1,0)
                txpd=bytearray(20);struct.pack_into("<HHH",txpd,2,len(payload),20,0xe5)
                packet=struct.pack("<HH",4+len(txpd)+len(payload),0)+txpd+payload
                xfer(0x10000,data=packet.ljust(512,b"\0"))
            def data_rx(regs):
                bitmap=int.from_bytes(regs[0x10:0x14],"little")
                assert bitmap
                port=(bitmap&-bitmap).bit_length()-1
                size=int.from_bytes(regs[0x18+2*port:0x1a+2*port],"little")
                frame=xfer(0x10000+port)[:size]
                assert int.from_bytes(frame[:2],"little")==size and frame[2:4]==b"\0\0"
                return frame
            auth_tx(bssid,1)
            assert not int.from_bytes(xfer(0,length=196)[0x10:0x14],"little")
            auth_tx(bytes([2,0x52,0x4d,0,0,7]))
            assert not int.from_bytes(xfer(0,length=196)[0x10:0x14],"little")
            legacy=bssid+struct.pack("<HHHB",1,10,100,1)+pair(0,8)+b"Weft-Lab"
            host=legacy+pair(0x233,1)+b"\x01"
            check(0x12,163,host,b"",1)
            auth_tx(bssid)
            frame=data_rx(xfer(0,length=196))
            assert struct.unpack_from("<HHH",frame,6)==(38,40,0xe5)
            assert struct.unpack_from("<I",frame,32)[0]==6<<5
            assert frame[44:48]==struct.pack("<HH",6,0xb0)
            assert frame[50:56]==sta and frame[56:62]==bssid and frame[62:68]==bssid
            assert struct.unpack_from("<HHH",frame,76)==(0,2,0)
            print("PASS: native preassociation SDIO TxPD/RxPD open-system auth; wrong AP and algorithm rejected")
            expected=struct.pack("<HH",0x10,0)+sta+bssid+bssid+b"\0\0"+struct.pack("<HHH",1,0,0xc001)+bytes([1,4,0x82,0x84,0x8b,0x96])
            check(0x12,128,host,expected)
            low=pair(0x104,2)+bytes([70,1]); high=pair(0x116,2)+bytes([40,1])
            check(0x75,171,pair(1,0x11)+low+high,pair(1,0x11))
            check(0x75,172,pair(0,0),pair(0,0x11))
            check(0x75,173,pair(3,1),pair(3,0x10))
            check(0x75,174,pair(2,2),b"",1)
            channel=struct.pack("<HHHBB",0,0x12a,2,0,0)
            check(0x23f,170,channel,channel[:-1]+b"\x06")
            rssi=struct.pack("<HHH",0,8,8)+bytes(26)
            check(0xa4,164,rssi,struct.pack("<HHHhhhhhhhhQ",0,8,8,-50,-85,-50,-85,-42,-85,-42,-85,0))
            remove=struct.pack("<HHH",4,0x19c,10)+bytes([255]*6)+struct.pack("<BBH",0,0,3)
            check(0x5e,165,remove,remove)
            check(0x5e,166,bytes([1,0])+remove[2:],b"",1)
            eth=b"\xff"*6+sta+b"\x08\x06"+struct.pack(">HHBBH",1,0x800,6,4,1)+sta+bytes([10,11,98,4])+b"\0"*6+bytes([10,11,98,2])
            txpd=bytearray(28);struct.pack_into("<HHH",txpd,2,len(eth),28,0)
            packet=struct.pack("<HH",4+len(txpd)+len(eth),0)+txpd+eth
            xfer(0x10000,data=packet.ljust(512,b"\0"))
            for _ in range(25):
                qt("clock_step 10000000")
                regs=xfer(0,length=196)
                if int.from_bytes(regs[0x10:0x14],"little"):break
            else:raise AssertionError("no ARP response from restricted QEMU network")
            frame=data_rx(regs)
            assert frame[44:50]==sta and frame[58:64]==bytes([0xaa,0xaa,3,0,0,0])
            assert frame[64:66]==b"\x08\x06" and frame[72:74]==b"\0\x02"
            stats=bytearray(764);struct.pack_into("<I",stats,32,1);struct.pack_into("<I",stats,44,1)
            check(0xb,167,bytes(764),bytes(stats))
            # Leave real network replies pending when the native station
            # disconnects, as when a relay has a live connection. No old
            # packet may be delivered on the next association, and new
            # packets must not remain blocked behind the old receive queue.
            for _ in range(2):
                xfer(0x10000,data=packet.ljust(512,b"\0"))
                qt("clock_step 10000000")
            assert int.from_bytes(xfer(0,length=196)[0x10:0x14],"little")
            check(0x24,129,bssid+b"\x03\0",bssid+b"\x03\0")
            check(0x12,168,legacy,struct.pack("<HHH",1,0,0xc001))
            assert not int.from_bytes(xfer(0,length=196)[0x10:0x14],"little"), "stale RX after reassociation"
            xfer(0x10000,data=packet.ljust(512,b"\0"))
            for _ in range(25):
                qt("clock_step 10000000")
                regs=xfer(0,length=196)
                if int.from_bytes(regs[0x10:0x14],"little"):break
            else:raise AssertionError("new ARP response blocked after reconnect with queued RX")
            frame=data_rx(regs)
            assert frame[64:66]==b"\x08\x06" and frame[72:74]==b"\0\x02"
            qt("clock_step 100000000")
            assert not int.from_bytes(xfer(0,length=196)[0x10:0x14],"little"), "stale queued RX delivered after reconnect"
            check(0x24,169,bssid+b"\x03\0",bssid+b"\x03\0")
            print("PASS: dropped pending frames on disassociation, new real ARP after reconnect")
            print("PASS: native host-MLME response header, data counters, signal, key removal, legacy association")
            print("PASS: real SDIO scan, open virtual association, ARP roundtrip through restricted QEMU network, native deauthentication")
        print("PASS: station control configuration roundtrip, B-only rates, disconnected empty scan, association and disabled radio rejection")
    host_cmd(0x123,10)
    assert read_reply()==(0x8123,10,1,b"")
    host_cmd(0xa9,11,init_tlvs,malformed=True)
    regs=xfer(0,length=196)
    assert regs[0x0c]==0x80 and regs[0xc0:0xc2]==b"\0\0"
    assert "IRQ raise 0" in irq_events and "IRQ lower 0" in irq_events,irq_events
    wr(6,8)
    assert rd(3)==0
    print("PASS: SDIO exact firmware-byte handshake, FUNC_INIT, calibration store/read, GET_HW_SPEC, sequence matching, malformed/unsupported command handling and actual IRQ")
finally:
    p.terminate();p.wait(timeout=10);fixture.close()
