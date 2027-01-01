from weft_perf_metrics import matching_signals,process_cpu,awk_monitor,SignalCollector
import unittest
P='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa/bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb.rm'
H='signal time=1730000000.125 sender=:1.8 -> destination=(null destination) serial=123 path=/Synchronizer; interface=no.remarkable.sync.Synchronizer; member=documentFinished'
class Tests(unittest.TestCase):
    def test_string(self):
        self.assertEqual(matching_signals(H+'\n  array of bytes "'+P+'"', P),[{'guestRealtimeSeconds':1730000000.125,'serial':123}])
    def test_hex(self):
        self.assertEqual(len(matching_signals(H+'\n array of bytes [\n'+P.encode().hex(' ')+'\n ]', P)),1)
    def test_exact_no_wrong_interface(self):
        self.assertEqual(matching_signals(H+'\n array of bytes "'+P+'.bak"\n'+H.replace('documentFinished','documentProgress')+'\n array of bytes "'+P+'"', P),[])
    def test_cpu(self):
        raw="100\n88 (name with ) spaces) S 1 2 3 4 5 6 7 8 9 10 123 456 0"
        self.assertEqual(process_cpu(raw),{'pid':88,'ticksPerSecond':100,'userTicks':123,'systemTicks':456})
        self.assertIsNone(process_cpu("bad"))
    def test_awk(self):
        import subprocess
        def run(raw):
            return subprocess.run(['awk','-v','target='+P,'-v','targethex='+P.encode().hex(),awk_monitor()],input=raw,text=True,capture_output=True,check=True).stdout.splitlines()
        self.assertEqual(run(H+'\n array of bytes "'+P+'"\n'),['123 1730000000.125'])
        self.assertEqual(run(H+'\n array of bytes [\n'+P.encode().hex(' ')+'\n ]\n'),['123 1730000000.125'])
        self.assertEqual(run(H+'\n array of bytes "'+P+'.bak"\n'),[])
        self.assertEqual(run(H+'\n array of bytes "'+P+'"\n array of bytes "'+P+'"\n'),['123 1730000000.125'])
    def test_collector(self):
        c=SignalCollector()
        c.arrive('123','1730000000.125',123456000)
        self.assertEqual(c.wait(0,.001)['hostArrivalMs'],123.456)
        with self.assertRaises(TimeoutError):c.wait(1,.001)
        with self.assertRaises(ValueError):c.arrive('123','1730000000.125',123456001)
        with self.assertRaises(ValueError):c.arrive('wrong','1730000000.125',123456001)
if __name__=='__main__':unittest.main()
