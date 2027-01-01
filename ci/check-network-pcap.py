#!/usr/bin/env python3
"""Verify isolated synthetic Ethernet DHCP and ICMP metadata, no payload export."""
import argparse, collections, ipaddress, json, struct
from pathlib import Path

def report(path):
    data=Path(path).read_bytes()
    if len(data)<24:raise ValueError('short pcap')
    endian={b'\xd4\xc3\xb2\xa1':'<',b'\xa1\xb2\xc3\xd4':'>'}.get(data[:4])
    if not endian or struct.unpack_from(endian+'I',data,20)[0]!=1:
        raise ValueError('expected Ethernet pcap')
    at=24;dhcp=collections.defaultdict(list);icmp=collections.Counter();count=0
    while at<len(data):
        if at+16>len(data):raise ValueError('truncated frame header')
        _,_,size,original=struct.unpack_from(endian+'IIII',data,at);at+=16
        if size>original or size>len(data)-at:raise ValueError('truncated packet')
        frame=data[at:at+size];at+=size;count+=1
        if len(frame)<34 or frame[12:14]!=b'\x08\x00' or frame[14]>>4!=4:continue
        h=14+4*(frame[14]&15)
        if h<34 or h>len(frame):continue
        fragment=int.from_bytes(frame[20:22],'big')
        if fragment&0x3fff:continue
        source=str(ipaddress.ip_address(frame[26:30]));dest=str(ipaddress.ip_address(frame[30:34]))
        proto=frame[23]
        if proto==1 and len(frame)>=h+8:
            typ=frame[h]
            if typ in (0,8):
                ident=frame[h+4:h+8].hex()
                icmp[(source,dest,typ,ident)]+=1
        if proto!=17 or len(frame)<h+8:continue
        sport,dport,udplen,_=struct.unpack_from('>HHHH',frame,h)
        if {sport,dport}!={67,68} or not 8<=udplen<=len(frame)-h:continue
        packet=frame[h+8:h+udplen]
        if len(packet)<240 or packet[236:240]!=b'\x63\x82\x53\x63':continue
        opts={};i=240
        while i<len(packet):
            opt=packet[i];i+=1
            if opt==255:break
            if opt==0:continue
            if i>=len(packet):break
            n=packet[i];i+=1
            if i+n>len(packet):break
            opts[opt]=packet[i:i+n];i+=n
        if len(opts.get(53,b''))!=1:continue
        kind=opts[53][0]
        if kind not in (1,2,3,5,6):continue
        if (kind in (1,3) and (sport,dport,packet[0])!=(68,67,1)) or (kind in (2,5,6) and (sport,dport,packet[0])!=(67,68,2)):continue
        offered=str(ipaddress.ip_address(packet[16:20]))
        entry={'type':kind,'source':source,'dest':dest,'offered':offered}
        for opt,key in ((50,'requested'),(54,'server')):
            if len(opts.get(opt,b''))==4:entry[key]=str(ipaddress.ip_address(opts[opt]))
        dhcp[packet[4:8].hex()].append(entry)
    return {'frame_count':count,'dhcp_transactions':dict(dhcp),
            'icmp_roundtrips':sum(min(n,icmp.get((dst,src,0,ident),0)) for (src,dst,typ,ident),n in icmp.items() if typ==8)}
def require_dhcp(result,network):
    net=ipaddress.ip_network(network)
    for txn in result['dhcp_transactions'].values():
        for i,disc in enumerate(txn):
            if disc['type']!=1:continue
            for j,offer in enumerate(txn[i+1:],i+1):
                if offer['type']!=2 or ipaddress.ip_address(offer['offered']) not in net:continue
                for k,request in enumerate(txn[j+1:],j+1):
                    if request['type']!=3 or request.get('requested')!=offer['offered']:continue
                    if any(ack['type']==5 and ack['offered']==offer['offered'] and ack['source']==offer['source'] for ack in txn[k+1:]):
                        return True
    return False
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('pcap',type=Path);p.add_argument('--require-dhcp');p.add_argument('--icmp-roundtrips',type=int,default=0)
    a=p.parse_args();r=report(a.pcap);print(json.dumps(r,indent=2))
    if a.require_dhcp and not require_dhcp(r,a.require_dhcp):raise SystemExit('no completed DHCP exchange in requested lab subnet')
    if r['icmp_roundtrips']<a.icmp_roundtrips:raise SystemExit('insufficient ICMP roundtrips')
