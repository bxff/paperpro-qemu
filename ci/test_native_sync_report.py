import importlib.util,json,tempfile,unittest
from pathlib import Path
s=importlib.util.spec_from_file_location('report',Path(__file__).with_name('native-sync-report.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class NativeReportTests(unittest.TestCase):
    a='a'*64;b='b'*64;commit='c'*40
    def setup_fixture(self,p):
        (p/'guest').mkdir()
        self.write(p/'summary.json',{'actualStockEditor':True,'firmware':'3.27.1.0','binarySha256':self.a,'transport':'usb','dbusProfile':'weft-dbus-profile=legacy','firstStrokes':44,'secondStrokes':94,'offlineStrokes':95,'openEditorVisualChangedPixels':0,'openEditorMatchesReopenedROI':False})
        self.write(p/'ingress-milestones.json',{'firmware':'3.27.1.0','binarySha256':self.a,'firstExact':True,'secondExact':True,'firstStrokes':44,'secondStrokes':94})
        self.write(p/'guest'/'dbus-profile.json',{'model':'remarkable-2','firmware':'3.27.1.0','profile':'weft-dbus-profile=legacy'})
        old={'count':94,'sha256':self.a};new={'count':95,'sha256':self.b}
        self.write(p/'offline-diagnostic.json',{'secondStrokes':94,'visual':{'changed_pixels':0},'reopen':{'closed':old,'reopened':old,'visual':{'matches_open_roi':False}},'stroke':{'before':old,'after_close':new},'poll':new|{'priorUnchanged':94},'reload':{'document_finished_count':1,'exact_relative_path_count':1,'actual_weft_wire_headers':[{'type':4,'member':'documentFinished','signature':'(ay)(aay)(aay)'}]}})
        a={'unparsed_requests':0,'possible_documentFinished_requested_matches':[]}
        self.write(p/'guest'/'qt-wire-after-signed-open.json',{'subscriber_after_signed_ingress_clean_open':a})
        self.write(p/'guest'/'xochitl-subscriber-after-reload.json',a)
    def write(self,p,j):p.write_text(json.dumps(j))
    def report(self,p,**kwargs):return m.report(p,'remarkable-2','3.27.1.0',self.commit,self.a,'usb','legacy',**kwargs)
    def test_durable_pass_live_unqualified(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);self.setup_fixture(p);r=self.report(p,wire_required=True)
            self.assertEqual(r['durable_signed_roundtrip'],'pass');self.assertEqual(r['live_stock_repaint']['status'],'unqualified-no-matching-subscriber-observed')
            with self.assertRaises(ValueError):self.report(p,require_live=True)
            with self.assertRaises(ValueError):self.report(p,execute_required=True)
    def test_fail_closed_missing_repeated_or_wrong_wire(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);self.setup_fixture(p);f=p/'offline-diagnostic.json';j=json.loads(f.read_text())
            for key,value in [('exact_relative_path_count',0),('document_finished_count',2),('actual_weft_wire_headers',[{'type':4,'member':'documentFinished','signature':'(ay)a(ay)a(ay)'}])]:
                x=json.loads(json.dumps(j));x['reload'][key]=value;self.write(f,x)
                with self.assertRaises(ValueError):self.report(p,wire_required=True)
            x=json.loads(json.dumps(j));x['reopen']['reopened']['sha256']=self.b;self.write(f,x)
            with self.assertRaises(ValueError):self.report(p)
