from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from research.validation.replay import EX, evaluate
from research.validation.schema import PROFILES, digest, load
from research.validation.validator import inspect
from research.validation.repair import repair


class Acceptance(unittest.TestCase):
    def setUp(self):
        self.record = load(EX/'mu.json')
        self.ev = load(EX/'mu.evidence.json')
        self.review = load(EX/'mu.review.json')

    def issues(self, profile='quick-screen'):
        result = inspect(self.record,profile,self.ev,None,EX/'mu.json')
        return {c['id'] for c in result['checks'] if c['status'] in ('FAIL','UNKNOWN')}

    def test_measured_cases(self):
        results = evaluate()
        self.assertEqual(results['counts']['mismatches'],0,results['cases'])
        self.assertGreaterEqual(results['counts']['FAIL'],17)

    def test_profiles_and_sections(self):
        self.assertEqual(len(PROFILES),6)
        self.assertEqual(self.issues(),{'review.missing'})
        for p,k in [('initial-research','section.risks'),('deep-research','valuation'),
                    ('valuation','valuation'),('earnings-update','section.earnings_period'),
                    ('thesis-review','section.previous_thesis')]:
            self.assertIn(k,self.issues(p))
        self.record.update(earnings_period='2026-12-03', changes='Higher reported EPS',
                           comparison='Prior quarter versus current quarter')
        self.assertEqual(self.issues('earnings-update'),{'review.missing'})

    def test_history_cannot_hide_outdated_data(self):
        src = self.record['sources'][0]
        src['role']='historical'
        self.assertIn('current',self.issues())
        self.record['sources'].append(dict(src,id='unused',role='current'))
        self.assertTrue({'current','duplicate.url','duplicate.accession'} <= self.issues())

    def test_one_filing_several_columns_and_all_references(self):
        src = dict(self.record['sources'][0],id='prior',period_end='2026-09-03',role='historical')
        self.record['sources'].append(src)
        old = deepcopy(self.ev['filings'][0])
        old.update(src)
        old['metrics']['gaap_diluted_eps']['value']=32.87
        self.ev['filings'].append(old)
        self.record['claims'].append(dict(self.record['claims'][0],id='last',source_ids=['prior'],
            period_end='2026-09-03',value=32.87,text='FY26 Q4 GAAP diluted EPS'))
        self.assertEqual(self.issues(),{'review.missing'})
        self.record['claims'][0]['source_ids'].append('prior')
        self.assertTrue({'claim.eps.prior.period_end','claim.eps.prior.value'} <= self.issues())

    def test_ratio_and_zero(self):
        self.record['claims'].append(dict(self.record['claims'][0],id='basic',metric='basic',value=41.64))
        metrics = self.ev['filings'][0]['metrics']
        metrics['basic']=dict(metrics['gaap_diluted_eps'],value=41.64)
        self.record['claims'].append(dict(id='fraction',kind='calculation',operator='ratio',unit='ratio',
             value=7,operands=['eps','basic'],source_ids=['q1'],text='Diluted over basic'))
        self.assertIn('claim.fraction.calculation',self.issues())
        self.record, edits = repair(self.record,self.ev)
        self.assertEqual(len(edits),1)
        self.assertEqual(self.issues(),{'review.missing'})
        self.record['claims'][2]['value']=metrics['basic']['value']=0
        self.assertIn('claim.fraction.calculation',self.issues())
        self.assertFalse(repair(self.record,self.ev)[1])

    def test_no_assumption_edits_or_unavailable_repairs(self):
        self.record['claims'].append(dict(id='a',kind='assumption',metric='gaap_diluted_eps',
                                           source_ids=['q1'],value=0,text='Scenario'))
        self.assertFalse(repair(self.record,self.ev)[1])
        self.record['claims'][0]['value']=8
        self.ev['filings'][0]['status']='unavailable'
        self.assertFalse(repair(self.record,self.ev)[1])

    def cli(self, expected, raw=None, reviewed=True):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            path = folder/'record.json'
            path.write_text(raw or json.dumps(self.record))
            original = path.read_bytes()
            args = [sys.executable,'-m','research.validation','--profile','quick-screen',
                    '--input',str(path),'--out',temp,'--repair','--evidence',str(EX/'mu.evidence.json')]
            if reviewed:
                rv = folder/'review.json'
                rv.write_text(json.dumps(self.review))
                args += ['--review',str(rv)]
            p = subprocess.run(args,text=True,capture_output=True)
            self.assertEqual(p.returncode,expected,p.stdout+p.stderr)
            dest = Path(json.loads(p.stdout)['output'])
            report = load(dest/'report.json')
            self.assertIn(report['decision'],(dest/'report.md').read_text())
            self.assertEqual(path.read_bytes(),original)
            self.assertLessEqual(len(report['repairs']),3)
            return report

    def test_safe_fix_exact_reviewed_digest_and_recheck(self):
        self.record['claims'][0]['value']=39.93
        self.record['identity']['ticker']=' mu '
        del self.record['sources'][0]['url']
        report = self.cli(0)
        self.assertEqual(len(report['repairs'][0]),3)
        self.assertEqual(report['attempts'][0]['decision'],'BLOCKED')
        self.assertEqual(report['decision'],'PASS')
        self.assertEqual(report['attempts'][-1]['checks'][-1]['id'],'reverification')

    def test_correction_invalidates_old_review(self):
        self.record['claims'][0]['value']=7
        self.review['digest']=digest(self.record,'quick-screen',self.ev)
        self.assertIn('review.digest',[c['id'] for c in self.cli(1)['unresolved']])
        self.assertIn('review.missing',[c['id'] for c in self.cli(1,reviewed=False)['unresolved']])

    def test_human_and_minor(self):
        issue = dict(severity='Judgment',target='loss',problem='Risk tolerance',evidence='Capital exposure',
                     impact='Requires a limit',fix='Owner to decide')
        self.review['issues']=[issue]
        self.assertEqual(self.cli(2)['decision'],'HUMAN REVIEW')
        issue['severity']='Minor'
        self.assertEqual(self.cli(0)['unresolved'][0]['severity'],'Minor')

    def test_invalid_json_and_types(self):
        for raw in ('{','{"a":1,"a":2}','{"value":NaN}','{"identity":null}'):
            self.assertEqual(self.cli(1,raw)['decision'],'BLOCKED')

    def test_public_queue_and_local_summary(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            package = root/'incoming'/'mu'
            package.mkdir(parents=True)
            for src, dst in [('mu','record'),('mu.evidence','evidence'),('mu.review','review')]:
                (package/(dst+'.json')).write_bytes((EX/(src+'.json')).read_bytes())
            (package/'profile.txt').write_text('quick-screen')
            cmd = [sys.executable,'-m','research.validation.queue','--out',str(root/'results')]
            scan = cmd+['--check',str(package.parent)]
            self.assertEqual(subprocess.run(scan,capture_output=True).returncode,0)
            (package/'record.json').write_bytes((EX/'challenge.json').read_bytes())
            self.assertEqual(subprocess.run(scan,capture_output=True).returncode,1)
            results = json.loads(subprocess.check_output(cmd))
            self.assertEqual([r['decision'] for r in results],['BLOCKED','PASS'])

    def test_do_not_repair_from_future_source(self):
        self.record['claims'][0]['value']=7
        self.record['as_of']='2026-12-16'
        self.assertFalse(repair(self.record,self.ev)[1])

    def test_other_profiles_can_clear_program_rules(self):
        path = EX.parents[2]/'valuations/PDD/2026-12-29/record.json'
        model = load(path)
        ident = dict(model['identity'],cik='0001737806',security='ADS')
        model['identity']=ident
        self.ev['identity']=self.record['identity']=ident
        self.record.update(as_of=ident['valuation_date'],valuation=model,risks='Demand erosion',
                           changes='Updated margin estimate',previous_thesis='Stable pricing',
                           hypotheses=[dict(text='Margins stabilize',evidence=['eps'],
                                            counterevidence='Costs rose',invalidation='Losses persist')])
        # Synthetic contract exercise. No assertion that the model supports the sample thesis.
        src = self.record['sources'][0]
        src.update(url='https://example.org/disclosure',accession='sample')
        self.ev['filings'][0].update(src,origin='IR')
        self.record['claims'].append(dict(id='a',kind='assumption',text='Stable pricing'))
        for p in ('deep-research','initial-research','thesis-review','valuation'):
            self.assertEqual(self.issues(p),{'review.missing'})
        self.assertEqual(inspect(model,'valuation',self.ev,None,path)['decision'],'BLOCKED')
        self.record['valuation']['identity']=dict(ident,security='ordinary')
        self.assertIn('model.security',self.issues('deep-research'))
