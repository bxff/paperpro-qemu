import importlib.util,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('rules',Path(__file__).with_name('stock-subscriber-rules.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def event(sender,op,rule):
    return f'method call time=123.456 sender={sender} -> destination=org.freedesktop.DBus serial=1 path=/org/freedesktop/DBus; interface=org.freedesktop.DBus; member={op}\n   string "{rule}"\n'
class SubscriberTests(unittest.TestCase):
    def test_exact_sender_and_remove(self):
        rule="type='signal',sender='no.remarkable.sync',interface='no.remarkable.sync.Synchronizer',member='documentFinished',path='/Synchronizer'"
        raw=event(':1.4','AddMatch',rule)+event(':1.5','AddMatch',rule)
        r=m.parse(raw,[':1.4'],':1.6');self.assertEqual(r['xochitl_match_requests_observed'],1);self.assertTrue(r['possible_documentFinished_requested_matches'][0]['explicit_documentFinished'])
        self.assertEqual(m.parse(raw+event(':1.4','RemoveMatch',rule),[':1.4'],':1.6')['possible_documentFinished_requested_matches'],[])
    def test_wrong_member_sender_and_unparsed_not_silently_counted(self):
        raw=event(':1.4','AddMatch',"type='signal',sender=':1.7'")+event(':1.4','AddMatch',"type='signal',member='NameOwnerChanged'")+event(':1.4','AddMatch',"garbage")
        r=m.parse(raw,[':1.4'],':1.6');self.assertEqual(r['unparsed_requests'],1);self.assertEqual(r['possible_documentFinished_requested_matches'],[])
    def test_broad_and_payload_constraints(self):
        raw=event(':1.4','AddMatch',"type='signal'")+event(':1.4','AddMatch',"type='signal',arg0='synthetic'")
        r=m.parse(raw,[':1.4'],':1.6');self.assertEqual(len(r['possible_documentFinished_requested_matches']),2);self.assertTrue(any(row['unknown_payload_or_routing_constraints'] for row in r['possible_documentFinished_requested_matches']))
