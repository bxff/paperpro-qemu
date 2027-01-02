"""Synthetic archive parser checks; no waveform contents bundled."""
import io,sys,tarfile,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'repo'))
try:
    from eink_emulator.images.remarkable import rm2_waveform_from_archive
except ImportError:
    rm2_waveform_from_archive=None

@unittest.skipUnless(rm2_waveform_from_archive,'requires applied source wrapper')
class WaveformContainerTests(unittest.TestCase):
    name='320_R259_AFAB21_ED103TC2M1_TC.wbf'
    def archive(self,p,mode,entries):
        with tarfile.open(p,mode) as a:
            for name,value in entries:
                member=tarfile.TarInfo(name)
                if value is None:
                    member.type=tarfile.SYMTYPE;member.linkname='other.wbf';a.addfile(member)
                else:
                    member.size=len(value);a.addfile(member,io.BytesIO(value))
    def test_equivalent_compression(self):
        with tempfile.TemporaryDirectory() as tmp:
            for mode in ('w:gz','w:xz'):
                p=Path(tmp)/'archive';self.archive(p,mode,[('other.wbf',b'no'),('./'+self.name,b'exact fixture')])
                self.assertEqual(rm2_waveform_from_archive(p),(self.name,b'exact fixture'))
    def test_missing_duplicate_link_and_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            for entries in ([('other.wbf',b'no')],[(self.name,b'one'),('./'+self.name,b'two')],[(self.name,None)],[(self.name,b'')]):
                p=Path(tmp)/'archive';self.archive(p,'w:xz',entries)
                with self.assertRaises(ValueError):rm2_waveform_from_archive(p)
