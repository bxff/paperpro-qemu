import base64,hashlib,importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location('bridge',Path(__file__).with_name('weft-native-bridge.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class BridgeInputTests(unittest.TestCase):
    def test_static_native_abi(self):
        import struct
        def sample(kind,arch,flags=0,interp=False):
            raw=bytearray(4096);raw[:6]=b'\x7fELF'+bytes((kind,1));struct.pack_into('<H',raw,18,arch)
            if kind==1:
                struct.pack_into('<I',raw,28,52);struct.pack_into('<I',raw,36,flags);struct.pack_into('<HH',raw,42,32,1);off=52
            else:
                struct.pack_into('<Q',raw,32,64);struct.pack_into('<HH',raw,54,56,1);off=64
            struct.pack_into('<I',raw,off,3 if interp else 1);return raw
        m.validate_elf(sample(1,40,0x05000400),'remarkable-2',4096)
        m.validate_elf(sample(2,183),'remarkable-paper-pro',4096)
        for raw,model in [(sample(2,183),'remarkable-2'),(sample(1,40,0x05000200),'remarkable-2'),(sample(1,40,0x05000400,True),'remarkable-2'),(sample(2,183,interp=True),'remarkable-paper-pro')]:
            with self.assertRaises(ValueError):m.validate_elf(raw,model,4096)
    def test_only_private_origin(self):
        self.assertEqual(m.private_origin('http://127.0.0.1:12345'),12345)
        for url in ('https://127.0.0.1:12345','http://example.com:9000','http://127.0.0.1:1/private','http://127.0.0.1:1?a=b','http://user:pass@127.0.0.1:8000'):
            with self.assertRaises(ValueError):m.private_origin(url)
    def test_native_page_is_single_uart_line_with_digest(self):
        data=b'actual fixture ink';sha=hashlib.sha256(data).hexdigest()
        class Fake:
            def guest_run(self,command,timeout):
                assert '\n' not in command and '\r' not in command
                return {'returncode':0,'stdout':f'PAGE_SHA {sha}  /tmp/weft-qemu-page.rm\nPAGE_B64_BEGIN\n{base64.b64encode(data).decode()}\nPAGE_B64_END'}
        path='00000000-0000-0000-0000-000000000001/00000000-0000-0000-0000-000000000002.rm'
        self.assertEqual(m.read_page(Fake(),path)['sha256'],sha)
    def test_inventory_is_limited_to_exact_synthetic_doc(self):
        d='00000000-0000-0000-0000-000000000001'; a='00000000-0000-0000-0000-000000000002.rm'; b='00000000-0000-0000-0000-000000000003.rm'
        class Fake:
            def guest_run(self,command,timeout):
                assert '\n' not in command and d in command
                prefix=f'{m.LIBRARY}/{d}/'
                return {'returncode':0,'stdout':f'PAGE_INVENTORY_BEGIN\n{"a"*64}  {prefix}{b}\n{"b"*64}  {prefix}{a}\n{"c"*64}  /tmp/other.rm\nPAGE_INVENTORY_END'}
        rows=m.page_inventory(Fake(),d+'/'+a)
        self.assertEqual([r['relative'] for r in rows],[d+'/'+a,d+'/'+b])
        self.assertEqual(rows[0]['sha256'],'b'*64)
    def test_document_page_path(self):
        path='00000000-0000-0000-0000-000000000001/00000000-0000-0000-0000-000000000002.rm'; self.assertEqual(m.relative_page(path),path)
        for other in (None,'../etc/passwd','/root/.rm',path+';touch /tmp/injection'):
            with self.assertRaises(ValueError):m.relative_page(other)
    def test_dense_compressed_page(self):
        import gzip,os
        data=os.urandom(600_000)
        sha=hashlib.sha256(data).hexdigest()
        block=base64.encodebytes(gzip.compress(data)).decode()
        path='00000000-0000-0000-0000-000000000001/00000000-0000-0000-0000-000000000002.rm'
        class Fake:
            def guest_run(self,command,timeout):
                assert chr(10) not in command and chr(13) not in command
                assert 'gzip -c' in command and '8388608' in command
                return {'returncode':0,'stdout':f'PAGE_SHA {sha}  /tmp/weft-qemu-perf-copy.rm\nPAGE_B64_BEGIN\n{block}PAGE_B64_END'}
        result=m.read_dense_page(Fake(),path)
        self.assertEqual(base64.b64decode(result['base64']),data)
        self.assertEqual(result['sha256'],sha)
        # Correctly framed but incorrect native digest fails closed.
        sha='0'*64
        with self.assertRaises(ValueError):m.read_dense_page(Fake(),path)
        # A valid compressed stream that expands above the bound is rejected.
        block=base64.encodebytes(gzip.compress(b'x'*(8388608+1))).decode()
        with self.assertRaises(ValueError):m.read_dense_page(Fake(),path)
    def test_rm1_preflight_diagnostic_retains_predicates_without_qualifying(self):
        class Fake:
            def guest_run(self,command,timeout):
                if 'show usb-ethernet-udhcpd-usb0.service' in command:return {'returncode':0,'stdout':'LoadState=not-found\nActiveState=inactive\nsecret should not be exported'}
                if 'list-units' in command:return {'returncode':0,'stdout':'network-usb-dhcp.service loaded active\nprivate user data\nunrelated.service loaded active'}
                if 'is-active' in command:return {'returncode':3,'stdout':'secret'}
                return {'returncode':0,'stdout':'secret should not be exported'}
            def request(self,method,args,timeout):
                if args['property']=='rndis-host-ready':return True
                return 0
        r=m.rm1_rndis_preflight_diagnostic(Fake(),'http://10.11.99.6:8081/'+'a'*32+'/perf-probe')
        self.assertEqual(r['status'],'preflight-failed')
        self.assertEqual(r['predicates'],{'udc_configured':True,'usb0_carrier':True,'stock_usb0_ip':True,'stock_dhcp_files_verified':True,'expected_dhcp_unit_active':False,'isolated_icmp':True,'isolated_http':True})
        self.assertEqual(r['expected_dhcp_unit_states'],['LoadState=not-found','ActiveState=inactive'])
        self.assertNotIn('secret',str(r));self.assertNotIn('private user data',str(r));self.assertNotIn('unrelated.service',str(r))
        with self.assertRaises(ValueError):m.rm1_rndis_preflight_diagnostic(Fake(),'http://example.com/')
    def test_exact_rm1_stock_dhcp_identity(self):
        cmd=m.rm1_dhcp_identity_command()
        self.assertNotIn('busybox-udhcpd',cmd)
        self.assertNotIn('\n',cmd)
        self.assertIn('/usr/lib/systemd/system/usb-ethernet-udhcpd-usb0.service',cmd)
        self.assertIn('/etc/systemd/system/multi-user.target.wants/usb-ethernet-udhcpd-usb0.service',cmd)
        self.assertIn('5a95fa3aa800dc69119988e79d7ce78a202cbcbef03dac8bb4a40c9cae60bd96',cmd)
        self.assertIn('e9165e28e701f3bb009283d5afc51c03a7646a7b1c0cec426aae5e2d38cc5025',cmd)
        self.assertIn('FragmentPath',cmd)
if __name__=='__main__':unittest.main()
