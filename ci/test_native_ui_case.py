"""Empty-home selector regressions using native control geometry."""
import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('native_case',Path(__file__).with_name('native-ui-case.py'))
case=importlib.util.module_from_spec(spec);spec.loader.exec_module(case)
SELECTORS=['Action:2:1','QQuickMouseArea_QML_:3:1','QQuickMouseArea:3:1','QQuickMouseArea:2:1']

def node(i,x,y,w,h,kind='QQuickMouseArea',label='',enabled=True):
    return dict(id=i,bounds=[x,y,w,h],type=kind,label=label,role='control',enabled=enabled)

def snapshot(nodes):
    return {'nodes':[node(0,28,122,212,100,label='My files'),*nodes]}

class EmptyAddTests(unittest.TestCase):
    def test_plain_qquickmousearea_row_with_unrelated_header(self):
        s=snapshot([node(1,0,0,1620,120),node(2,632,0,355,126),node(3,1394,28,178,64),
                    node(4,18,112,1602,120),node(5,642,1948,112,112),node(6,754,1948,112,112),node(7,866,1948,112,112)])
        self.assertEqual([n['id'] for n in case.empty_add_actions(s,SELECTORS)],[6])
    def test_two_plain_actions_on_326_stock_home(self):
        s=snapshot([node(1,0,0,1620,120),node(2,632,0,355,126),node(3,1394,28,178,64),
                    node(4,18,112,1602,120),node(5,698,1948,112,112),node(6,810,1948,112,112)])
        self.assertEqual([n['id'] for n in case.empty_add_actions(s,SELECTORS)],[6])
    def test_generated_type_matches_both_selectors_once(self):
        s=snapshot([node(i,640+i*104,1940,104,120,kind='QQuickMouseArea_QML_2118') for i in (1,2,3)])
        self.assertEqual([n['id'] for n in case.empty_add_actions(s,SELECTORS)],[2])
    def test_launch_action_row(self):
        s=snapshot([node(1,699,1928,112,112,'Action'),node(2,811,1928,112,112,'Action')])
        self.assertEqual([n['id'] for n in case.empty_add_actions(s,SELECTORS)],[2])
    def test_ambiguous_rows_refused(self):
        rows=[node(i+3*j,100+i*104,1800+j*120,104,120) for j in (0,1) for i in (1,2,3)]
        self.assertEqual(case.empty_add_actions(snapshot(rows),SELECTORS),[])
    def test_non_uniform_spacing_refused(self):
        self.assertEqual(case.empty_add_actions(snapshot([node(1,0,200,100,100),node(2,100,200,100,100),node(3,950,200,100,100)]),SELECTORS),[])
    def test_requires_real_home_and_enabled_controls(self):
        nodes=[node(i,i*100,100,100,100,enabled=(i!=2)) for i in (1,2,3)]
        self.assertEqual(case.empty_add_actions(snapshot(nodes),SELECTORS),[])
        self.assertEqual(case.empty_add_actions({'nodes':[node(i,i*100,100,100,100) for i in (1,2,3)]},SELECTORS),[])

class PanelQuietTests(unittest.TestCase):
    def samples(self,frames=(1,1,1),digests=('a','a','a'),times=(0,2,4)):
        return [dict(active_frames=f,sha256=d,guest_uptime=t,host_elapsed=i*2)
                for i,(f,d,t) in enumerate(zip(frames,digests,times))]
    def test_real_guest_and_host_progress_required(self):
        self.assertTrue(case.panel_quiet(self.samples()))
        self.assertFalse(case.panel_quiet(self.samples(times=(10,10,10))))
    def test_active_drive_or_pixel_change_restarts_stabilization(self):
        self.assertFalse(case.panel_quiet(self.samples(frames=(1,2,2))))
        self.assertFalse(case.panel_quiet(self.samples(digests=('b','a','a'))))
        self.assertFalse(case.panel_quiet(self.samples(times=(0,1,3))))

if __name__=='__main__':unittest.main()
