"""Unit tests for the isolated test host; real native USB qualification separate."""
import importlib.util
import struct
import unittest
from pathlib import Path
p=Path(__file__).with_name('native-rm2-usb.py')
spec=importlib.util.spec_from_file_location('native_rm2_usb',p)
usb=importlib.util.module_from_spec(spec);spec.loader.exec_module(usb)

MAC=bytes.fromhex('024142434445')

class RM2UsbHostTests(unittest.TestCase):
    def test_arp_is_exact_and_local(self):
        h=usb.Host()
        req=bytes.fromhex('0001080006040001')+MAC+usb.GUEST_IP+bytes(6)+usb.HOST_IP
        reply=h.process(bytes([255])*6+MAC+b'\x08\x06'+req)
        self.assertEqual(reply,MAC+usb.HOST_MAC+b'\x08\x06'+bytes.fromhex('0001080006040002')+usb.HOST_MAC+usb.HOST_IP+MAC+usb.GUEST_IP)
        self.assertEqual(h.arp,1)
        self.assertIsNone(h.process(bytes([255])*6+MAC+b'\x08\x06'+req[:-1]+b'\x03'))
    def test_echo_requires_valid_native_packet_and_preserves_payload(self):
        h=usb.Host()
        icmp=bytes.fromhex('0800000000010002')+b'odd payload'
        icmp=icmp[:2]+usb.checksum(icmp).to_bytes(2,'big')+icmp[4:]
        ip=struct.pack('>BBHHHBBH4s4s',0x45,0,20+len(icmp),0,0,64,1,0,usb.GUEST_IP,usb.HOST_IP)
        ip=ip[:10]+usb.checksum(ip).to_bytes(2,'big')+ip[12:]
        frame=usb.HOST_MAC+MAC+b'\x08\x00'+ip+icmp
        reply=h.process(frame)
        self.assertEqual(reply[:14],MAC+usb.HOST_MAC+b'\x08\x00')
        self.assertEqual(reply[26:34],usb.HOST_IP+usb.GUEST_IP)
        self.assertEqual(usb.checksum(reply[14:34]),0)
        self.assertEqual(usb.checksum(reply[34:]),0)
        self.assertEqual(reply[34:36],b'\0\0')
        self.assertEqual(reply[38:],icmp[4:])
        self.assertIsNone(h.process(frame[:-1]+b'X'))
        self.assertEqual(len(h.echoes),1)
