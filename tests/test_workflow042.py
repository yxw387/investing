"""End-to-end archive, handoff and provenance gates with actual isolated reviews."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from research.validation.inbox import scan
from research.validation.quality import DATA
from research.validation.report import write
from research.validation.schema import load
from research.validation.workflow import inspect_record


class Workflow(unittest.TestCase):
    def setUp(self):
        self.r=load(DATA/'clean.json')
        self.e=load(DATA/'clean.evidence.json')
        self.review=load(DATA/'clean.review.json')
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'inbox'
        self.package=self.root/'one'
        self.out=Path(tmp.name)/'out'
        self.package.mkdir(parents=True)
        shutil.copy(DATA/'clean.txt',self.package/'clean.txt')
        write(self.package/'record.json',self.r)
        write(self.package/'evidence.json',self.e)

    def check(self,review=None,test=True):
        return inspect_record(self.r,self.e,test,'quick-screen',str(self.package),review,True)

    def ingest(self):
        return scan(self.root,self.out,True)['packages']['one']

    def test_pending_then_auto_resume_and_changes(self):
        before=self.ingest()
        self.assertEqual('REVIEW_PENDING',before['decision'])
        self.assertIsNone(before['archive'])
        self.assertEqual(before,self.ingest())
        task=Path(before['task'])
        self.assertEqual(load(task)['digest'],self.review['digest'])
        write(task.parent/'independent.json',self.review)
        accepted=self.ingest()
        self.assertEqual('PASS',accepted['decision'])
        self.assertEqual(accepted,self.ingest())
        self.assertTrue(Path(accepted['archive']).exists())
        self.e['documents']['annual']['facts'][0]['raw_value']=1500
        write(self.package/'evidence.json',self.e)
        changed=self.ingest()
        self.assertEqual('REVIEW_PENDING',changed['decision'])
        self.assertIsNone(changed['archive'])
        r=load(Path(changed['output'])/'record.json')
        self.assertEqual(750,r['calculated_metrics'][0]['value'])
        self.assertEqual(.5,r['calculated_metrics'][1]['value'])
        self.assertNotEqual(changed['digest'],accepted['digest'])

    def test_resolved_template_across_all_outputs(self):
        write(self.package/'record.json',load(DATA/'flow/thesis.json'))
        write(self.package/'review.json',load(DATA/'flow/thesis.review.json'))
        entry=self.ingest()
        self.assertEqual('PASS',entry['decision'])
        folder=Path(entry['archive'])
        val=load(folder/'research.json')['calculated_metrics'][0]['value']
        self.assertEqual(val,load(folder/'theses.json')['theses'][0]['values']['gross_profit'])
        for name in ('research','executive','valuation'):
            text=(folder/(name+'.md')).read_text()
            self.assertIn(f'|gross_profit|{val}|USD million|',text)
            self.assertNotIn('{{',text)
        self.assertIn(f'Gross profit was USD {val}',(folder/'research.md').read_text())

    def test_owner_only(self):
        write(self.package/'record.json',load(DATA/'flow/choice.json'))
        write(self.package/'review.json',load(DATA/'flow/choice.review.json'))
        data=scan(self.root,self.out,True)
        self.assertEqual('HUMAN REVIEW',data['packages']['one']['decision'])
        self.assertEqual(['normalization'],[x['category'] for x in data['decisions']])
        run=Path(data['packages']['one']['output'])
        altered=load(run/'review.json')
        altered['reviewer']='Changed after review'
        write(run/'review.json',altered)
        rejected=scan(self.root,self.out,True)
        self.assertEqual('BLOCKED',rejected['packages']['one']['decision'])
        self.assertFalse(rejected['decisions'])
        self.r['human_decisions']=[dict(category='technical',question='Missing row')]
        write(self.package/'record.json',self.r)
        self.assertEqual([],scan(self.root,self.out,True)['decisions'])

    def test_original_and_self_review(self):
        self.assertEqual('PASS',self.check(self.review)[0]['decision'])
        self.review['reviewer']=' synthetic ANALYST '
        self.assertEqual('BLOCKED',self.check(self.review)[0]['decision'])
        self.review=load(DATA/'clean.review.json')
        (self.package/'clean.txt').write_text('altered')
        self.assertEqual('REVIEW_PENDING',self.check(self.review)[0]['decision'])
        (self.package/'clean.txt').unlink()
        self.r['financial_facts'][0]['raw_value']=3
        result,_,edits=self.check(self.review)
        self.assertEqual(('BLOCKED',[]),(result['decision'],edits))

    def test_cannot_override_numeric_or_simulation_boundary(self):
        self.r['calculated_metrics'][0]['raw_value']=99999
        self.assertEqual('BLOCKED',self.check()[0]['machine_decision'])
        self.r=load(DATA/'clean.json')
        self.r['simulated']=True
        self.r['sources'][0]['locator']=self.e['documents']['annual']['locator']='attachment:clean.txt'
        self.assertEqual('BLOCKED',self.check(test=False)[0]['machine_decision'])

    def test_cross_period_and_prose_conflict(self):
        self.r['financial_facts'][1]['period']='2024-12-31'
        self.e['documents']['annual']['facts'][1]['period']='2024-12-31'
        self.r['calculated_metrics'][0]['value']=1
        result,_,edits=self.check()
        self.assertEqual(('BLOCKED',[]),(result['decision'],edits))
        self.r=load(DATA/'clean.json')
        self.e=load(DATA/'clean.evidence.json')
        self.r['claims'][0]['statement']='Sales were 999.'
        self.assertEqual('BLOCKED',self.check()[0]['machine_decision'])

    def test_unknown_capex_independent_facts(self):
        r,e=self.r,self.e
        r['financial_facts'].append(dict(r['financial_facts'][0],id='capex',metric='capex',raw_value=None))
        r['calculated_metrics'].append(dict(id='fcff',op='sub',inputs=['gross_profit','capex'],value=None))
        for i,metric in enumerate(('diluted_shares','net_income')):
            f=dict(r['financial_facts'][0],id=metric,metric=metric,raw_value=0)
            r['financial_facts'].append(f)
            e['documents']['annual']['facts'].append(dict(f,raw_value=50+i))
        for i in (0,3):
            r['financial_facts'][i]['raw_value']=0
        result,updated,edits=self.check()
        self.assertEqual('BLOCKED',result['decision'])
        self.assertEqual(4,len(edits))
        self.assertEqual([1250,310,50,51],[updated['financial_facts'][i]['raw_value'] for i in (0,3,5,6)])
        self.assertIsNone(updated['calculated_metrics'][-1]['value'])
        self.assertIn('metric.fcff',[c['id'] for c in result['checks'] if c['status']=='UNKNOWN'])

    def test_invalid_review_requeues(self):
        item=self.ingest()
        response=Path(item['task']).parent/'independent.json'
        wrong=load(DATA/'clean.review.json')
        wrong['sources']['annual']['locator']='wrong'
        write(response,wrong)
        current=self.ingest()
        self.assertIsNone(current['archive'])
        self.assertNotEqual(item['task'],current['task'])
        write(Path(current['task']).parent/'independent.json',self.review)
        self.assertEqual('PASS',self.ingest()['decision'])

    def test_false_provenance_and_dangling_template(self):
        self.r['calculated_metrics'][0].update(source_id='fake',period='2020-01-01',location='L9')
        self.assertEqual('BLOCKED',self.check()[0]['machine_decision'])
        self.r=load(DATA/'clean.json')
        self.r['earnings_period']='{{absent}}'
        self.assertEqual('BLOCKED',self.check()[0]['machine_decision'])
        self.r=load(DATA/'flow/thesis.json')
        self.r['investment_theses'][0]['next_review_trigger']='next {{sales}}'
        self.assertEqual('BLOCKED',inspect_record(self.r,self.e,True,'initial-research',DATA)[0]['machine_decision'])

    def test_editor_contract(self):
        from research.validation.contract import schema
        self.assertEqual(set(schema()['required']),set(self.r))

    def test_critical_review_cannot_be_downgraded_to_digest_only(self):
        from research.validation.quality import require_review
        with self.assertRaises(ValueError):
            require_review([dict(id='review.digest',status='PASS')])

    def test_pilot_replay(self):
        inputs=DATA/'pilot'
        for file in inputs.iterdir():
            shutil.copy(file,self.package/file.name)
        item=self.ingest()
        self.assertEqual('PASS',item['decision'])
        archive=Path(item['archive'])
        self.assertEqual(load(archive/'manifest.json')['environment'],'simulation')
        self.assertEqual(load(archive/'theses.json')['values']['gross_margin'],.4)
        self.assertEqual(load(archive/'theses.json')['values']['net_debt'],120)

    def test_missing_review_for_critical_semantics(self):
        for suffix in ('.json','.evidence.json','.txt'):
            dest={'.json':'record.json','.evidence.json':'evidence.json','.txt':'outlook.txt'}[suffix]
            shutil.copy(DATA/('outlook'+suffix),self.package/dest)
        self.assertEqual('REVIEW_PENDING',self.ingest()['decision'])
        shutil.copy(DATA/'outlook.review.json',self.package/'review.json')
        entry=self.ingest()
        self.assertEqual('BLOCKED',entry['decision'])
        self.assertIsNone(entry['archive'])
        self.assertFalse(load(self.out/'simulation.json')['decisions'])
