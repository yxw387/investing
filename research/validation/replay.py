"""Offline audit corpus. Count named assertions, never incidental blockers such as missing review."""
from copy import deepcopy
import json
from pathlib import Path
from .schema import load
from .validator import inspect
from .valuation import cv

ROOT = Path(__file__).resolve().parents[2]
EX = Path(__file__).parent / 'examples'


def corpus():
    mu = load(EX/'mu.json')
    ev = load(EX/'mu.evidence.json')
    review = load(EX/'mu.review.json')
    yield 'MU original',mu,ev,review,'quick-screen','claim.eps.value','PASS'
    for k,v in [('period_end','2026-09-03'),('currency','CNY'),('scale',1000000),
                ('basis','annual'),('value',39.93)]:
        r = deepcopy(mu)
        r['claims'][0][k] = v
        yield 'Wrong '+k,r,ev,None,'quick-screen','claim.eps.'+k,'FAIL'
    for k,v in [('ticker','NVDA'),('company','Different issuer'),('security','ADS'),('cik','1045810')]:
        r = deepcopy(mu)
        r['identity'][k] = v
        yield 'Incorrect '+k,r,ev,None,'quick-screen','identity.'+k,'FAIL'
    r = deepcopy(mu)
    r['sources'][0]['published_at']='2026-12-18'
    yield 'Lookahead',r,ev,None,'quick-screen','source.q1.dates','FAIL'
    r = deepcopy(mu)
    r['sources'][0]['period_end']='2025-12-01'
    yield 'Stale quarter',r,ev,None,'quick-screen','source.q1.fresh','FAIL'
    for stamp,expected in [('2026-12-17','FAIL'),('2026-12-18','PASS')]:
        e = deepcopy(ev)
        e['filings'][0]['superseded_by']='a'
        e['filings'].append(dict(id='a',status='verified',amends='q1',published_at=stamp))
        yield 'Amendment '+stamp,mu,e,None,'quick-screen','source.q1.revision',expected
    e = deepcopy(ev)
    e['filings'][0]['status']='unavailable'
    yield 'Source offline',mu,e,None,'quick-screen','source.q1.access','UNKNOWN'
    r = deepcopy(mu)
    r['hypotheses']=[dict(text='Peak margins may reverse',evidence=['eps'],invalidation='Margins sustain')]
    yield 'No counterevidence',r,ev,None,'initial-research','hypothesis.0','FAIL'
    path = ROOT/'valuations/PDD/2026-12-29/record.json'
    model = load(path)
    yield 'PDD unmodified',model,{},None,'valuation','valuation.reproducible','PASS'
    r = deepcopy(model)
    r['model_input']['base']['shares'] *= 1000
    yield 'Share magnitude',r,{},None,'valuation','valuation.ledger','FAIL'
    r = deepcopy(model)
    t = r['model_input']['scenarios'][0]['terminal']
    t['cost_of_capital'] = t['growth'] - .01
    yield 'WACC below growth',r,{},None,'valuation','valuation.wacc_vs_growth','FAIL'
    r = deepcopy(model)
    r['saved_output']['scenario_results'][1]['equity_bridge']['value_per_share'] += 3
    yield 'Irreproducible output',r,{},None,'valuation','valuation.reproducible','FAIL'
    yield ('Unsupported assertion',load(EX/'challenge.json'),ev,load(EX/'challenge.review.json'),
           'quick-screen','review.claim.cycle','FAIL')


def evaluate():
    rows = []
    for case,record,ev,review,profile,key,expected in corpus():
        result = inspect(record,profile,ev,review,EX/'mu.json')
        found = next((c for c in result['checks'] if c['id']==key),{})
        rows.append(dict(case=case,rule=key,expected=expected,actual=found.get('status','ABSENT'),
                         severity=found.get('severity'),evidence=found.get('evidence')))
    counts = {v:sum(r['expected']==v for r in rows) for v in ('PASS','FAIL','UNKNOWN')}
    counts.update(false_positive=sum(r['expected']=='PASS' and r['actual']=='FAIL' for r in rows),
                  missed=sum(r['expected']=='FAIL' and r['actual']!='FAIL' for r in rows),
                  mismatches=sum(r['expected']!=r['actual'] for r in rows))
    return dict(counts=counts,cases=rows)


def replay():
    records = {}
    for path in sorted((ROOT/'valuations').rglob('record.json')):
        result = inspect(load(path),'valuation',{},None,path)
        records[str(path.relative_to(ROOT))] = dict(decision=result['decision'],digest=result['digest'],
            findings=[{'id':c['id'],'status':c['status']} for c in result['checks']
                      if c['status'] in ('FAIL','UNKNOWN')])
    nvda = load(ROOT/'research/universe/nvda-v25-2026-12-08.json')
    output = cv.run_tool(dict(tool=dict(name='value_fcff.py'),model_input=nvda))
    prices = [round(cv.per_share(s),2) for s in output['scenario_results']]
    mu = inspect(load(EX/'mu.json'),'quick-screen',load(EX/'mu.evidence.json'),
                 load(EX/'mu.review.json'),EX/'mu.json')
    return dict(valuations=records,nvda_raw_fcff=prices,mu=mu['decision'],evaluation=evaluate())


if __name__ == '__main__':
    report = replay()
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if (report['mu']!='PASS' or report['evaluation']['counts']['mismatches']
            or report['nvda_raw_fcff'] != [44.87,144.96,419.78]):
        raise SystemExit(1)
