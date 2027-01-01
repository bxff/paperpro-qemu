import unittest
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
from weft_backend import WeftTap, PhysicalController
from test_controller import RecordedClient, captured
from interactive import Interactive
from actions import run_actions

class TestNativeInputAdapter(unittest.TestCase):
    def backend(self,orientation='0',display='Normal'):
        calls=[]
        def run(args, **kwargs):
            calls.append(args)
            if args[-1]=='display-state':return SimpleNamespace(stdout=display+'\n')
            if args[-1]=='orientation':return SimpleNamespace(stdout=orientation+'\n')
            if args[-2]=='screenshot':Path(args[-1]).write_bytes(b'\x89PNG\r\n\x1a\n'+struct.pack('>I',13)+b'IHDR'+struct.pack('>II',1620,2160))
            return SimpleNamespace(stdout='')
        return WeftTap('paper-pro-test',run),calls
    def test_portrait_conversion_and_host(self):
        tap,calls=self.backend();tap(1619,2159)
        p=['weft-tablet','--host','paper-pro-test']
        self.assertEqual(calls,[p+['display-state'],p+['orientation'],p+['--rotate','0','tap','1.000000000','1.000000000']])
    def test_reject_rotation_before_input(self):
        tap,calls=self.backend(orientation='90')
        with self.assertRaises(ValueError):tap(100,100)
        self.assertEqual(len(calls),2)
    def test_reject_sleep_without_waking(self):
        tap,calls=self.backend(display='DeepSleep')
        with self.assertRaises(ValueError):tap(100,100)
        self.assertEqual(len(calls),1)
    def test_invalid_bounds(self):
        with self.assertRaises(ValueError):WeftTap('test',lambda *a,**kw:self.fail('unexpected input'))(1620,0)
    def test_swipe_real_native_input(self):
        tap,calls=self.backend();tap.drag([(0,2159),(0,1080),(0,0)])
        self.assertEqual(calls[-1][-7:],['--rotate','0','swipe','0.000000000','1.000000000','0.000000000','0.000000000'])
    def test_swipe_rejects_arbitrary_or_outside_path(self):
        tap,calls=self.backend()
        for points in ([(0,1),(2,3)],[(0,1),(0,2160)],[(0,1),(0,1)]):
            with self.assertRaises(ValueError):tap.drag(points)
        self.assertEqual(calls,[])
    def test_screenshot_native_png_and_no_overwrite(self):
        tap,calls=self.backend()
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'frame.ppm'; result=tap.screenshot(p)
            self.assertEqual(result,p.with_suffix('.png'));self.assertTrue(result.exists())
            self.assertEqual(calls[-1][-4:],['--rotate','0','screenshot',str(result)])
            with self.assertRaises(ValueError):tap.screenshot(p)

    def test_real_ui_tree_with_weft_input_and_stale_token(self):
        tap,calls=self.backend();client=RecordedClient()
        ctl=PhysicalController(client,tap,tap.drag)
        with tempfile.TemporaryDirectory() as td:
            session=Interactive(ctl,td,lambda name:tap.screenshot(Path(td)/name))
            before=session.execute({'op':'snapshot'})
            match=session.execute({'op':'find','selector':{'label':'Quick sheets','role':'control'}})['nodes'][0]
            session.execute({'op':'click','snapshot':before['snapshot'],'id':match['id']})
            self.assertEqual(calls[-1][-3],'tap')
            with self.assertRaises(ValueError):session.execute({'op':'click','snapshot':before['snapshot'],'id':match['id']})
            client.raw=captured('qml-ui-after-raw.json')
            result=run_actions(ctl,[{'op':'assert','selector':{'label':'Primary pen','role':'control'}},{'op':'screenshot'}],Path(td)/'batch',lambda name:tap.screenshot(Path(td)/name))
            self.assertTrue(Path(result[-1]['screenshot']).exists())

if __name__=='__main__':unittest.main()
