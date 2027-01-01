"""Local transport tests; live stock guest qualification is separate."""
import socketserver
import subprocess
import sys
import threading
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tabletvm import isolated_nic

class Echo(socketserver.BaseRequestHandler):
    def handle(self):
        chunks=[]
        while True:
            chunk=self.request.recv(8192)
            if not chunk:break
            chunks.append(chunk)
        self.request.sendall(b''.join(chunks)[::-1])

class Tests(unittest.TestCase):
    def test_loopback_bridge_two_distinct_connections(self):
        with socketserver.TCPServer(('127.0.0.1',0),Echo) as server:
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            try:
                for data in (b'first\0\xff',b'second\r\n'):
                    r=subprocess.run([sys.executable,str(Path(__file__).with_name('loopback-forward.py')),str(server.server_address[1])],input=data,capture_output=True,timeout=5,check=True)
                    self.assertEqual(r.stdout,data[::-1])
            finally:server.shutdown();t.join(5)
    def test_ssh_forward_loopback_only(self):
        self.assertIn('hostfwd=tcp:127.0.0.1:19999-10.11.99.1:2222',isolated_nic(usb=True,ssh_forward=19999))
        for kwargs in ({'ssh_forward':19999},{'wifi_ap':True,'ssh_forward':19999},{'usb':True,'ssh_forward':'19999'},{'usb':True,'ssh_forward':22},{'usb':True,'ssh_forward':True}):
            with self.assertRaises(ValueError):isolated_nic(**kwargs)
    def test_restricted_nic_preserved_and_no_remote_destination(self):
        self.assertEqual(isolated_nic(),'none')
        nic=isolated_nic(wifi_ap=True,service_forward=(8080,12345))
        self.assertIn('restrict=on',nic);self.assertIn('guestfwd=tcp:10.11.98.100:8080-cmd:',nic)
        self.assertTrue(nic.endswith(' 12345'))
        self.assertIn('guestfwd=tcp:10.11.99.6:8080-cmd:',isolated_nic(usb=True,service_forward=(8080,12345)))
        for bad in (('123','456'),(0,80),(1,65536),(True,123),(80,80,'external')):
            with self.assertRaises(ValueError):isolated_nic(wifi_ap=True,service_forward=bad)
        with self.assertRaises(ValueError):isolated_nic(service_forward=(80,80))
        multi=isolated_nic(wifi_ap=True,service_forward=[(8080,12345),(8081,12346)])
        self.assertEqual(multi.count('guestfwd='),2)
        with self.assertRaises(ValueError):isolated_nic(wifi_ap=True,service_forward=[(8080,12345),(8080,12346)])
if __name__=='__main__':unittest.main()
