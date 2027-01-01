import importlib.util,json,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('select_matrix',Path(__file__).with_name('select-matrix.py')); mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
class MatrixBatchTests(unittest.TestCase):
    def setUp(self):self.rows=json.loads((Path(__file__).resolve().parents[1]/'evidence/paperpro-firmware-catalog-all.json').read_text())
    def test_full_matrix_and_batches(self):
        full=mod.select(self.rows,'all')['include']; batches=[]
        for start in range(0,len(full),16):batches.extend(mod.select(self.rows,'all',start,16)['include'])
        self.assertEqual(full,batches);self.assertEqual(len(full),69);self.assertEqual(len({x['key'] for x in full}),69)
    def test_smoke_and_lanes(self):
        self.assertEqual(len(mod.select(self.rows,'smoke')['include']),3)
        self.assertEqual(len(mod.select(self.rows,'stable')['include']),24);self.assertEqual(len(mod.select(self.rows,'beta')['include']),45)
    def test_targeted_retries_preserve_exact_keys(self):
        full=mod.select(self.rows,'all')['include']
        keys=[full[13]['key'],full[30]['key']]
        self.assertEqual([x['key'] for x in mod.select(self.rows,'all',keys=keys)['include']],keys)
        for bad in [[],[keys[0],keys[0]],['not-official'],[1],keys[0]]:
            with self.assertRaises(ValueError):mod.select(self.rows,'all',keys=bad)
        with self.assertRaises(ValueError):mod.select(self.rows,'all',1,256,keys)
        with self.assertRaises(ValueError):mod.select(self.rows,'smoke',keys=keys)
    def test_full_suite_partitions_every_exact_object(self):
        rows=mod.select(self.rows,'smoke',suite='full')['include']
        self.assertEqual(len(rows),3*len(mod.FULL_GROUPS))
        self.assertEqual(len({(r['key'],r['group']) for r in rows}),len(rows))
        for key in {r['key'] for r in rows}:
            self.assertEqual({r['group'] for r in rows if r['key']==key},set(mod.FULL_GROUPS))
        with self.assertRaises(ValueError):mod.select(self.rows,'all',suite='full')
        with self.assertRaises(ValueError):mod.select(self.rows,'smoke',suite='unknown')
    def test_only_explicit_failed_hardware_group(self):
        rows=mod.select(self.rows,'smoke',suite='full',groups=['bt-panel'])['include']
        self.assertEqual(len(rows),3);self.assertTrue(all(x['group']=='bt-panel' for x in rows))
        for groups in [[],['bt-panel','bt-panel'],['unknown']]:
            with self.assertRaises(ValueError):mod.select(self.rows,'smoke',suite='full',groups=groups)
        with self.assertRaises(ValueError):mod.select(self.rows,'smoke',groups=['bt-panel'])
    def test_invalid(self):
        for args in [('all',-1,10),('all',0,0),('all',1000,20),('all',0,257)]:
            with self.assertRaises(ValueError):mod.select(self.rows,*args)
if __name__=='__main__':unittest.main()
