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

class RM1DriftReportTests(NativeReportTests):
    def fixture(self,p):
        self.setup_fixture(p)
        def change(path,fn):
            j=json.loads(path.read_text());fn(j);self.write(path,j)
        profile='weft-dbus-profile=current-metadata-drift'
        change(p/'summary.json',lambda j:j.update(firmware='3.30.0.119',dbusProfile=profile,openEditorVisualChangedPixels=None,openEditorMatchesReopenedROI=None))
        change(p/'ingress-milestones.json',lambda j:j.update(firmware='3.30.0.119'))
        stock='4fd7ce01da760cac730dd64fe8c1256471e01fe4a410da9af8572503b82483f8'
        package='f8afd485c2d14b561b4777602e52c110e544b212210396bf05e8f04b9b3c2b73'
        self.write(p/'guest'/'dbus-profile.json',{'model':'remarkable-1','firmware':'3.30.0.119','profile':profile,'preflight_exit':0,'preflight_receipt':profile,'runtime_marker':'dbus: claimed no.remarkable.sync with CurrentMetadataDrift profile','ordinary_unpaired':True,'stock_excluded':True,'original_sha256':package,'original_rootfs_sha256':'beb8e41ac772c5d86382fe086b3dc923bfb3f857926a77f7da1fb723e8dd966d','original_bootloader_sha256':'cd15a33616c6cbdf592fcdc5f1241b09cd2f495e05ccbce99dea173576f0a270','stock_xochitl_sha256':'9383c5ef0837dc33a5185c026f20ba806772f8957a181f016ec8dc391e1bd2db','stock_sync_sha256':stock,'stock_advertised_execute':'(asasasbi)','owners':{'stock':{'owner':':1.8','pid':101,'binary_sha256':stock},'candidate':{'owner':':1.10','pid':102,'binary_sha256':self.a}}})
        def offline(j):
            j['beforeClose']=j['reopen']['closed'];j['visual']={'status':'not-measured','changed_pixels':None};j['reopen']['visual']={'status':'not-measured','matches_open_roi':None}
            j['reload']['candidate_owner']=':1.10';j['reload']['actual_weft_wire_headers'][0]['sender']=':1.10'
        change(p/'offline-diagnostic.json',offline)
        self.write(p/'guest'/'rm1-current-execute.json',{'cli_returncode':0,'candidate_signal_count':0,'call':{'type':1,'member':'execute','signature':'(asasasb)','sender':':1.20','destination':':1.10','serial':2},'reply':{'type':2,'signature':'','sender':':1.10','destination':':1.20','reply_serial':2}})
        state={'rndis-host-ready':True,'rndis-host-phase':6,'rndis-enumeration-stage':5,'rndis-control-stage':0,'rndis-guest-frames':7,'rndis-host-frames':5,'rndis-rejected-frames':0,'stock_dhcp_unit':'usb-ethernet-udhcpd-usb0.service','stock_dhcp_unit_sha256':'5a95fa3aa800dc69119988e79d7ce78a202cbcbef03dac8bb4a40c9cae60bd96','stock_dhcp_config_sha256':'e9165e28e701f3bb009283d5afc51c03a7646a7b1c0cec426aae5e2d38cc5025','http_probe':True}
        self.write(p/'guest'/'rm1-rndis-evidence.json',{'initial':state,'reconnected':state,'disconnected':state|{'rndis-host-ready':False}})
    def rm1_report(self,p):
        return m.report(p,'remarkable-1','3.30.0.119',self.commit,self.a,'usb','current-metadata-drift',wire_required=True)
    def test_rm1_exact_drift(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);self.fixture(p);r=self.rm1_report(p);self.assertEqual(r['durable_signed_roundtrip'],'pass')
            self.assertEqual(r['live_stock_repaint']['status'],'unqualified-not-measured')
            self.assertTrue(r['native_dbus_delivery']['candidate_sender_verified'])
    def test_rm1_wrong_owner_or_cookie_or_before_close(self):
        for file,change in [('offline-diagnostic.json',lambda j:j['reload']['actual_weft_wire_headers'][0].update(sender=':1.11')),('offline-diagnostic.json',lambda j:j['beforeClose'].update(sha256=self.b)),('guest/rm1-current-execute.json',lambda j:j['reply'].update(reply_serial=3)),('guest/rm1-current-execute.json',lambda j:j['reply'].update(sender=':1.12')),('guest/dbus-profile.json',lambda j:j.update(preflight_receipt='weft-dbus-profile=current')),('guest/dbus-profile.json',lambda j:j.update(stock_sync_sha256=self.b)),('guest/rm1-rndis-evidence.json',lambda j:j['disconnected'].update({'rndis-host-ready':True})),('guest/rm1-rndis-evidence.json',lambda j:j['initial'].update({'stock_dhcp_unit':'busybox-udhcpd@usb0.service'})),('guest/rm1-rndis-evidence.json',lambda j:j['reconnected'].update({'stock_dhcp_config_sha256':self.b})),('guest/rm1-rndis-evidence.json',lambda j:j['initial'].update({'http_probe':False})),('offline-diagnostic.json',lambda j:j['visual'].update(changed_pixels=100))]:
            with tempfile.TemporaryDirectory() as td:
                p=Path(td);self.fixture(p);q=p/file;j=json.loads(q.read_text());change(j);self.write(q,j)
                with self.assertRaises(ValueError):self.rm1_report(p)
