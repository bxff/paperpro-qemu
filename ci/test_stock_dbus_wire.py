import importlib.util,struct,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('wire',Path(__file__).with_name('stock-dbus-wire.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def message(member,signature,sender=None,destination=None):
    fields=b''
    def string(code,typ,val):
        nonlocal fields
        fields+=b'\0'*((-len(fields))%8)+bytes([code,1,ord(typ),0]);encoded=val.encode()
        if typ=='g':fields+=bytes([len(encoded)])+encoded+b'\0'
        else:fields+=struct.pack('<I',len(encoded))+encoded+b'\0'
    string(2,'s','no.remarkable.sync.Synchronizer');string(3,'s',member);string(8,'g',signature)
    if sender:string(7,'s',sender)
    if destination:string(6,'s',destination)
    return b'l\4\0\1'+struct.pack('<III',0,1,len(fields))+fields+b'\0'*((-len(fields))%8)
class WireTests(unittest.TestCase):
    def test_headers_only(self):
        raw=message('documentFinished','(ay)a(ay)a(ay)')+message('unrelated','s')
        self.assertEqual(m.headers(raw),[{'type':4,'serial':1,'member':'documentFinished','signature':'(ay)a(ay)a(ay)'}])
        with self.assertRaises(ValueError):m.headers(raw[:-1])
    def test_unique_peers_opt_in(self):
        raw=message('documentFinished','(ay)(aay)(aay)',':1.8',':1.12')
        self.assertNotIn('sender',m.headers(raw)[0])
        self.assertEqual(m.headers(raw,include_peers=True)[0]['sender'],':1.8')
        self.assertEqual(m.headers(raw,include_peers=True)[0]['destination'],':1.12')
        raw=message('documentFinished','(ay)(aay)(aay)','no.fake.Service','identifier')
        self.assertNotIn('sender',m.headers(raw,include_peers=True)[0])
        self.assertNotIn('destination',m.headers(raw,include_peers=True)[0])
