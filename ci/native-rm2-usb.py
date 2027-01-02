#!/usr/bin/env python3
"""Exercise genuine stock RM2 CDC-ECM Ethernet via QEMU's loopback socket.

A minimal isolated test host responds to ARP and ICMP echo over the actual
Ethernet frames. No external interface, routing, DHCP, TCP or Internet is
simulated, and no guest IP configuration is forged.
"""
import argparse
import hashlib
import ipaddress
import json
import re
import socket
import struct
import sys
import threading
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tabletvm import TabletVM
HOST_MAC=bytes.fromhex('02524d320001')
HOST_IP=ipaddress.IPv4Address('10.11.99.2').packed
GUEST_IP=ipaddress.IPv4Address('10.11.99.1').packed


def checksum(data):
    if len(data)%2:data+=b'\0'
    total=sum(v[0] for v in struct.iter_unpack('>H',data))
    while total>>16:total=(total&0xffff)+(total>>16)
    return (~total)&0xffff


class Host:
    def __init__(self):
        self.arp=0
        self.echoes=[]
    def process(self,frame):
        if len(frame)<14:return None
        dst,src,kind=frame[:6],frame[6:12],frame[12:14]
        payload=frame[14:]
        if kind==b'\x08\x06' and len(payload)>=28:
            if payload[:8]!=bytes.fromhex('0001080006040001') or payload[14:18]!=GUEST_IP or payload[24:28]!=HOST_IP:return None
            if payload[8:14]!=src:return None
            self.arp+=1
            return src+HOST_MAC+kind+bytes.fromhex('0001080006040002')+HOST_MAC+HOST_IP+src+GUEST_IP
        if kind!=b'\x08\x00' or dst!=HOST_MAC or len(payload)<28:return None
        ihl=(payload[0]&15)*4
        length=int.from_bytes(payload[2:4],'big')
        if (payload[0]>>4!=4 or payload[9]!=1 or not 20<=ihl<=60 or length>len(payload)
                or length<ihl+8 or payload[12:16]!=GUEST_IP or payload[16:20]!=HOST_IP
                or checksum(payload[:ihl])!=0 or int.from_bytes(payload[6:8],'big')&0x3fff):return None
        icmp=payload[ihl:length]
        if icmp[:2]!=b'\x08\x00' or checksum(icmp)!=0:return None
        self.echoes.append({'identifier':int.from_bytes(icmp[4:6],'big'),
                            'sequence':int.from_bytes(icmp[6:8],'big'),
                            'payload_sha256':hashlib.sha256(icmp[8:]).hexdigest()})
        echo=b'\x00\x00\x00\x00'+icmp[4:]
        echo=echo[:2]+checksum(echo).to_bytes(2,'big')+echo[4:]
        ip=struct.pack('>BBHHHBBH4s4s',0x45,0,20+len(echo),0,0,64,1,0,HOST_IP,GUEST_IP)
        ip=ip[:10]+checksum(ip).to_bytes(2,'big')+ip[12:]
        return src+HOST_MAC+kind+ip+echo


def read_exact(sock,count):
    parts=[]
    while count:
        data=sock.recv(count)
        if not data:raise EOFError
        parts.append(data);count-=len(data)
    return b''.join(parts)


def serve(sock,host):
    try:
        while True:
            size=struct.unpack('>I',read_exact(sock,4))[0]
            if not 14<=size<=65536:raise ValueError('invalid Ethernet frame length')
            reply=host.process(read_exact(sock,size))
            if reply is not None:sock.sendall(struct.pack('>I',len(reply))+reply)
    except (EOFError,ConnectionResetError,OSError):
        return


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--machine',required=True);p.add_argument('--artifacts',type=Path,required=True);p.add_argument('--reconnect',action='store_true')
    p.add_argument('--repo',type=Path,default=ROOT/'repo')
    args=p.parse_args()
    args.repo=args.repo.resolve()
    manifest=json.loads((args.repo/'machines'/args.machine/'machine.json').read_text())
    if manifest.get('model')!='remarkable-2':p.error('requires RM2')
    vendor=json.loads((args.repo/'firmware/versions/remarkable-2'/manifest['firmware_version']/'ci-vendor.json').read_text())
    expected=vendor['xochitl_sha256']
    if not re.fullmatch('[0-9a-f]{64}',expected):p.error('invalid stock executable hash')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    with TabletVM(args.machine,repo=args.repo,artifacts=args.artifacts,timeout=1200,snapshot=True,
                  rm2_socket_port=port,allow_initial_reboot=True) as vm:
        host=Host()
        with socket.create_connection(('127.0.0.1',port),timeout=10) as connection:
            connection.settimeout(None)
            worker=threading.Thread(target=serve,args=(connection,host),daemon=True);worker.start()
            vm.wait_guest(900)
            def checked(cmd,timeout=180):
                r=vm.guest_run(cmd,timeout=timeout)
                if r['returncode']:raise RuntimeError(r)
                return r['stdout']
            checked(f"printf '%s  /usr/bin/xochitl\\n' {expected} | sha256sum -c -")
            # Verify the stock-created ECM interface and address. Do not
            # create a replacement netdev or manually assign a guest IP.
            vm.wait_guest_command('ip -4 addr show dev usb1 | grep -F "10.11.99.1/"',contains='10.11.99.1/',timeout=300)
            udc=checked("cat /sys/class/udc/ci_hdrc.0/state; cat /sys/class/net/usb1/carrier")
            if udc.splitlines()!=['configured','1']:raise RuntimeError('native ECM is not configured/carrier-on')
            def ping():
                before=len(host.echoes)
                result=checked('ping -I usb1 -c 3 -W 3 10.11.99.2',timeout=180)
                if len(host.echoes)-before!=3 or host.arp<1 or ('3 packets received' not in result and '3 received' not in result):
                    raise RuntimeError(f'native echo checks failed: {result}, {host.echoes}, {host.arp}')
                return result
            result=ping()
            data={'status':'passed','model':'remarkable-2','firmware':manifest['firmware_version'],
                  'stock_xochitl_sha256':expected,'native_ping':result,'udc_and_carrier':udc,
                  'scope':'isolated Ethernet ARP/ICMP only'}
            if args.reconnect:
                vm.request('set_link',{'name':'rm2-usb','up':False})
                vm.wait_guest_command('test "$(cat /sys/class/net/usb1/carrier)" = 0',timeout=180)
                data['disconnected_carrier']=checked('cat /sys/class/net/usb1/carrier')
                vm.request('set_link',{'name':'rm2-usb','up':True})
                vm.wait_guest_command('test "$(cat /sys/class/net/usb1/carrier)" = 1 && ip -4 addr show dev usb1 | grep -F "10.11.99.1/"',timeout=300)
                data['reconnected_carrier']=checked('cat /sys/class/net/usb1/carrier')
                data['reconnected_ping']=ping()
            data.update(host_arp_replies=host.arp,native_icmp_echoes=host.echoes)
            (vm.artifacts/'rm2-usb.json').write_text(json.dumps(data,indent=2)+'\n');print(json.dumps(data,indent=2))
            connection.shutdown(socket.SHUT_RDWR)
        worker.join(3)
if __name__=='__main__':main()
