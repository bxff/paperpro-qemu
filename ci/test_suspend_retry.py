"""Retry policy only; real hardware success still requires native wake evidence."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from tabletvm import NativeSuspendAborted, TabletVM

class NativeSuspendRetryTests(unittest.TestCase):
    def test_explicit_completed_abort_then_success(self):
        with tempfile.TemporaryDirectory() as d:
            v=Mock(artifacts=Path(d))
            v._suspend_resume_once.side_effect=[NativeSuspendAborted('explicit abort'), {'native_suspend_exit':True}]
            r=TabletVM.suspend_resume(v,'mem','rtc',17)
            self.assertEqual(r,{'native_suspend_exit':True,'attempts':2})
            self.assertEqual(v._suspend_resume_once.call_count,2)
            self.assertEqual(json.loads((Path(d)/'native-suspend-aborts.jsonl').read_text())['attempt'],1)
    def test_no_retry_after_timeout_or_unattributed_wake(self):
        for error in [TimeoutError('native hang'),RuntimeError('wrong IRQ'),RuntimeError('reboot')]:
            with tempfile.TemporaryDirectory() as d:
                v=Mock(artifacts=Path(d));v._suspend_resume_once.side_effect=error
                with self.assertRaises(type(error)):
                    TabletVM.suspend_resume(v,'mem','rtc',17)
                self.assertEqual(v._suspend_resume_once.call_count,1)
                self.assertFalse((Path(d)/'native-suspend-aborts.jsonl').exists())
    def test_three_completed_aborts_still_fail(self):
        with tempfile.TemporaryDirectory() as d:
            v=Mock(artifacts=Path(d));v._suspend_resume_once.side_effect=NativeSuspendAborted('explicit abort')
            with self.assertRaises(NativeSuspendAborted):
                TabletVM.suspend_resume(v,'mem','rtc',17)
            self.assertEqual(v._suspend_resume_once.call_count,3)
            self.assertEqual(len((Path(d)/'native-suspend-aborts.jsonl').read_text().splitlines()),3)
