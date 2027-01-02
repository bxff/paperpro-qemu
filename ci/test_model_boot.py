"""Model topology and panel parser tests; not native boot evidence."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from tabletvm import TabletVM, model_geometry, isolated_nic

p=Path(__file__).with_name('model-boot.py')
spec=importlib.util.spec_from_file_location('model_boot',p)
boot=importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot)

class ModelBootTests(unittest.TestCase):
    def test_native_geometry(self):
        self.assertEqual(model_geometry('remarkable-1'),('imx6sl-remarkable1',1404,1872))
        self.assertEqual(model_geometry('remarkable-2'),('imx7d-remarkable2',1404,1872))
        self.assertEqual(model_geometry('remarkable-paper-pro'),('imx8mm-remarkable-paper-pro',1620,2160))
        with self.assertRaises(ValueError):model_geometry('remarkable-paper-pure')
        vm=object.__new__(TabletVM);vm.width,vm.height=1404,1872
        self.assertEqual([a['data']['value'] for a in vm._absolute(1403,1871)],[32767,32767])
        with self.assertRaises(ValueError):vm._absolute(1404,1871)

    def test_restricted_model_specific_native_transport(self):
        usb=isolated_nic(usb=True,ssh_forward=45678,rm2=True)
        self.assertEqual(usb,isolated_nic(usb=True,ssh_forward=45678).replace('paperpro-usb','remarkable2-usb').replace('usb-lab','rm2-usb'))
        self.assertIn('hostfwd=tcp:127.0.0.1:45678-10.11.99.1:2222',usb)
        wifi=isolated_nic(wifi_ap=True,service_forward=(8080,45678),rm2=True)
        self.assertTrue(wifi.startswith('user,model=remarkable2-wifi,id=rm2-wifi,restrict=on,'))
        self.assertIn('guestfwd=tcp:10.11.98.100:8080-cmd:',wifi)
        self.assertNotIn('hostfwd=',wifi)
        usb_dual=isolated_nic(usb=True,service_forward=[(8080,45678),(8081,45679)],rm2=True)
        self.assertIn('guestfwd=tcp:10.11.99.6:8080-cmd:',usb_dual)
        self.assertIn('guestfwd=tcp:10.11.99.6:8081-cmd:',usb_dual)
        self.assertNotIn('hostfwd=',usb_dual)
        dual=isolated_nic(wifi_ap=True,service_forward=[(8080,45678),(8081,45679)],rm2=True)
        self.assertIn('guestfwd=tcp:10.11.98.100:8080-cmd:',dual)
        self.assertIn('guestfwd=tcp:10.11.98.100:8081-cmd:',dual)
        with self.assertRaises(ValueError):isolated_nic(wifi_ap=True,service_forward=[(8080,45678),(8080,45679)],rm2=True)
        with self.assertRaises(ValueError):isolated_nic(usb=True,ssh_forward=22,rm2=True)

    def test_distinct_rm1_rndis_native_route(self):
        nic=isolated_nic(usb=True,service_forward=[(8081,45678)],rm1_rndis=True)
        self.assertTrue(nic.startswith('user,model=remarkable1-usb-rndis,id=rm1-rndis,restrict=on,'))
        self.assertIn('guestfwd=tcp:10.11.99.6:8081-cmd:',nic)
        self.assertNotIn('remarkable2-usb',nic)
        self.assertNotIn('hostfwd=',nic)
        for kwargs in ({'wifi_ap':True},{'usb':True,'rm2':True},{'usb':True,'ssh_forward':45678},{}):
            with self.assertRaises(ValueError):isolated_nic(rm1_rndis=True,**kwargs)

    def test_panel_format(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'panel.ppm'
            path.write_bytes(b'P6\n2 1\n255\n'+bytes([0,0,0,255,255,255]))
            self.assertEqual(boot.panel_stats(path,2,1)['mean'],127.5)
            with self.assertRaises(ValueError):boot.panel_stats(path,1,2)
            path.write_bytes(path.read_bytes()[:-1])
            with self.assertRaises(ValueError):boot.panel_stats(path,2,1)

    def test_exact_historical_identity(self):
        digest='a'*64
        vendor={'digest_source':'verified-private-vendor-archive legacy full CrAU embedded partition SHA','rootfs_proof':{'valid':True},'bootloader_source':'exact same original rootfs /boot/u-boot.imx'}
        for model,platform in [('remarkable-1','reMarkable'),('remarkable-2','reMarkable2')]:
            command=boot.identity_command(model,'3.0.4.1305',digest,vendor)
            self.assertIn('PLATFORM='+platform+'$',command)
            self.assertIn('REMARKABLE_RELEASE_VERSION=3.0.4.1305',command)
            self.assertNotIn('/usr/lib/os-release',command)
        self.assertIn('PLATFORM=reMarkable$',boot.identity_command('remarkable-1','2.10.2.356',digest,{**vendor,'digest_source':'pinned-official-legacy-full-CrAU'}))
        modern=boot.identity_command('remarkable-2','3.29.2.1',digest,{})
        self.assertIn('IMG_VERSION="3.29.2.1"',modern)
        with self.assertRaises(ValueError):boot.identity_command('remarkable-1','3.0.4.1305',digest,{**vendor,'rootfs_proof':None})
        with self.assertRaises(ValueError):boot.identity_command('remarkable-paper-pro','3.0.4.1305',digest,vendor)
        with self.assertRaises(ValueError):boot.identity_command('remarkable-1','3.0.4.1305;',digest,vendor)
