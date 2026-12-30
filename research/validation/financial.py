"""Arithmetic on a dated Markdown snapshot. Rates are decimals, capex is a use of cash.

Scale currencies and shares independently. Never edit observations or assumptions here.
Forecasts use annual end-of-period FCFF. Other timing conventions require review.
"""
from collections import defaultdict
from math import isclose, isfinite
import re

from .schema import check, number

RATIOS = set('gross_margin margin growth revenue_growth fcf_growth ebit_growth tax_rate wacc terminal_growth '
             'terminal_reinvestment terminal_roic reinvestment incremental_roic riskfree_rate '
             'share probability upside'.split())
PER_SHARE = {'per_share', 'price', 'fair_value', 'weighted_value'}


def _scale(cell):
    key = cell['key']
    return 1 if key in RATIOS | PER_SHARE or key.startswith('growth_') else cell.get('scale', 1)


def _calc(fn, *args):
    if None not in args:
        try:
            x = fn(*args)
            if isfinite(x):
                return x
        except ArithmeticError:
            pass
    return None


def _ratio(a, b):
    return _calc(lambda x, y: x / y, a, b)


class _Model:
    def __init__(self, doc):
        self.doc = doc
        self.annual = not re.search(r'mid[- ]?year|stub period|年中折现|非整年折现', doc.get('text', ''), re.I)
        self.checks, self.edits = [], []
        self.rows = defaultdict(dict)
        self.cells = {}
        self.required = doc.get('profile') in ('valuation', 'deep-research')
        currency = doc.get('meta', {}).get('currency')
        if not currency:
            known = {c.get('currency') for c in doc['cells'] if c.get('currency')}
            if len(known) > 1:
                currency = 'unresolved currency'
        for c in doc['cells']:
            scope, period, k = c['scope'], c['period'], c['key']
            group = '.'.join(filter(None, (scope, period)))
            row = self.rows[scope].setdefault(period, {})
            factor, value = _scale(c), c.get('value')
            if k in row:
                self.add(group+'.'+k+'.duplicate.L'+str(c['line']), False, f"ambiguous duplicate L{c['line']}")
                row[k] = None
                self.cells.pop((group, k), None)
                continue
            if (currency and c.get('currency') and c['currency'] != currency
                    and k not in RATIOS | {'shares'} and not k.startswith('growth_')):
                self.add(group+'.'+k+'.currency', False, (currency, c['currency']), 'Critical')
                value = None
            if not number(value) or not number(factor) or factor <= 0 or not isfinite(value * factor):
                self.add(group+'.'+k+'.input', None, f"L{c['line']}: unresolved number or scale")
                row[k] = None
            else:
                row[k] = value * factor
                self.cells[group, k] = c
        self.a = self.rows['assumption'].get('', {})
        self.out = self.rows['output'].get('', {})
        self.base = self.rows['base'].get('', {})
        hist = self.rows['history']
        self.year = max((p for p in hist if re.fullmatch(r'FY[0-9]{4}', p)), default='')
        self.latest = hist.get(self.year, {})

    def add(self, rule, ok, evidence, severity='Major'):
        self.checks.append(check('finance.'+rule, ok, evidence,
                                 'Verify inputs, conventions and calculation for '+rule, severity))

    def compare(self, group, key, expected, formula, *, edit=False, required=False,
                severity='Major', rule=None):
        cell = self.cells.get((group, key))
        if not cell and not required:
            return
        value = cell.get('value') if cell else None
        line = cell['line'] if cell else '?'
        target = _ratio(expected, _scale(cell)) if cell and number(_scale(cell)) else None
        ok = None
        if number(value) and target is not None:
            tol = .00005 if key in RATIOS else .005 if key in PER_SHARE else .5 if value % 1 == 0 else .005
            ok = isclose(value, target, rel_tol=1e-10, abs_tol=tol+1e-12)
        rule = rule or group+'.'+key
        self.add(rule, ok, f'L{line} {formula}: reported={value}, expected={target}', severity)
        if ok is False and edit and not group.startswith('forecast.'):
            self.edits.append(dict(line=line, key=key, value=target, reason='finance.'+rule,
                                   scope=cell['scope'], period=cell['period']))

    def actuals(self):
        history = self.rows['history']
        for p, row in history.items():
            match = re.fullmatch(r'(FY)?([0-9]{4})(Q[1-4])?', p)
            prior = {}
            if match:
                prefix, year, suffix = match.groups('')
                prior = history.get(prefix+str(int(year)-1)+suffix, {})
            group = 'history.'+p if p else 'history'
            if 'cost_of_revenue' in row:
                self.compare(group,'gross_profit',_calc(lambda x,y:x-y,row.get('revenue'),row.get('cost_of_revenue')),
                             'revenue - cost of revenue')
            self.cash_flow(group, row)
            self.compare(group, 'gross_margin', _ratio(row.get('gross_profit'),row.get('revenue')),
                         'gross profit / revenue', edit=True)
            self.compare(group, 'net_debt', _calc(lambda d,c:d-c,row.get('debt'),row.get('cash')),
                         'debt - cash', edit=bool(re.search('net debt equals total debt less cash',self.doc.get('text',''),re.I)))
            self.compare(group, 'margin', _ratio(row.get('ebit'), row.get('revenue')),
                         'EBIT / revenue', edit=True)
            for k in ('revenue', 'ebit', 'fcf'):
                curr, prev = row.get(k), prior.get(k)
                if k == 'fcf':
                    curr, prev = (self.fcf(r) for r in (row, prior))
                growth = _calc(lambda x, y: x/y-1, curr, prev) if prev and prev > 0 else None
                self.compare(group, k+'_growth', growth, f'{k} YoY', edit=True)
        if self.base or self.required:
            self.cash_flow('base', self.base)
        for group in ('base', 'output'):
            for k in ('revenue', 'ebit', 'capex', 'da', 'nwc_change', 'cash', 'debt', 'shares'):
                if k in self.latest:
                    self.compare(group, k, self.latest[k], 'tie to '+self.year, severity='Critical')

    @staticmethod
    def fcf(row):
        capex = row.get('capex')
        if capex is not None and capex >= 0:
            return _calc(lambda x: x-capex, row.get('ocf'))

    def cash_flow(self, group, row):
        self.compare(group, 'fcf', self.fcf(row), 'OCF - capex', edit=True)
        tax = row.get('tax_rate', self.a.get('tax_rate') if group.startswith('forecast.') else None)
        nopat = _calc(lambda x, t: x*(1-t), row.get('ebit'), tax)
        if not group.startswith('forecast.'):
            self.compare(group, 'nopat', nopat, 'EBIT * (1-tax)', edit=True)
        investment = _calc(lambda c, d, n: c-d+n, row.get('capex'), row.get('da'), row.get('nwc_change'))
        if row.get('capex') is not None and row['capex'] < 0:
            investment = None  # unknown outflow convention
        fcff = _calc(lambda x, y: x-y, nopat, investment)
        self.compare(group, 'fcff', fcff, 'NOPAT + D&A - capex - ΔNWC',
                     edit=True,
                     required=self.required and group == 'base', severity='Critical')
        self.compare(group, 'reinvestment', _ratio(investment, nopat), '(capex - D&A + ΔNWC) / NOPAT')

    def segments(self):
        rows = self.rows['segment']
        if not rows:
            return
        names = [n.casefold() for n in rows]
        children = [n for n in names if any(re.search(r'(?:including|includes|含)\s*'+re.escape(n)+r'(?:\b|$)', parent)
                                            for parent in names if n != parent)]
        self.add('segment.overlap', not children, f'included twice: {children}')
        total = self.latest.get('revenue', self.base.get('revenue'))
        values = [r.get('revenue') for r in rows.values()]
        shares = [r.get('share') for r in rows.values()]
        if None not in shares:
            self.add('segment.share', isclose(sum(shares), 1, abs_tol=.0001), f'share sum={sum(shares)}')
        if None not in values and total is not None:
            self.add('segment.total', isclose(sum(values), total, rel_tol=1e-6), (sum(values), total))
            for name, r in rows.items():
                self.compare('segment.'+name, 'share', _ratio(r['revenue'], total), 'segment / total')

    def scenarios(self):
        rows = {p: r for p, r in self.rows['scenario'].items() if p}
        group = 'scenario' if ('scenario', 'weighted_value') in self.cells else 'output'
        if not rows and group == 'output' and 'weighted_value' not in self.out:
            return
        weights = [r.get('probability') for r in rows.values()]
        valid = None
        if weights and None not in weights:
            valid = all(0 <= p <= 1 for p in weights) and isclose(sum(weights), 1, abs_tol=1e-8)
        self.add('scenario.probability', valid, weights, 'Critical')
        terms = [_calc(lambda p, v: p*v, r.get('probability'), r.get('fair_value')) for r in rows.values()]
        value = sum(terms) if terms and None not in terms else None
        self.compare(group, 'weighted_value', value, 'sum(p * value), unnormalized',
                     edit=valid is True, required=True, rule='scenario.weighted_value')

    def forecast(self):
        rows = self.rows['forecast']
        rates = {}
        for key, value in self.a.items():
            m = re.fullmatch(r'growth_(\d{1,3})_(\d{1,3})', key)
            if m:
                start, end = map(int, m.groups())
                valid = 1 <= start <= end <= 100 and not any(i in rates for i in range(start, end+1))
                self.add('forecast.'+key, valid, (start, end))
                if valid:
                    rates.update(dict.fromkeys(range(start, end+1), value))
        years = sorted(int(y) for y in rows if re.fullmatch('[0-9]{4}', y))
        start = int(self.year[2:])+1 if self.year else min(years, default=0)
        horizon = max(max(rates, default=0), len(years))
        complete = bool(years) and len(years) == len(rows) and years == list(range(start, start+horizon))
        self.add('forecast.coverage', complete or None, f'from={start}, horizon={horizon}, years={years}')
        revenue = self.base.get('revenue', self.latest.get('revenue'))
        last = self.base.get('nopat')
        flows = []
        for year in years:
            r = rows[f'{year:04d}']
            group = 'forecast.'+str(year)
            growth = rates.get(year-start+1, self.a.get('growth', r.get('growth')))
            if year != start+len(flows):
                revenue = None
            revenue = _calc(lambda x, g: x*(1+g), revenue, growth)
            ebit = _calc(lambda x, m: x*m, revenue, self.a.get('margin', r.get('margin')))
            nopat = _calc(lambda x, t: x*(1-t), ebit, self.a.get('tax_rate', r.get('tax_rate')))
            if year-start+1 in rates or 'growth' in self.a:
                self.compare(group, 'growth', growth, 'assumed annual growth')
            self.compare(group, 'revenue', revenue, 'compounded annual revenue', required=self.required)
            self.compare(group, 'ebit', ebit, 'projected revenue * margin')
            self.compare(group, 'nopat', nopat, 'projected EBIT * (1-tax)')
            reinvest = r.get('reinvestment', self.a.get('reinvestment'))
            roic = r.get('incremental_roic', self.a.get('incremental_roic'))
            flow = r.get('fcff')
            expected = _calc(lambda n, i: n*(1-i), nopat, reinvest)
            if 'capex' in r:
                self.cash_flow(group, r)
            elif reinvest is not None or self.required:
                self.compare(group, 'fcff', expected, 'projected NOPAT * (1-reinvestment)', required=True)
            if reinvest is None:
                reinvest = _calc(lambda f, n: 1-f/n, flow, r.get('nopat'))
            g = _calc(lambda curr, prev: curr/prev-1, nopat, last)
            implied = _ratio(g, reinvest)
            if roic is not None or self.required:
                sustainable = _calc(lambda i, ret: i*ret, reinvest, roic)
                consistent = None if None in (g, sustainable) else isclose(g, sustainable, abs_tol=.0001)
                self.add(group+'.incremental_roic', consistent,
                         f'constant-rate NOPAT growth={g}, reinvestment={reinvest}, '
                         f'implied incremental ROIC={implied}, stated={roic}', 'Judgment')
            flows.append(flow)
            last = nopat if nopat is not None else r.get('nopat')
        if not complete and self.annual and years and years == list(range(start,start+len(years))):
            w = self.a.get('wacc')
            if number(w) and w > -1 and None not in flows:
                pv = _calc(lambda: sum(f/(1+w)**i for i,f in enumerate(flows,1)))
                self.add('forecast.partial_pv', None,
                         f'Visible years {years}, PV in currency units={pv}. Missing years are not zero.')
        return (flows, last) if complete and None not in flows else ([], None)

    def dcf(self):
        a, out = self.a, self.out
        w, g = a.get('wacc'), a.get('terminal_growth')
        roic, rr = a.get('terminal_roic'), a.get('terminal_reinvestment')
        spread = None if None in (w, g) else w > g > -1
        self.add('terminal.spread', spread, f'WACC={w} > g={g} > -1', 'Critical')
        needed = _ratio(g, roic)
        ok = None if None in (needed, rr) else isclose(rr, needed, abs_tol=.00005)
        self.add('terminal.reinvestment', ok, f'g / ROIC={needed}, stated={rr}', 'Critical')
        rf = a.get('riskfree_rate')
        if g is not None and rf is not None and g > rf:
            self.add('terminal.economics', None, f'g={g} exceeds risk-free={rf}; justify nominal long-run growth', 'Judgment')

        flows, last = self.forecast()
        explicit = terminal = None
        if not self.annual:
            self.add('forecast.timing', None, 'Only annual end-of-period discounting is supported')
        if flows and w is not None and w > -1 and self.annual:
            explicit = _calc(lambda: sum(f / (1+w)**i for i, f in enumerate(flows, 1)))
            if spread and ok and last is not None:
                terminal = _calc(lambda: last*(1+g)*(1-rr)/(w-g)/(1+w)**len(flows))
        self.compare('output', 'pv_explicit', explicit, 'annual end-of-year Σ FCFF[t] / (1+WACC)^t',
                     required=True, severity='Critical')
        self.compare('output', 'pv_terminal', terminal, 'discounted normalized year n+1 FCFF / (WACC-g)',
                     required=True, severity='Critical')
        ev = _calc(lambda x, y: x+y, out.get('pv_explicit'), out.get('pv_terminal'))
        self.compare('output', 'ev', ev, 'reported PVs sum', required=True, severity='Critical')
        self.bridge()

    def market(self):
        for period, row in self.rows['market'].items():
            group = 'market.'+period if period else 'market'
            if 'market_cap' in row:
                cap = _calc(lambda p,n:p*n,row.get('price'),row.get('outstanding'))
                self.compare(group,'market_cap',cap,'price * equivalent shares outstanding',severity='Critical')
                self.compare(group,'ev',_calc(lambda x,y:x+y,row.get('market_cap'),row.get('net_debt')),
                             'market cap + net debt, subject to other claims',severity='Critical')
            elif 'ev' in row:
                self.add(group+'.ev',None,'Missing market cap bridge')

    def bridge(self):
        out = self.out
        equity = _calc(lambda e, c, d: e+c-d, out.get('ev'), out.get('cash'), out.get('debt'))
        self.compare('output', 'equity', equity, 'reported EV + cash - debt (no other claims)',
                     required=True, severity='Critical')
        shares = out.get('shares')
        self.add('output.shares_positive', shares > 0 if shares is not None else None, shares, 'Critical')
        per_share = _ratio(out.get('equity'), shares) if shares and shares > 0 else None
        self.compare('output', 'per_share', per_share, 'reported equity / diluted shares',
                     required=True, severity='Critical')
        upside = _calc(lambda v, p: v/p-1, out.get('per_share'), out.get('price'))
        self.compare('output', 'upside', upside, 'reported per share / price - 1', edit=True)


def analyze(doc):
    """Return check records and proposed numeric edits in original display units."""
    m = _Model(doc)
    m.actuals()
    m.market()
    m.segments()
    m.scenarios()
    if m.required or m.rows['forecast'] or {'wacc', 'terminal_growth'} & m.a.keys() or 'pv_explicit' in m.out:
        m.dcf()
    elif 'ev' in m.out or 'equity' in m.out:
        m.bridge()
    return m.checks, m.edits
