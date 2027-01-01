"""Real ephemeral host D-Bus smoke test (not a QEMU or Weft benchmark)."""
import os,shlex,subprocess,tempfile,threading,time,unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
from weft_perf_metrics import awk_monitor,matching_signals,SignalCollector
P='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa/bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb.rm'
RULE="type='signal',interface='no.remarkable.sync.Synchronizer',member='documentFinished'"
class Live(unittest.TestCase):
    @unittest.skipUnless('DBUS_SESSION_BUS_ADDRESS' in os.environ,'run under dbus-run-session')
    def test_live_callback(self):
        collector=SignalCollector()
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):
                arrival=time.monotonic_ns()
                q=parse_qs(urlsplit(self.path).query)
                collector.arrive(q['serial'][0],q['stamp'][0],arrival)
                self.send_response(204);self.end_headers()
        with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server,tempfile.TemporaryDirectory() as d:
            worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
            log=Path(d)/'dbus-monitor.log'
            endpoint='http://127.0.0.1:'+str(server.server_address[1])
            command=('dbus-monitor --session '+shlex.quote(RULE)+' | tee '+shlex.quote(str(log))+' | awk -v '+shlex.quote('target='+P)+' -v '+shlex.quote('targethex='+P.encode().hex())+' '+shlex.quote(awk_monitor())+' | while read -r serial stamp; do curl -fsS --max-time 3 -o /dev/null "'+endpoint+'?serial=$serial&stamp=$stamp"; done')
            proc=subprocess.Popen(['/bin/sh','-c',command],start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            try:
                # Receipt of the real bus NameAcquired monitor message proves
                # monitor has subscribed before the test signal.
                deadline=time.monotonic()+3
                while time.monotonic()<deadline:
                    if log.exists() and 'NameAcquired' in log.read_text():break
                    time.sleep(.03)
                else:self.fail('D-Bus monitor did not become ready')
                # An isolated local session bus, not a real tablet.
                args=['dbus-send','--session','--type=signal','/Synchronizer','no.remarkable.sync.Synchronizer.documentFinished']
                def emit(path):
                    subprocess.run(args+['array:byte:'+','.join(str(b) for b in path.encode())],check=True)
                emit(P+'.bak')
                with self.assertRaises(TimeoutError):collector.wait(0,.1)
                emit(P)
                seen=collector.wait(0,3)
                raw=log.read_text()
                self.assertEqual(matching_signals(raw,P),[{k:v for k,v in seen.items() if k!='hostArrivalMs'}])
                self.assertEqual(len(collector.snapshot()),1)
            finally:
                import signal
                os.killpg(proc.pid,signal.SIGTERM);proc.wait(timeout=3)
                proc.stderr.close()
                server.shutdown();worker.join()
if __name__=='__main__':unittest.main()
