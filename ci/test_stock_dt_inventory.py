"""Independent synthetic FDT checks; no vendor data."""
import importlib.util
import unittest
import struct
from pathlib import Path
p=Path(__file__).with_name('stock-dt-inventory.py')
spec=importlib.util.spec_from_file_location('stock_dt_inventory',p)
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)

def fdt(nodes):
    strings=b'';structs=b''
    def word(v):return struct.pack('>I',v)
    def pad(v):return v+b'\0'*((-len(v))%4)
    def node(name,props,kids):
        nonlocal strings,structs
        structs+=word(1)+pad(name.encode()+b'\0')
        for key,val in props.items():
            off=len(strings);strings+=key.encode()+b'\0'
            structs+=word(3)+word(len(val))+word(off)+pad(val)
        for c in kids:node(*c)
        structs+=word(2)
    node(*nodes);structs+=word(9);reserve=40;start=56;stroff=start+len(structs)
    return struct.pack('>10I',0xd00dfeed,stroff+len(strings),start,stroff,reserve,17,16,0,len(strings),len(structs))+bytes(16)+structs+strings

class StockDTInventoryTests(unittest.TestCase):
    def test_enabled_inheritance_and_cells(self):
        blob=fdt(('',{'compatible':b'test,board\0'},[
            ('chip',{'compatible':b'test,chip\0','reg':bytes.fromhex('0000123400000040')},[]),
            ('off',{'status':b'disabled\0'},[('child',{'compatible':b'test,hidden\0'},[])])
        ]))
        nodes,n=mod.parse_fdt(blob)
        self.assertEqual(n,len(blob))
        self.assertEqual(mod.enabled_nodes(nodes),[
            {'path':'/','compatible':['test,board']},
            {'path':'/chip','compatible':['test,chip'],'reg_cells':['00001234','00000040']}])
        with self.assertRaises(ValueError):mod.parse_fdt(blob[:-1])
    def test_actual_fit_hash_check(self):
        import hashlib
        dt=fdt(('',{'compatible':b'test,board\0','model':b'Test\0'},[]))
        kernel=b'kernel payload bytes'
        def image(name,data,props={}):
            return (name,{'data':data,**props},[('hash',{'algo':b'sha256\0','value':hashlib.sha256(data).digest()},[])])
        fit=fdt(('',{},[('images',{},[image('fdt',dt),image('kernel',kernel,{
            'arch':b'arm64\0','compression':b'none\0','load':b'\x80@\0\0','entry':b'\x80@\0\0'})]),
            ('configurations',{'default':b'conf\0'},[('conf',{'fdt':b'fdt\0','kernel':b'kernel\0'},[])])]))
        inv=mod.inventory(b'AHAB'+fit)
        self.assertEqual(inv['fit_offset'],4)
        self.assertEqual(inv['trees']['fdt']['model'],'Test')
        corrupt=fit.replace(kernel, b'KERNEL payload bytes',1)
        with self.assertRaises(ValueError):mod.inventory(corrupt)
