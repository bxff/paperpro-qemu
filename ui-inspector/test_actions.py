"""Recorded native UI action regression; not a live tablet test."""
import json,tempfile,unittest
from pathlib import Path
from actions import run_actions
from controller import UIController
from test_controller import RecordedClient,captured

class TestActions(unittest.TestCase):
    def test_native_selectors_and_stale_control(self):
        client=RecordedClient()
        clicks=[]
        def tap(x,y):
            clicks.append((x,y))
            client.raw=captured('qml-ui-after-raw.json')
        ctl=UIController(client,tap)
        with tempfile.TemporaryDirectory() as tmp:
            steps=[{'op':'wait','selector':{'label':'Quick sheets','role':'control'}},
                   {'op':'click','selector':{'label':'Quick sheets','role':'control'}},
                   {'op':'assert','selector':{'label':'Undo','role':'control','enabled':False}},
                   {'op':'snapshot'}]
            res=run_actions(ctl,steps,tmp)
            self.assertEqual(len(clicks),1)
            self.assertEqual(len(res),4)
            self.assertTrue((Path(tmp)/'003-snapshot.txt').is_file())
            with self.assertRaises(ValueError):run_actions(ctl,[{'op':'click','selector':{'label':'Explicitly absent control'}}],tmp)
            self.assertEqual(len(clicks),1)
    def test_no_arbitrary_coords_or_ambiguous_click(self):
        c=RecordedClient();ctl=UIController(c,lambda *_:self.fail('unexpected input'))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):run_actions(ctl,[{'op':'click','selector':{'x':50,'y':60}}],tmp)
            with self.assertRaises(ValueError):run_actions(ctl,[{'op':'click','selector':{'role':'control'}}],tmp)
if __name__=='__main__':unittest.main()
