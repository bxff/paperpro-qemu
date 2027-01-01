import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location('bridge',Path(__file__).with_name('weft-native-bridge.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class BridgeInputTests(unittest.TestCase):
    def test_only_private_origin(self):
        self.assertEqual(m.private_origin('http://127.0.0.1:12345'),12345)
        for url in ('https://127.0.0.1:12345','http://example.com:9000','http://127.0.0.1:1/private','http://127.0.0.1:1?a=b','http://user:pass@127.0.0.1:8000'):
            with self.assertRaises(ValueError):m.private_origin(url)
    def test_document_page_path(self):
        path='00000000-0000-0000-0000-000000000001/00000000-0000-0000-0000-000000000002.rm'; self.assertEqual(m.relative_page(path),path)
        for other in (None,'../etc/passwd','/root/.rm',path+';touch /tmp/injection'):
            with self.assertRaises(ValueError):m.relative_page(other)
if __name__=='__main__':unittest.main()
