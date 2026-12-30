"""Closed-form annual control, independent of the report parser and the MU case."""
from copy import deepcopy
import unittest

from research.validation.financial import analyze


def control(currency='EUR'):
    cells = []

    def row(scope, period='', **values):
        for k, v in values.items():
            cells.append(dict(scope=scope, period=period, key=k, value=v, currency=currency,
                              line=len(cells)+1, scale=1_000_000))

    row('history', 'FY2023', revenue=800, ebit=200, ocf=200, capex=80, fcf=120)
    row('history', 'FY2024', revenue=1000, ebit=250, margin=.25, revenue_growth=.25,
        ebit_growth=.25, ocf=230, capex=50, fcf=180, fcf_growth=.5, da=20,
        nwc_change=10, shares=50, cash=60, debt=20)
    row('base', revenue=1000, ebit=250, tax_rate=.2, nopat=200, da=20,
        capex=50, nwc_change=10, fcff=160, reinvestment=.2)
    row('segment', 'East', revenue=600, share=.6)
    row('segment', 'West', revenue=400, share=.4)
    row('assumption', wacc=.1, terminal_growth=.02, terminal_roic=.1,
        terminal_reinvestment=.2, growth_1_2=.1, tax_rate=.2, margin=.25,
        reinvestment=.2, incremental_roic=.5)
    row('forecast', '2025', revenue=1100, ebit=275, nopat=220, fcff=176)
    row('forecast', '2026', revenue=1210, ebit=302.5, nopat=242, fcff=193.6)
    # Growth equals WACC, so each discounted forecast contributes 160.
    # At steady state terminal PV is 160 * 1.02 / .08 = 2040.
    row('output', pv_explicit=320, pv_terminal=2040, ev=2360, cash=60, debt=20,
        equity=2400, shares=50, per_share=48, price=40, upside=.2)
    row('scenario', 'Low', probability=.2, fair_value=30)
    row('scenario', 'High', probability=.8, fair_value=50)
    row('scenario', weighted_value=46)
    return dict(meta=dict(currency=currency), profile='valuation', cells=cells)


def field(doc, name):
    return next(c for c in doc['cells'] if '.'.join(filter(None, (c['scope'], c['period'], c['key']))) == name)


def issues(doc):
    return {r['id'].removeprefix('finance.'): r['status'] for r in analyze(doc)[0] if r['status'] != 'PASS'}


class Financial(unittest.TestCase):
    def test_control(self):
        for ccy in ('EUR', 'JPY', 'USD'):
            doc = control(ccy)
            self.assertEqual({}, issues(doc))
            self.assertEqual([], analyze(doc)[1])
            field(doc, 'output.shares').update(value=50_000, scale=1000)
            self.assertEqual({}, issues(doc))

    def test_diagnostic_mutations(self):
        # Input address, injected error and expected failing check. Extra dependent
        # diagnostics do not count as separate detections.
        mutations = [
            ('history.FY2024.margin', .21, 'history.FY2024.margin'),
            ('history.FY2024.revenue_growth', .3, 'history.FY2024.revenue_growth'),
            ('history.FY2024.ebit_growth', .27, 'history.FY2024.ebit_growth'),
            ('history.FY2024.fcf_growth', .3, 'history.FY2024.fcf_growth'),
            ('history.FY2024.fcf', 190, 'history.FY2024.fcf'),
            ('history.FY2023.ocf', 180, 'history.FY2023.fcf'),
            ('base.ebit', 225, 'base.ebit'),
            ('base.capex', 40, 'base.capex'),
            ('base.revenue', 990, 'base.revenue'),
            ('base.tax_rate', .1, 'base.nopat'),
            ('base.nopat', 210, 'base.nopat'),
            ('base.da', 25, 'base.fcff'),
            ('base.nwc_change', -10, 'base.fcff'),
            ('base.reinvestment', .3, 'base.reinvestment'),
            ('segment.West.share', .5, 'segment.share'),
            ('segment.East.revenue', 655, 'segment.total'),
            ('assumption.wacc', .02, 'terminal.spread'),
            ('assumption.terminal_growth', .11, 'terminal.spread'),
            ('assumption.terminal_roic', .2, 'terminal.reinvestment'),
            ('assumption.terminal_reinvestment', .15, 'terminal.reinvestment'),
            ('assumption.growth_1_2', .05, 'forecast.2026.revenue'),
            ('assumption.incremental_roic', .3, 'forecast.2025.incremental_roic'),
            ('assumption.reinvestment', .3, 'forecast.2026.fcff'),
            ('forecast.2026.ebit', 310, 'forecast.2026.ebit'),
            ('forecast.2025.nopat', 210, 'forecast.2025.nopat'),
            ('forecast.2026.fcff', 160, 'output.pv_explicit'),
            ('output.pv_explicit', 330, 'output.pv_explicit'),
            ('output.pv_terminal', 1980, 'output.pv_terminal'),
            ('output.ev', 2400, 'output.ev'),
            ('output.cash', 55, 'output.cash'),
            ('output.debt', 15, 'output.debt'),
            ('output.equity', 2300, 'output.equity'),
            ('output.shares', 50_000, 'output.per_share'),
            ('output.per_share', 42, 'output.per_share'),
            ('output.upside', .1, 'output.upside'),
            ('scenario.Low.probability', .3, 'scenario.probability'),
            ('scenario.High.fair_value', 45, 'scenario.weighted_value'),
        ]
        for address, bad, rule in mutations:
            with self.subTest(address=address):
                doc = control()
                field(doc, address)['value'] = bad
                self.assertEqual(issues(doc).get(rule), 'FAIL')

    def test_missing_and_ambiguous(self):
        doc = control()
        field(doc, 'forecast.2025.fcff')['value'] = None
        self.assertEqual('UNKNOWN', issues(doc)['output.pv_explicit'])
        doc['cells'] = [c for c in doc['cells'] if c['period'] != '2025']
        self.assertEqual('UNKNOWN', issues(doc)['forecast.coverage'])
        doc['cells'].append(dict(field(doc, 'base.ebit'), value=300))
        self.assertTrue(any(k.startswith('base.ebit.duplicate') for k in issues(doc)))
        self.assertFalse(analyze(doc)[1])

    def test_model_boundary(self):
        doc = control()
        doc['text'] = 'DCF model with mid-year convention'
        self.assertEqual('UNKNOWN', issues(doc)['output.pv_explicit'])
        self.assertEqual('UNKNOWN', issues(doc)['output.pv_terminal'])
        doc = control()
        field(doc, 'base.capex')['value'] = -50
        self.assertEqual('UNKNOWN', issues(doc)['base.fcff'])
        self.assertEqual([], analyze(doc)[1])

    def test_only_arithmetic_and_idempotent(self):
        doc = control()
        targets = ('history.FY2024.fcf', 'base.fcff', 'base.nopat', 'history.FY2024.margin',
                   'output.upside', 'scenario.weighted_value')
        for name in targets:
            field(doc, name)['value'] += 1
        before = deepcopy(doc)
        _, edits = analyze(doc)
        self.assertEqual(before, doc)
        self.assertEqual(len(edits), len(targets))
        for e in edits:
            doc['cells'][e['line']-1]['value'] = e['value']
        self.assertEqual({}, issues(doc))
        self.assertEqual([], analyze(doc)[1])

    def test_no_edit_from_untrusted_inputs(self):
        doc = control()
        field(doc, 'history.FY2024.ocf').update(currency='CAD', value=500)
        field(doc, 'scenario.Low.probability')['value'] = -.1
        field(doc, 'assumption.wacc')['value'] = -.5
        self.assertEqual('FAIL', issues(doc)['history.FY2024.ocf.currency'])
        self.assertEqual('FAIL', issues(doc)['scenario.probability'])
        self.assertEqual([], analyze(doc)[1])

    def test_quarter_yoy_and_quick_screen(self):
        doc = control()
        doc['profile'] = 'quick-screen'
        doc['cells'] = [c for c in doc['cells'] if c['scope'] == 'history']
        for c in doc['cells']:
            c['period'] = c['period'][2:]+'Q2'
        self.assertEqual({}, issues(doc))
        field(doc, 'history.2023Q2.revenue')['period'] = '2023Q1'
        self.assertEqual('UNKNOWN', issues(doc)['history.2024Q2.revenue_growth'])
