"""Recorded interactive controller protocol tests."""
import tempfile,unittest
from test_controller import RecordedClient,captured
from controller import UIController
from interactive import Interactive
class InteractiveTests(unittest.TestCase):
    def test_token_and_native_id(self):
        c=RecordedClient();clicks=[]
        def tap(x,y):
            clicks.append((x,y));c.raw=captured('qml-ui-after-raw.json')
        with tempfile.TemporaryDirectory() as tmp:
            t=Interactive(UIController(c,tap),tmp,lambda x:x)
            initial=t.execute({'op':'snapshot'})
            result=t.execute({'op':'find','selector':{'label':'Quick sheets','role':'control'}})
            self.assertEqual(len(result['nodes']),1)
            n=result['nodes'][0]['id']
            with self.assertRaises(ValueError):t.execute({'op':'click','snapshot':'stale','id':n})
            t.execute({'op':'click','snapshot':initial['snapshot'],'id':n})
            self.assertEqual(len(clicks),1)
            with self.assertRaises(ValueError):t.execute({'op':'click','snapshot':initial['snapshot'],'id':n})
            self.assertNotEqual(t.execute({'op':'snapshot'})['snapshot'],initial['snapshot'])
            self.assertTrue(t.execute({'op':'quit'})['quit'])
if __name__=='__main__':unittest.main()
