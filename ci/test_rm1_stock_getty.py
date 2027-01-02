"""Old/modern genuine path selection; no stock rootfs or guest required."""
import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'repo'))
try:
 from eink_emulator.images import remarkable as image
except ImportError:image=None
MODERN='/usr/lib/systemd/system/serial-getty@.service';OLD='/lib/systemd/system/serial-getty@.service'
OLD_UNIT=b'[Service]\nExecStart=-/sbin/agetty -8 -L %I 115200 $TERM\nType=idle\n'
MODERN_UNIT=b'[Service]\nExecStart=-/usr/sbin/agetty --noreset --noclear --issue-file=/etc/issue:/etc/issue.d:/run/issue.d:/usr/lib/issue.d --keep-baud 115200,57600,38400,9600 - ${TERM}\nType=idle\n'
@unittest.skipUnless(image and hasattr(image,'stock_getty_template'),'requires applied stock getty wrapper')
class StockGettyTests(unittest.TestCase):
 def select(self,files):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)/'disposable.img';scratch=Path(tmp)/'fixture.qcow2'
   def dump(prepared,guest,target):
    self.assertEqual(prepared,root);self.assertEqual(target.parent,scratch.parent)
    if guest not in files:raise ValueError('missing')
    target.write_bytes(files[guest])
   with patch.object(image,'dump_file',side_effect=dump):return image.stock_getty_template(root,scratch)
 def test_old_and_modern_exact_paths(self):
  self.assertEqual(self.select({OLD:OLD_UNIT}),OLD)
  self.assertEqual(self.select({MODERN:MODERN_UNIT}),MODERN)
  self.assertEqual(self.select({OLD:OLD_UNIT,MODERN:OLD_UNIT}),MODERN)
 def test_fail_closed_missing_ambiguous_and_unknown(self):
  for files in ({},{OLD:OLD_UNIT,MODERN:MODERN_UNIT},{OLD:OLD_UNIT+b'Extra=1\n',MODERN:OLD_UNIT},{OLD:b'ExecStart=/bin/false\n'},{MODERN:MODERN_UNIT,OLD:b'ExecStart=/bin/false\n'}):
   with self.subTest(files=files),self.assertRaises(ValueError):self.select(files)
