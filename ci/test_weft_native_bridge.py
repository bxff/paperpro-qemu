import base64,hashlib,importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location('bridge',Path(__file__).with_name('weft-native-bridge.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class BridgeInputTests(unittest.TestCase):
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
if __name__=='__main__':unittest.main()
