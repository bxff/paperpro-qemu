import importlib.util,unittest
from pathlib import Path
s=importlib.util.spec_from_file_location('probe',Path(__file__).with_name('legacy-execute-wire-timing.py'));p=importlib.util.module_from_spec(s);s.loader.exec_module(p)
def trace(first='10.105000',reply='10.005000',extra=''):
    head='method call time=10.000000 sender=:1.3 -> destination=no.remarkable.sync serial=2 path=/Synchronizer; interface=no.remarkable.sync.Synchronizer; member=execute\n'
    ret=f'method return time={reply} sender=:1.2 -> destination=:1.3 serial=9 reply_serial=2\n'
    signals=[]
    for i,n in enumerate(('isSyncingChanged','isSyncingChanged','finished','pathsDeleted')):
        stamp=first if not i else str(float(first)+i*.001)
        signals.append(f'signal time={stamp} sender=:1.2 -> destination=(null destination) serial={10+i} path=/Synchronizer; interface=no.remarkable.sync.Synchronizer; member={n}\n')
    return head+ret+''.join(signals)+extra
class LegacyTiming(unittest.TestCase):
    def test_guest_difference_and_exact_order(self):
        r=p.parse(trace(),':1.2');self.assertEqual(r['reply_to_first_signal_guest_ms'],100);self.assertTrue(r['reply_before_first_signal'])
    def test_reject_wrong_sender_and_nonempty(self):
        for raw in (trace().replace('reply_serial=2','reply_serial=3'),trace().replace('member=finished','member=documentFinished'),trace().replace('destination=:1.3 serial=9','destination=:1.4 serial=9')):
            with self.assertRaises(ValueError):p.parse(raw,':1.2')
