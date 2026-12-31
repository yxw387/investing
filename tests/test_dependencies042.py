"""Offline dependency and safe-repair boundaries for structured records."""
from copy import deepcopy
from pathlib import Path
import unittest

from research.validation.dependencies import display_units, evaluate
from research.validation.schema import load


class Dependencies(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).parent / 'fixtures' / 'v042'
        self.r, self.e = load(root/'clean.json'), load(root/'clean.evidence.json')
        self.doc = self.e['documents']['annual']
        self.facts = self.r['financial_facts']
        self.metrics = self.r['calculated_metrics']

    def run_checked(self, test=True):
        before = deepcopy((self.r, self.e))
        out, checks, edits = evaluate(self.r, self.e, test=test, repair=True)
        self.assertEqual(before, (self.r, self.e))
        self.assertEqual((out, checks, []), evaluate(out, self.e, test=test, repair=True))
        self.assertEqual((out, checks, []), evaluate(out, self.e, test=test))
        for edit in edits:
            self.assertTrue({'path','before','after','reason','source_id'} <= edit.keys())
        return out, {c['id']: c['status'] for c in checks if c['status'] != 'PASS'}, edits

    def test_clean_and_mode(self):
        self.assertEqual((self.r, {}, []), self.run_checked())
        self.assertIn('source.annual.locator', self.run_checked(False)[1])
        for value in ('attachment:report.pdf', 'https://example.org/filing.pdf'):
            self.r['sources'][0]['locator'] = self.doc['locator'] = value
            self.assertEqual((self.r, {}, []), self.run_checked(False))
            self.assertIn('source.annual.locator', self.run_checked()[1])

    def test_global_lock(self):
        self.facts[0]['raw_value'] = 1
        for row, key, bad in [(self.r['security_identity'],'cik','1'), (self.r,'company','other'),
                              (self.r,'information_cutoff','2026-01-01'), (self.doc,'status','pending'),
                              (self.doc,'locator','simulated:other'), (self.facts[-1],'currency','EUR'),
                              (self.doc['facts'][1],'currency','JPY'), (self.metrics[0],'id','cash')]:
            with self.subTest(key=key):
                original = row[key]
                row[key] = bad
                _, issues, edits = self.run_checked()
                self.assertTrue(issues)
                self.assertFalse(edits)
                row[key] = original

    def test_local_missing_and_out_of_order(self):
        self.doc['facts'].pop()
        self.facts[0]['raw_value'] = 1
        for metric in self.metrics:
            metric['value'] = 7
        self.metrics.reverse()
        out, issues, edits = self.run_checked()
        self.assertEqual({'fact.debt.evidence':'UNKNOWN','metric.net_debt':'UNKNOWN'}, issues)
        self.assertEqual(3, len(edits))
        self.assertEqual([7,.4,500], [m['value'] for m in out['calculated_metrics']])
        self.assertEqual(1250, out['financial_facts'][0]['raw_value'])

    def test_field_amendment(self):
        revision = dict(self.r['sources'][0], id='new', published_at='2026-03-01',
                        locator='simulated:new', amends='annual')
        self.r['sources'].append(revision)
        revised = dict(self.facts[0], source_id='new', location='L20', raw_value=1500)
        self.e['documents']['new'] = dict(revision, status='verified', facts=[revised])
        out, issues, edits = self.run_checked()
        self.assertFalse(issues)
        self.assertEqual([revised]+self.facts[1:], out['financial_facts'])
        self.assertEqual(5, len(edits))
        self.assertEqual(['annual','new'], edits[-1]['source_id'])
        self.assertEqual(.5, out['calculated_metrics'][1]['value'])

    def test_inconsistent_evidence(self):
        other = dict(self.r['sources'][0], id='other', locator='simulated:other')
        self.r['sources'].append(other)
        competing = dict(self.facts[0], source_id='other', raw_value=900)
        self.e['documents']['other'] = dict(other, status='verified', facts=[competing])
        self.facts[-1]['raw_value'] = 1
        _, issues, edits = self.run_checked()
        self.assertEqual('FAIL', issues['fact.sales.evidence'])
        self.assertEqual(['fact.debt.raw_value'], [e['reason'] for e in edits])

    def test_scale_and_dimensionality(self):
        for row in (self.facts[1], self.doc['facts'][1]):
            row.update(unit='thousand', raw_value=750000)
        self.assertEqual((self.r, {}, []), self.run_checked())
        self.assertEqual(('USD','million'), display_units(self.r)['gross_profit'])
        self.assertEqual(('', 'decimal'), display_units(self.r)['gross_margin'])
        for row in (self.facts[1], self.doc['facts'][1]):
            row.update(metric='shares_outstanding')
        self.assertEqual('FAIL', self.run_checked()[1]['metric.gross_profit'])

    def test_cycles_and_unknown_op(self):
        self.metrics[0]['inputs'][1] = 'gross_margin'
        self.metrics.append(dict(id='bad', op='eval', inputs=['cash'], value=None))
        self.metrics[2]['value'] = 0
        _, issues, edits = self.run_checked()
        self.assertEqual('FAIL', issues['global.cycle'])
        self.assertEqual('FAIL', issues['metric.bad'])
        self.assertEqual(['metric.net_debt'], [e['reason'] for e in edits])

    def test_owner_inputs(self):
        self.r['assumptions'] = [dict(id='wacc', value=.10), dict(id='g', value=.02),
                                 dict(id='factor', value=.5)]
        self.metrics.extend([dict(id='sum', op='add', inputs=['sales','cost'], value=None),
                             dict(id='next', op='mul', inputs=['sum','factor'], value=None),
                             dict(id='tv', op='terminal_value', inputs=['next','wacc','g'], value=None)])
        out, issues, edits = self.run_checked()
        self.assertFalse(issues)
        self.assertEqual(12500, edits[-1]['after'])
        self.assertEqual(self.r['assumptions'], out['assumptions'])
        self.r['assumptions'][1]['value'] = .1
        out, issues, edits = self.run_checked()
        self.assertEqual({'metric.tv':'FAIL'}, issues)
        self.assertIsNone(out['calculated_metrics'][-1]['value'])
        self.assertEqual(self.r['assumptions'], out['assumptions'])

    def test_disguised_metric(self):
        for row in (self.facts[0], self.doc['facts'][0]):
            row['metric'] = 'gross_margin'
        self.assertEqual('FAIL', self.run_checked()[1]['fact.sales.kind'])

    def test_unstable_revision_key(self):
        source = dict(self.r['sources'][0], id='fix', locator='simulated:fix',
                      amends='annual', published_at='2026-03-09')
        self.r['sources'].append(source)
        changed = dict(self.facts[0], source_id='fix', metric='other', raw_value=890)
        self.e['documents']['fix'] = dict(source, status='verified', facts=[changed])
        self.facts[0]['raw_value'] = 0
        _, issues, edits = self.run_checked()
        self.assertEqual('FAIL', issues['fact.sales.evidence'])
        self.assertEqual([], edits)

    def test_evidence_and_declared_units(self):
        self.metrics[0].update(value=0, unit='billion')
        self.doc['facts'][2]['period'] = '2025-13-01'
        _, issues, edits = self.run_checked()
        self.assertEqual('FAIL', issues['fact.cash.period'])
        self.assertEqual('FAIL', issues['metric.gross_profit'])
        self.assertEqual([], edits)
