"""Synthetic WBF protocol fixtures only; no vendor bytes."""
import sys
from pathlib import Path
import unittest,zlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rm2_waveform_trace import catalog,phase,report

def pointer(n):
    p=n.to_bytes(3,'little')
    return p+bytes([sum(p)&255])
def crc(raw):
    raw[:4]=b'\0'*4
    raw[:4]=zlib.crc32(raw).to_bytes(4,'little')
    return raw
def waveform():
    # Four frames, 256 bytes/frame, all source/target transitions darken.
    packed=bytes([0x55,255])*4+b'\xff'
    table=packed+bytes([sum(packed)&255])
    raw=bytearray(56+len(table))
    raw[4:8]=len(raw).to_bytes(4,'little')
    raw[32:36]=pointer(48);raw[36]=4;raw[40]=255;raw[41]=252
    raw[48:52]=pointer(52);raw[52:56]=pointer(56);raw[56:]=table
    return crc(raw)
class WaveformTests(unittest.TestCase):
    def test_full_synthetic_match_and_integrator(self):
        raw=waveform();rows=list(catalog(raw));self.assertEqual(len(rows),1)
        self.assertEqual(rows[0][2],bytes([0x55])*1024)
        data=report(raw,{'frames':4,'samples':[{'x':1,'y':2,'before':255,'after':127,'codes':'1111'}]})
        sample=data['samples'][0];self.assertTrue(sample['linear_replay_matches'])
        self.assertEqual(sample['best'][0]['covered_active'],4)
        self.assertEqual(sample['best'][0]['target_states'],list(range(32)))
    def test_checksums(self):
        raw=waveform();raw[-1]^=1
        with self.assertRaisesRegex(ValueError,'CRC32'):list(catalog(raw))
        with self.assertRaisesRegex(ValueError,'phase checksum'):list(catalog(crc(raw)))
        raw=waveform();raw[51]^=1
        with self.assertRaisesRegex(ValueError,'pointer checksum'):list(catalog(crc(raw)))
    def test_truncated_phase(self):
        with self.assertRaisesRegex(ValueError,'truncated RLE'):
            phase(b'\x01',0,255,252)
if __name__=='__main__':unittest.main()
