import bz2,hashlib,importlib.util,struct,tempfile,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('legacy',Path(__file__).with_name('extract-legacy-rootfs.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

def vi(n):
    out=bytearray()
    while n>=128:out.append(128|(n&127));n>>=7
    out.append(n);return bytes(out)
def v(k,n):return vi(k<<3)+vi(n)
def b(k,value):return vi(k<<3|2)+vi(len(value))+value
class LegacyExtraction(unittest.TestCase):
    def test_exact_full_and_rejects_wrong_hash(self):
        data=b'a'*4096+b'b'*4096;blob=bz2.compress(data[4096:]);manifest=b(1,v(1,1)+v(2,0)+v(3,len(blob))+b(6,v(1,1)+v(2,1))+b(8,hashlib.sha256(blob).digest()))+b(1,v(1,0)+v(2,len(blob))+v(3,4096)+b(6,v(1,0)+v(2,1)))+v(3,4096)+b(9,v(1,len(data))+b(2,hashlib.sha256(data).digest()))
        payload=b'CrAU'+struct.pack('>QQ',1,len(manifest))+manifest+blob+data[:4096]
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/'payload';dst=Path(d)/'rootfs';src.write_bytes(payload)
            self.assertEqual(m.extract(src,dst,hashlib.sha256(payload).hexdigest())['operations'],2);self.assertEqual(dst.read_bytes(),data)
            with self.assertRaises(FileExistsError):m.extract(src,dst,hashlib.sha256(payload).hexdigest())
            self.assertEqual(dst.read_bytes(),data)
            dst.unlink();src.write_bytes(payload[:-1]+b'z')
            with self.assertRaises(ValueError):m.extract(src,dst,hashlib.sha256(payload).hexdigest())
            self.assertFalse(dst.exists())
            with self.assertRaises(ValueError):m.extract(src,dst,hashlib.sha256(src.read_bytes()).hexdigest())
            self.assertFalse(dst.exists())
    def test_malformed_proto(self):
        for raw in (b'\x80',b'\x0a\x08a',b'\x00',b'\xff'*11):
            with self.assertRaises(ValueError):list(m.fields(raw))
