import importlib.util
from pathlib import Path
import unittest
s=importlib.util.spec_from_file_location("report",Path(__file__).with_name("report-matrix.py"))
r=importlib.util.module_from_spec(s);s.loader.exec_module(r)
def row(channel,key,group="native-ui"):
    return dict(version="3.27.0.97",channel=channel,key=key,group=group)
class Report(unittest.TestCase):
    def test_exact_keys_and_groups(self):
        a=row("stable","stable")
        b=row("beta","beta")
        c=row("stable","stable","usb")
        jobs=[dict(name=r.name(x),id=i,status="completed",conclusion=q) for i,(x,q) in enumerate([(a,"success"),(b,"success"),(c,"failure")],1)]
        x=r.summarize({"include":[a,b,c]},jobs)
        self.assertEqual(x["firmware_objects"],2)
        self.assertEqual(x["objects_all_groups_passed"],1)
        self.assertEqual(x["counts"],{"pass":2,"failure":1})
    def test_legacy_truncated_name_resolved(self):
        a=row("beta","beta/"+"x"*65,"native-ui")
        n=r.legacy_name(a);self.assertEqual(len(n),100)
        for title in [n,r.legacy_full_name(a)]:
            self.assertTrue(r.summarize({"include":[a]},[dict(name=title,id=1,status="completed",conclusion="success")])["rows"][0]["pass"])
    def test_missing_and_cancelled_never_pass(self):
        a=row("stable","stable");b=row("beta","beta")
        x=r.summarize({"include":[a,b]},[dict(name=r.name(a),status="completed",conclusion="cancelled",id=1)])
        self.assertEqual(x["counts"],{"cancelled":1,"missing":1})
        self.assertEqual(x["objects_all_groups_passed"],0)
    def test_duplicate_unexpected_rejected(self):
        a=row("stable","stable")
        j=dict(name=r.name(a),status="completed",conclusion="success",id=1)
        with self.assertRaises(ValueError):r.summarize({"include":[a,a]},[j])
        with self.assertRaises(ValueError):r.summarize({"include":[a,row("stable","same-version-other-key")]},[j])
        with self.assertRaises(ValueError):r.summarize({"include":[a]},[j,j])
        with self.assertRaises(ValueError):r.summarize({"include":[a]},[dict(name=r.name(row("beta","beta")))])
if __name__=="__main__":unittest.main()
