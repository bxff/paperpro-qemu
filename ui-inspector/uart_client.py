"""Qt inspector transport over the synthetic VM's existing UART shell.
No networking listener is needed on the host. Commands are fixed and the guest
only connects to its own loopback debugger. Never use this against real devices.
"""
import base64
import hashlib
import gzip
import io
import re
import uuid
from qt_protocol import (hello_packet,query_packet,fixed_projection_packet,
                         decode_frames,consume_hello,decode_engines,decode_context_response,
                         decode_projection,i32,ENGINE)

MAX_CAPTURE = 32 * 1024 * 1024
# Launch-era 3.14 has neither the base64 nor timeout BusyBox applet;
# its official OpenSSL binary and POSIX sleep/kill provide the same
# local transport without installing a package or modifying the guest.
BASE64_FUNCTIONS = (
    "dot_b64d() { if command -v base64 >/dev/null; then base64 -d; "
    "else openssl base64 -d -A; fi; }; "
    "dot_b64e() { if command -v base64 >/dev/null; then base64; "
    "else openssl base64; fi; }; "
)


def decode_uart_capture(raw):
    expected = re.search(r'^DOTHASH:([0-9a-f]{64})\s', raw, re.M)
    encoding = re.search(r'^DOTENC:(gzip|raw)$', raw, re.M)
    lines = re.findall(r'^DOTDATA:([A-Za-z0-9+/=]+)$', raw, re.M)
    if sum(map(len,lines)) > (MAX_CAPTURE * 4 // 3 + 8):
        raise ValueError('UART capture exceeds bound')
    data = base64.b64decode(''.join(lines), validate=True)
    if encoding and encoding.group(1) == 'gzip':
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
                data = stream.read(MAX_CAPTURE + 1)
        except (OSError, EOFError) as exc:
            raise ValueError('malformed compressed UART capture') from exc
    if len(data) > MAX_CAPTURE:
        raise ValueError('UART capture exceeds bound')
    if not expected or hashlib.sha256(data).hexdigest() != expected.group(1):
        raise ValueError('truncated or interleaved UART data')
    return data

class UartClient:
    def __init__(self,vm,port=3768):
        if not 1<=port<=65535:raise ValueError('invalid port')
        self.vm=vm;self.port=port
        self.next_id=1
        self._has_gzip=None

    def _run(self,command,timeout=90):
        r=self.vm.guest_run(command,timeout=timeout)
        if r['returncode']!=0:raise RuntimeError('guest inspector transport failed')
        return r['stdout']

    def _exchange(self,packet,decode):
        tag='dot_ui_'+uuid.uuid4().hex
        inp='/tmp/'+tag+'.b64';out='/tmp/'+tag+'.bin'
        try:
            if self._has_gzip is None:
                self._has_gzip=self.vm.guest_run('command -v gzip',timeout=90)['returncode']==0
            compress=self._has_gzip and len(packet)>512
            encoded=base64.b64encode(gzip.compress(packet,mtime=0) if compress else packet).decode('ascii')
            inflate=' | gzip -dc' if compress else ''
            for i in range(0,len(encoded),500):
                self._run(f"umask 077; printf '%s' '{encoded[i:i+500]}' {'>' if i==0 else '>>'} {inp}")
            hello=base64.b64encode(hello_packet()).decode('ascii')
            # Reproduce the proven guest-native nc handshake. A bounded timeout
            # may close a valid connection; the checked frames decide success.
            raw=self._run("umask 077; "+BASE64_FUNCTIONS+
                          f"(printf '%s' '{hello}' | dot_b64d; sleep 1; dot_b64d < {inp}{inflate}; sleep 3) | nc 127.0.0.1 {self.port} > {out} & "
                          f"dot_nc=$!; (sleep 12; kill \"$dot_nc\" 2>/dev/null || :) >/dev/null 2>&1 & dot_timer=$!; "
                          f"wait \"$dot_nc\" || :; kill \"$dot_timer\" 2>/dev/null || :; "
                          f"printf 'DOTHASH:'; sha256sum {out}; "
                          f"if command -v gzip >/dev/null; then echo DOTENC:gzip; gzip -c {out} | dot_b64e | sed 's/^/DOTDATA:/'; "
                          f"else echo DOTENC:raw; dot_b64e < {out} | sed 's/^/DOTDATA:/'; fi",timeout=330)
            data=decode_uart_capture(raw)
            frames=iter(decode_frames(data));consume_hello(frames)
            for frame in frames:
                value=decode(frame)
                if value is not None:return value
            raise ValueError('missing expected Qt response')
        finally:
            try:self._run(f'rm -f {inp} {out}',timeout=30)
            except Exception:pass

    def _id(self):
        value=self.next_id;self.next_id+=1;return value

    def _call(self,packet_factory,decode):
        # The historical UART also carries concurrent kernel diagnostics.
        # A hash-mismatch or missing response never becomes a usable tree.
        # Retry only the read-only query, with a fresh request ID each time.
        for attempt in range(3):
            ident=self._id()
            try:
                return self._exchange(packet_factory(ident),lambda f:decode(f,ident))
            except (ValueError,RuntimeError,TimeoutError,StopIteration) as exc:
                transient=isinstance(exc,(TimeoutError,StopIteration)) or str(exc) in (
                    'truncated or interleaved UART data','missing expected Qt response',
                    'missing Qt hello','guest inspector transport failed')
                if not transient or attempt==2:raise

    def engines(self):return self._call(lambda ident:query_packet(b'LIST_ENGINES',ident),decode_engines)
    def contexts(self,engine_id):return self._call(lambda ident:query_packet(b'LIST_OBJECTS',ident,i32(engine_id)),decode_context_response)
    def window_probe(self,root_id,engine_id):return self._call(lambda ident:fixed_projection_packet(ident,root_id,engine_id,'probe'),decode_projection)
    def snapshot(self,root_id,engine_id):return self._call(lambda ident:fixed_projection_packet(ident,root_id,engine_id),decode_projection)
