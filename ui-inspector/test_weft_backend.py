import unittest
from types import SimpleNamespace
from weft_backend import WeftTap

class TestNativeInputAdapter(unittest.TestCase):
    def test_portrait_conversion_and_host(self):
        calls=[]
        def run(args, **kwargs):
            calls.append(args)
            return SimpleNamespace(stdout='0\n')
        tap=WeftTap('paper-pro-test',run)
        tap(1619,2159)
        self.assertEqual(calls, [['weft-tablet','--host','paper-pro-test','orientation'],
                                 ['weft-tablet','--host','paper-pro-test','tap','1.000000000','1.000000000']])
    def test_reject_rotation_before_input(self):
        calls=[]
        def run(args, **kwargs):
            calls.append(args)
            return SimpleNamespace(stdout='90\n')
        with self.assertRaises(ValueError):WeftTap('test',run)(100,100)
        self.assertEqual(len(calls),1)
    def test_invalid_bounds(self):
        with self.assertRaises(ValueError):WeftTap('test',lambda *a,**kw:self.fail('unexpected input'))(1620,0)

if __name__=='__main__':unittest.main()
