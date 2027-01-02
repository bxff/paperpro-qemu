import importlib.util,struct,unittest
from pathlib import Path
p=Path(__file__).with_name('prepare-private-legacy-firmware.py');spec=importlib.util.spec_from_file_location('legacy_prepare',p);m=importlib.util.module_from_spec(spec)
try:spec.loader.exec_module(m)
except ImportError:m=None
@unittest.skipUnless(m,'requires exact applied source wrapper')
class LegacyPrepare(unittest.TestCase):
    def test_exact_legacy_model_version(self):
        good='[General]\n#PLATFORM=reMarkable2\nREMARKABLE_RELEASE_VERSION=3.0.4.1305\n'
        m.validate_release_text(good,'rm2','3.0.4.1305')
        for text in (good.replace('reMarkable2','reMarkable'),good.replace('3.0.4.1305','3.0.4.1306'),good+'REMARKABLE_RELEASE_VERSION=3.0.4.1305\n',good.replace('#PLATFORM=reMarkable2\n','')):
            with self.assertRaises(ValueError):m.validate_release_text(text,'rm2','3.0.4.1305')
    def test_exact_boot_header_only(self):
        valid=struct.pack('<I',0x402000d1)+bytes(40)
        m.validate_embedded_boot(valid)
        for raw in (b'',valid[:-1],bytes(44)):
            with self.assertRaises(ValueError):m.validate_embedded_boot(raw)
