import importlib.util,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('qt_wire_query',Path(__file__).with_name('qt-wire-query.py'))
q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
class WireQueryTests(unittest.TestCase):
    def valid(self):
        return '\n'.join(f'{n}={q.CONTROLS.get(n,"NO_SIGNATURE")}' for n in q.NAMES)+'\nEND\n'
    def test_actual_abi_controls_are_required(self):
        self.assertEqual(q.parse(self.valid())['entry::file::Paths'],'NO_SIGNATURE')
        for source,target in [('QByteArray=ay','QByteArray=s'),('dot_lab_no_such_qt_type=UNREGISTERED','dot_lab_no_such_qt_type=b'),('END',''),('entry::Id=','entry::file::Paths='),('NO_SIGNATURE','garbage!')]:
            with self.assertRaises(ValueError):q.parse(self.valid().replace(source,target))
