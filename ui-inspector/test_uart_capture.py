"""Serial framing integrity and lossless compression tests."""
import base64
import gzip
import hashlib
import unittest
from unittest.mock import patch
from uart_client import decode_uart_capture,UartClient
from qt_protocol import consume_hello,decode_frames,decode_engines,string,blob,i32,string_list,frame as qt_frame,ENGINE,CLIENT
import struct


def frame(data, compress):
    payload=base64.b64encode(gzip.compress(data) if compress else data).decode()
    return "DOTHASH:"+hashlib.sha256(data).hexdigest()+"  fixture\nDOTENC:"+("gzip" if compress else "raw")+"\n"+"\n".join("DOTDATA:"+payload[i:i+76] for i in range(0,len(payload),76))+"\n"


class CaptureTests(unittest.TestCase):
    def test_compressed_and_raw(self):
        data=b"QML object tree\x00"*2000
        for compressed in (False,True):
            self.assertEqual(decode_uart_capture(frame(data,compressed)),data)

    def test_truncated_and_hash_mismatch(self):
        data=b"QML data"*30
        good=frame(data,False)
        with self.assertRaises(ValueError):decode_uart_capture(good[:-90])
        with self.assertRaises(ValueError):decode_uart_capture(good.replace(hashlib.sha256(data).hexdigest(),"0"*64))

    def test_historical_async_before_hello(self):
        event=qt_frame(string(ENGINE)+blob(blob(b'OBJECT_CREATED')+i32(-1)+i32(0)+i32(99)+i32(-1)))
        hello=qt_frame(string(CLIENT)+i32(0)+i32(1)+string_list([ENGINE])+i32(1)+struct.pack('>d',2.0)+i32(19))
        reply=qt_frame(string(ENGINE)+blob(blob(b'LIST_ENGINES_R')+i32(7)+i32(1)+string('fixture')+i32(42)))
        frames=iter(decode_frames(event*25+hello+reply))
        self.assertIn(ENGINE,consume_hello(frames)['services'])
        self.assertEqual(decode_engines(next(frames),7),[{'name':'fixture','id':42}])
        with self.assertRaises(ValueError):consume_hello(iter(decode_frames(reply+hello)))
        with self.assertRaises(ValueError):consume_hello(iter(decode_frames(event)))
        with self.assertRaises(ValueError):consume_hello(iter(decode_frames(qt_frame(string('unknown'))+hello)))

    def test_transient_retry_has_unique_query_ids(self):
        client=UartClient(None)
        seen=[]
        def exchange(packet,decode):
            seen.append(packet)
            if len(seen)==1:raise ValueError('truncated or interleaved UART data')
            return "verified"
        with patch.object(client,'_exchange',side_effect=exchange):
            self.assertEqual(client.engines(),"verified")
        self.assertEqual(len(set(seen)),2)
        with patch.object(client,'_exchange',side_effect=ValueError('unexpected pre-handshake service')) as mocked:
            with self.assertRaises(ValueError):client.engines()
            self.assertEqual(mocked.call_count,1)

    def test_expansion_bound(self):
        data=b"Q"*1000
        with patch("uart_client.MAX_CAPTURE",100):
            with self.assertRaises(ValueError):decode_uart_capture(frame(data,True))


if __name__=="__main__":
    unittest.main()
