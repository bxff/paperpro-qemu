import os,socket,socketserver,subprocess,tempfile,threading,time,unittest
from pathlib import Path
class Echo(socketserver.BaseRequestHandler):
    def handle(self):
        chunks=[]
        while True:
            x=self.request.recv(4096)
            if not x:break
            chunks.append(x)
        self.request.sendall(b''.join(chunks)[::-1])
class TestGuestRelay(unittest.TestCase):
    def test_guest_loopback_proxy_concurrent_half_close(self):
        with tempfile.TemporaryDirectory() as d,socketserver.ThreadingTCPServer(('127.0.0.1',0),Echo) as remote:
            with socket.socket() as s:s.bind(('127.0.0.1',0));local=s.getsockname()[1]
            binary=Path(d)/'relay';source=Path(__file__).with_name('guest-loopback-relay.c')
            subprocess.run(['cc','-Wall','-Wextra','-Werror','-pthread','-D LAB_RELAY_IP="127.0.0.1"',f'-DLAB_RELAY_PORT={remote.server_address[1]}',f'-DLAB_LISTEN_PORT={local}',str(source),'-o',str(binary)],check=True,capture_output=True)
            thread=threading.Thread(target=remote.serve_forever,daemon=True);thread.start()
            proc=subprocess.Popen([str(binary)],start_new_session=True)
            clients=[]
            try:
                end=time.monotonic()+5
                while time.monotonic()<end:
                    try:
                        clients.append(socket.create_connection(('127.0.0.1',local),1));break
                    except ConnectionRefusedError:time.sleep(.05)
                assert clients
                clients.append(socket.create_connection(('127.0.0.1',local),3))
                for i,s in enumerate(clients):s.settimeout(3);s.sendall(bytes([i])*20000+b'abc');s.shutdown(socket.SHUT_WR)
                for i,s in enumerate(clients):
                    data=b''
                    while True:
                        x=s.recv(8192)
                        if not x:break
                        data+=x
                    self.assertEqual(data,b'cba'+bytes([i])*20000)
            finally:
                for s in clients:s.close()
                os.killpg(proc.pid,15);proc.wait(5);remote.shutdown();thread.join(5)
if __name__=='__main__':unittest.main()
