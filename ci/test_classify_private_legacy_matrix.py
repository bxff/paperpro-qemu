import gzip,hashlib,importlib.util,tempfile,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('matrix',Path(__file__).with_name('classify-private-legacy-matrix.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def cpio(name,body):
    n=name.encode()+b'\0';fields=[1,0o100600,0,0,1,0,len(body),0,0,0,0,len(n),0]
    rec=b'070701'+b''.join(f'{i:08x}'.encode() for i in fields)+n
    rec+=b'\0'*((-len(rec))%4)+body+b'\0'*((-len(body))%4)
    return rec
class SwuExtraction(unittest.TestCase):
    def test_exact_member_and_model_required(self):
        data=b'fixture rootfs'*1024
        raw=cpio('sw-description',b'reMarkable2')+cpio('remarkable-production-image-rm2-public.ext4.gz',gzip.compress(data))+cpio('TRAILER!!!',b'')
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/'stock';dst=Path(d)/'rootfs.img';src.write_bytes(raw)
            sha=hashlib.sha256(raw).hexdigest();self.assertEqual(m.modern(src,dst,'rm2',sha)['rootfs_sha256'],hashlib.sha256(data).hexdigest());self.assertEqual(dst.read_bytes(),data)
            dst.unlink()
            with self.assertRaises(ValueError):m.modern(src,dst,'rm1',sha)
            with self.assertRaises(ValueError):m.modern(src,dst,'rm2','0'*64)
