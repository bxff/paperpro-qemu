import gzip, importlib.util, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('local_backtest', Path(__file__).with_name('local-backtest.py'))
mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)

class LocalBacktestTests(unittest.TestCase):
    def test_compress_and_verify_screenshot(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary); raw=root/'test.ppm'; data=b'P6\n1 1\n255\n\x12\x34\x56'; raw.write_bytes(data)
            mod.compress_ppm(root)
            self.assertFalse(raw.exists()); self.assertEqual(gzip.decompress((root/'test.ppm.gz').read_bytes()),data)
    def test_refuse_existing_firmware_without_removing_it(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary); repo=root/'repo'; existing=repo/'firmware/versions'/mod.MODEL/'3.14.3.0'; existing.mkdir(parents=True)
            marker=existing/'preserve'; marker.write_text('original')
            row={'version':'3.14.3.0','key':'fixture.swu','channel':'stable'}
            with patch.object(mod,'REPO',repo), patch.object(mod,'run') as run:
                self.assertFalse(mod.qualify(row,root/'results',True)); run.assert_not_called()
            self.assertEqual(marker.read_text(),'original')
            state=json.loads(next((root/'results').rglob('status.json')).read_text()); self.assertEqual(state['status'],'fail')
    def test_failed_native_test_is_not_a_pass(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary); repo=root/'repo'; row={'version':'3.14.3.0','key':'fixture.swu','channel':'stable'}
            def run(args,out,output=None):
                if output=='firmware.json': (out/output).write_text(json.dumps({'key':row['key'],'version':row['version']}))
                elif output=='peripheral-fixtures.json': (out/output).write_text('{}')
                else: raise RuntimeError('native test failed')
            with patch.object(mod,'REPO',repo),patch.object(mod,'run',side_effect=run),patch.object(mod,'cleanup_generated') as cleanup:
                self.assertFalse(mod.qualify(row,root/'results',True)); cleanup.assert_not_called()
            state=json.loads(next((root/'results').rglob('status.json')).read_text()); self.assertEqual(state['status'],'fail')
    def test_cleanup_refuses_shared_base(self):
        with tempfile.TemporaryDirectory() as temporary:
            repo=Path(temporary); base=repo/'build/images'/f'{mod.MODEL}-x.qcow2'; base.parent.mkdir(parents=True); base.touch()
            firmware=repo/'fw'; firmware.mkdir(); path=str(base.relative_to(repo))
            for m in ['test','other']:
                d=repo/'machines'/m; d.mkdir(parents=True); (d/'machine.json').write_text(json.dumps({'base':path}))
            with patch.object(mod,'REPO',repo):
                with self.assertRaises(ValueError):mod.cleanup_generated('test',firmware,set())
            self.assertTrue(firmware.is_dir()); self.assertTrue(base.exists()); self.assertTrue((repo/'machines/test').is_dir())

if __name__=='__main__':unittest.main()
