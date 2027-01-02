import importlib.util
import pathlib
import unittest

spec=importlib.util.spec_from_file_location('compat',pathlib.Path(__file__).with_name('archive-compatibility-plan.py'))
compat=importlib.util.module_from_spec(spec);spec.loader.exec_module(compat)
WEFT='1'*40;EMU='2'*40;SHA='a'*64

def row(key,device='ferrari',version='3.29.1.0',channel='stable'):
    return dict(key=key,device=device,version=version,channel=channel,size=100)
def item(c,digest=SHA):
    return dict(c,status='verified',sha256=digest)

class Plan(unittest.TestCase):
    def test_exact_aliases_and_distinct_firmware_and_missing(self):
        a=row('stable.swu')
        b=row('beta/alias.swu',channel='beta')
        c=row('other.swu')
        d=row('missing.signed',device='rm1')
        e=row('move.swu',device='chiappa')
        cat=dict(objects=[a,b,c,d,e],unresolved_registry_entries=[dict(device='rm2',version='1.2.3.4')])
        man=dict(format='remarkable-original-sha256-v1',objects={x['key']:item(x,'b'*64 if x is c else SHA) for x in (a,b,c,e)})
        plan=compat.build_plan(cat,man,WEFT,EMU,{'chiappa':'3'*40})
        self.assertEqual(plan['catalogue_keys'],5)
        self.assertEqual(plan['available_keys'],4)
        self.assertEqual(plan['unique_exact_jobs'],3)
        r={x['key']:x for x in plan['rows']}
        self.assertEqual(r['stable.swu']['job_id'],r['beta/alias.swu']['job_id'])
        self.assertNotEqual(r['stable.swu']['job_id'],r['other.swu']['job_id'])
        self.assertIsNone(r['missing.signed']['job_id'])
        self.assertEqual(r['missing.signed']['archive_status'],'missing')
        move=next(j for j in plan['jobs'] if j['device']=='chiappa')
        self.assertEqual(move['emulator_sha'],'3'*40)
        self.assertEqual(move['stages']['weft_two_way_sync']['status'],'blocked_emulator_qualification')
        self.assertEqual(plan['unresolved'][0]['status'],'blocked_no_resolved_archive_key')
        self.assertFalse(plan['qualification_complete'])
        self.assertFalse(any(s['status']=='passed' for j in plan['jobs'] for s in j['stages'].values()))
    def test_other_models_never_inherit_ferrari_source_pin(self):
        move=row('move.swu',device='chiappa')
        legacy=row('legacy.swu',device='rm2')
        ferrari=row('pro.swu')
        cat=dict(objects=[move,legacy,ferrari])
        man=dict(format='remarkable-original-sha256-v1',objects={x['key']:item(x) for x in cat['objects']})
        plan=compat.build_plan(cat,man,WEFT,EMU)
        jobs={j['device']:j for j in plan['jobs']}
        self.assertIsNone(jobs['chiappa']['emulator_sha'])
        self.assertIsNone(jobs['rm2']['emulator_sha'])
        self.assertEqual(jobs['ferrari']['emulator_sha'],EMU)
        self.assertTrue(all(s['status']=='blocked_no_model_source_pin' for s in jobs['rm2']['stages'].values()))
    def test_identity_conflict_is_not_silently_accepted(self):
        a=row('stable.swu')
        b=item(a)
        b['version']='3.30.0.0'
        with self.assertRaisesRegex(ValueError,'identity mismatch'):
            compat.build_plan(dict(objects=[a]),dict(format='remarkable-original-sha256-v1',objects={a['key']:b}),WEFT,EMU)
    def test_unknown_model_invalid_sha_and_unsafe_key_rejected(self):
        for a in (row('../escape.swu'),row('unknown.swu','wrong')):
            with self.assertRaises(ValueError):
                compat.build_plan(dict(objects=[a]),dict(format='remarkable-original-sha256-v1',objects={}),WEFT,EMU)
        a=row('stable.swu')
        with self.assertRaisesRegex(ValueError,'invalid verified archive digest'):
            compat.build_plan(dict(objects=[a]),dict(format='remarkable-original-sha256-v1',objects={a['key']:item(a,'wrong')}),WEFT,EMU)

if __name__=='__main__':unittest.main()
