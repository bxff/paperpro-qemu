import importlib.util,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('contract',Path(__file__).with_name('stock-sync-contract.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def member(kind,name,*args):
    return f'<{kind} name="{name}">'+''.join(f'<arg type="{a}"/>' for a in args)+f'</{kind}>'
def make(*members):return ('<interface name="'+m.INTERFACE+'">'+''.join(members)+'</interface>').encode()
class ContractTest(unittest.TestCase):
    def test_legacy_exact_and_unsupported_old(self):
        fields=[member('method','execute','s','(asasasb)'),member('method','releaseEntryLock','s'),member('signal','isSyncingChanged','b'),member('signal','documentFinished','(ay)','a(ay)','a(ay)')]
        good=make(*fields)
        self.assertEqual(m.contract(b'junk\0'+good+b'\0junk')['expected_xml_profile'],'legacy')
        old=make(*fields[:3],member('signal','documentFinished','s','as'))
        self.assertEqual(m.contract(old)['expected_xml_profile'],'unsupported')
        self.assertEqual(m.contract(good+b'\0'+old)['expected_xml_profile'],'unsupported')
        self.assertEqual(m.contract(make(*fields,fields[0]))['expected_xml_profile'],'unsupported')
