"""Offline catalog fixtures exercise exact filtering, pagination and fail-closed pinning."""
import importlib.util
from io import BytesIO
from pathlib import Path
import unittest
import hashlib
import tempfile
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('firmware_matrix',Path(__file__).with_name('firmware-matrix.py'))
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)

def page(keys,token=None):
    rows=''.join(f'<Contents><Key>{key}</Key><Size>123</Size><LastModified>2026-12-31</LastModified></Contents>' for key in keys)
    body=f'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">{rows}<IsTruncated>{str(token is not None).lower()}</IsTruncated>'
    if token:body+=f'<NextContinuationToken>{token}</NextContinuationToken>'
    return BytesIO((body+'</ListBucketResult>').encode())

class MatrixTests(unittest.TestCase):
    def test_filter_and_numeric_sort_across_pages(self):
        first=page(['remarkable-production-image-3.29.1.0-ferrari-public.swu','remarkable-production-image-3.29.1.0-rm2-public.swu','remarkable-production-image-3.29.1.0-ferrari-private.swu'],'second')
        second=page(['remarkable-production-image-3.9.1.0-ferrari-public.swu','remarkable-production-image-3.17.0.72-ferrari-public.swu'])
        with patch.object(mod,'vendor_request',side_effect=[first,second]) as request:
            result=mod.catalogue('remarkable-paper-pro')
            self.assertEqual([r['version'] for r in result],['3.9.1.0','3.17.0.72','3.29.1.0'])
            self.assertIn('continuation-token=second',request.call_args.args[0])
    def test_exact_stable_and_beta_objects_remain_distinct(self):
        stable='remarkable-production-image-3.29.1.0-ferrari-public.swu'
        beta='beta/'+stable
        old='remarkable-ct-prototype-image-3.14.1.10-ferrari-public.swu'
        with patch.object(mod,'vendor_request',return_value=page([stable,beta,old])):
            rows=mod.catalogue('remarkable-paper-pro')
        self.assertEqual([(r['channel'],r['key']) for r in rows],[('stable',old),('stable',stable),('beta',beta)])
    def test_historical_exact_hash_and_beta_not_assumed_same(self):
        class Head(BytesIO):headers={'Content-Length':'123','ETag':'"abc"'}
        stable={'model':'remarkable-paper-pro','version':'3.14.1.10','key':'remarkable-ct-prototype-image-3.14.1.10-ferrari-public.swu','size':123,'etag':'"abc"'}
        with patch.object(mod,'vendor_request',return_value=Head()):
            r=mod.metadata(stable)
        self.assertEqual(r['digest_source'],'codexctl-pinned')
        self.assertEqual(r['sha256'],'8c92f589900e7e355697206c71e2256d909313fcd96aa2c5fd9910ff04b062f1')
        with patch.object(mod,'vendor_request',return_value=Head()):
            beta=mod.metadata({**stable,'key':'beta/'+stable['key']})
        self.assertEqual(beta['digest_source'],'observed-official')
        self.assertIsNone(beta['sha256'])
    def test_stock_module_manifest_does_not_confuse_mu_msi_with_mailbox(self):
        listing=b'/1573/040755/0/0/6.12.49-test//\n'
        with patch.object(mod.subprocess,'check_output',side_effect=[
            listing,b'other.ko:',b'kernel/other.ko',
            b'alias of:N*T*Cfsl,imx6sx-mu-msiC* irq_imx_mu_msi',b'other=builtin',
        ]):
            self.assertEqual(mod.driver_manifest_capabilities('synthetic'),{
                'bootlog_driver':False,'mu_driver':False,'apbh_driver':False})
        with patch.object(mod.subprocess,'check_output',side_effect=[
            listing,b'kernel/drivers/mailbox/imx-mailbox.ko.zst:',
            b'kernel/drivers/platform/remarkable/bootlog.ko',
            b'alias of:N*T*Cfsl,imx7d-dma-apbhC* mxs_dma',b'other=builtin',
        ]):
            self.assertEqual(mod.driver_manifest_capabilities('synthetic'),{
                'bootlog_driver':True,'mu_driver':True,'apbh_driver':True})
    def test_reject_invalid_metadata(self):
        class Head(BytesIO):headers={'x-amz-meta-sha256':'a'*64,'Content-Length':'99'}
        with patch.object(mod,'vendor_request',return_value=Head()):
            with self.assertRaises(ValueError):mod.metadata({'key':'fixture.swu','size':123})
    def test_private_archive_exact_original_without_network(self):
        key='beta/remarkable-production-image-3.29.1.0-ferrari-public.swu'
        raw=b'synthetic firmware fixture, no vendor bytes'
        record=dict(status='verified',format='swu',key=key,device='ferrari',version='3.29.1.0',
                    channel='beta',verification='vendor-https-size-etag-and-computed-sha256',
                    sha256=hashlib.sha256(raw).hexdigest(),size=len(raw),url=mod.BUCKET+key)
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'fixture.swu';file.write_bytes(raw)
            with patch.object(mod,'vendor_request',side_effect=AssertionError('must not fetch')):
                selected=mod.archived_metadata('remarkable-paper-pro','3.29.1.0',key,record,file)
                self.assertEqual(selected['digest_source'],'private-verified-archive')
                self.assertEqual(selected['sha256'],record['sha256'])
                for bad in ({**record,'device':'rm2'},{**record,'sha256':'b'*64},
                            {**record,'url':'https://not-vendor.invalid/'+key},
                            {**record,'version':'3.28.0.0'}):
                    with self.assertRaises(ValueError):mod.archived_metadata('remarkable-paper-pro','3.29.1.0',key,bad,file)
                file.write_bytes(b'tampered')
                with self.assertRaises(ValueError):mod.archived_metadata('remarkable-paper-pro','3.29.1.0',key,record,file)
    def test_reject_non_version(self):
        with self.assertRaises(ValueError):mod.prepare('remarkable-paper-pro','latest')

if __name__=='__main__':unittest.main()
