"""Exact old and modern stock command fixtures; no rootfs or vendor binaries."""
import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'repo'))
try:
    from eink_emulator.images.remarkable import serial_login
except ImportError:
    serial_login=None

@unittest.skipUnless(serial_login,'requires applied source wrapper')
class ModernGettyTests(unittest.TestCase):
    def test_exact_commands_preserve_options(self):
        for cmd in ('ExecStart=-/sbin/agetty -8 -L %I 115200 $TERM',
                    'ExecStart=-/usr/sbin/agetty --noreset --noclear --issue-file=/etc/issue:/etc/issue.d:/run/issue.d:/usr/lib/issue.d --keep-baud 115200,57600,38400,9600 - ${TERM}'):
            before='[Service]\r\n'+cmd+'\r\nType=idle\r\n'
            executable,args=cmd.split(' ',1)
            self.assertEqual(serial_login(before),'[Service]\r\n'+executable+' --autologin root '+args+'\r\nType=idle\r\n')
    def test_unknown_duplicate_or_existing_autologin_rejected(self):
        for value in ('[Service]\n','ExecStart=-/sbin/agetty -8 -L ttyS0\n',
                      'ExecStart=-/sbin/agetty --autologin root -8 -L %I 115200 $TERM\n',
                      'ExecStart=-/sbin/agetty -8 -L %I 115200 $TERM\nExecStart=/bin/false\n'):
            with self.assertRaises(ValueError):serial_login(value)
