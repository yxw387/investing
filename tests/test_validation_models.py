"""Replay historical files without updating any saved result."""
import json
from copy import deepcopy
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from research.validation import valuation

ROOT = Path(__file__).resolve().parents[1]


def model(symbol, folder=''):
    path = ROOT / 'valuations' / symbol / '2026-12-29' / folder / 'record.json'
    return json.loads(path.read_text(encoding='utf8')), path


def checks(record, path):
    rows = valuation.validate(record, path)
    assert len({item['id'] for item in rows}) == len(rows)
    return {item['id']: item['status'] for item in rows}


class ValuationReview(TestCase):
    def test_historical_replay_and_immutable_input(self):
        for symbol, folder in [('YMM', ''), ('PDD', 'margin-review'), ('MRNA', ''), ('TCOM', '')]:
            record, path = model(symbol, folder)
            original = deepcopy(record)
            result = checks(record, path)
            self.assertEqual(result['valuation.reproducible'], 'PASS')
            self.assertEqual(result['valuation.saved_reverse'], 'PASS')
            self.assertFalse(set(result.values()) - {'PASS', 'NA'}, result)
            self.assertEqual(original, record)

    def test_alternative_does_not_clear_failed_required_reverse(self):
        result = checks(*model('TWST'))
        self.assertEqual(result['valuation.saved_reverse'], 'PASS')
        self.assertEqual(result['valuation.reverse_valuation'], 'FAIL')
        self.assertEqual(checks(*model('BABA'))['valuation.saved_reverse'], 'UNKNOWN')

    def test_arbitrary_prior_is_never_opened(self):
        record, path = model('YMM')
        record['previous_record'] = str(ROOT / 'README.md')
        with patch.object(valuation.cv, 'load_json', side_effect=AssertionError) as read:
            result = checks(record, path)
            read.assert_not_called()
        self.assertEqual(result['valuation.previous_comparison'], 'FAIL')

    def test_reconcile_shares_even_with_consistent_model_and_history(self):
        record, path = model('YMM')
        record['model_input']['base']['shares'] *= 1000
        record['history']['shares'] *= 1000
        record['saved_output'] = valuation.cv.run_tool(record)
        self.assertEqual(checks(record, path)['valuation.ledger'], 'FAIL')

    def test_wacc_versus_growth_for_all_scenarios(self):
        record, path = model('PDD')
        terminal = record['model_input']['scenarios'][-1]['terminal']
        for spread in (0, -.001):
            terminal['cost_of_capital'] = terminal['growth'] + spread
            self.assertEqual(checks(record, path)['valuation.wacc_vs_growth'], 'FAIL')

    def test_saved_grid_and_alternative_repricing(self):
        record, path = model('PDD')
        record['saved_output']['scenario_results'][0]['sensitivity']['rows'][0]['value_per_share'][0] += 1
        record['reverse_case']['value'] += .01
        result = checks(record, path)
        for name in ('reproducible', 'sensitivity', 'saved_reverse'):
            self.assertEqual(result['valuation.' + name], 'FAIL')

    def test_cashflow_bridge_and_missing_result(self):
        record, path = model('MRNA')
        record['model_input']['scenarios'][0]['branches'][0]['equity_bridge']['debt'] = 0
        del record['saved_output']
        result = checks(record, path)
        self.assertEqual(result['valuation.ledger'], 'FAIL')
        self.assertEqual(result['valuation.saved_output'], 'FAIL')

    def test_bridge_and_quote_source_mismatch(self):
        for name in ('close','cross_holdings','other_claims'):
            record, path = model('PDD')
            next(s for s in record['sources'] if s['input'] == name)['value'] = 0
            self.assertEqual(checks(record,path)['valuation.ledger'], 'FAIL')
        record,path = model('TCOM')
        record['sources'][3].update(input='diluted shares',value=0)
        self.assertEqual(checks(record,path)['valuation.ledger'], 'FAIL')
