"""Regression checks from recorded native window/UI projections; not live tests."""
import copy
import json
from pathlib import Path
import unittest
from controller import UIController
from qt_protocol import windows_from_context
from ui_tree import format_controls

ROOT = Path(__file__).resolve().parents[1]

def captured(name):
    return json.loads((ROOT / 'evidence' / name).read_text())

class RecordedClient:
    def __init__(self):
        self.raw = captured('qml-ui-raw.json')
        self.context = captured('qml-context-minimal.json')
        self.context_calls=0
    def engines(self): return [{'id': 1}]
    def contexts(self, _):
        self.context_calls+=1
        return self.context
    def window_probe(self, *_): return {'width': 1620,'height': 2160,'children': 3,'visible':True,'active':True}
    def snapshot(self, *_): return self.raw

class ControllerTests(unittest.TestCase):
    def test_discovery_and_click(self):
        client = RecordedClient()
        self.assertEqual(len(windows_from_context(client.context)),1)
        clicks = []
        controller = UIController(client, lambda x,y: clicks.append((x,y)))
        previous = controller.snapshot()
        target = next(n for n in previous['nodes'] if n['label'].lower() == 'quick sheets' and n['role']=='control')
        controller.click(previous,target['id'])
        x,y,w,h=target['bounds'];self.assertEqual(clicks,[(x+w//2,y+h//2)])
        client.raw = captured('qml-ui-after-raw.json')
        with self.assertRaises(ValueError): controller.click(previous,target['id'])
        self.assertEqual(len(clicks),1)
        editor = controller.snapshot()
        disabled = next(n for n in editor['nodes'] if n['label']=='Undo' and not n['enabled'])
        with self.assertRaises(ValueError): controller.click(editor,disabled['id'])
        self.assertEqual(len(clicks),1)
    def test_native_scroll_no_click_or_stale_target(self):
        c=RecordedClient();c.raw['elements'].append({'path':'0.99','role':'scroll','type':'QQuickFlickable','name':'Library contents','text':'','icon':'','enabled':True,'bounds':[100,200,800,1200]})
        drags=[];ctl=UIController(c,lambda *_:self.fail('scroll must not click'),lambda p:drags.append(p))
        snap=ctl.snapshot();n=next(n for n in snap['nodes'] if n['role']=='scroll' and n['label']=='Library contents')
        self.assertEqual(ctl.find('Library contents','scroll')['nodes'][0]['id'],n['id'])
        with self.assertRaises(ValueError):ctl.click(snap,n['id'])
        ctl.scroll(snap,n['id'],'down')
        self.assertGreater(drags[0][0][1],drags[0][-1][1])
        c.raw['elements'][-1]['bounds'][0]+=30
        with self.assertRaises(ValueError):ctl.scroll(snap,n['id'],'down')
    def test_text_view_keeps_unnamed_glyph_honest(self):
        c=RecordedClient()
        c.raw['elements'].append({'path':'0.991','role':'control','type':'IconButton','name':'','text':'\ue9f1','icon':'','enabled':True,'bounds':[100,200,40,40]})
        snap=UIController(c).snapshot()
        n=next(n for n in snap['nodes'] if n['path']=='0.991')
        self.assertEqual(n['label'],'')
        self.assertEqual(n['icon_hint'],'\ue9f1')
        self.assertIn('(unlabelled) [icon "\\ue9f1"]',format_controls(snap))
        self.assertIn('Quick',format_controls(snap))
    def test_active_root_cache_preserves_fresh_projection(self):
        c=RecordedClient();ctl=UIController(c)
        c.raw['window_active']=True
        a=ctl.snapshot();self.assertEqual(c.context_calls,1)
        c.raw=captured('qml-ui-after-raw.json');c.raw['window_active']=True
        b=ctl.snapshot();self.assertEqual(c.context_calls,1)
        self.assertNotEqual(a['snapshot'],b['snapshot'])
        c.raw['window_active']=False
        c.window_probe=lambda *_:{'width':1620,'height':2160,'children':3,'visible':True,'active':False}
        ctl.snapshot();self.assertEqual(c.context_calls,2)
    def test_truncation(self):
        client = RecordedClient();client.raw['truncated']=True
        with self.assertRaises(ValueError): UIController(client).snapshot()

if __name__=='__main__':unittest.main()
