"""Build offline quick-screen slices from repository snapshots, never primary-source reviews.

Run python3 -m research.validation.history042 from the repository root. Snapshot
dates describe the archived inputs. In particular NVDA has no filing period in
the model, so its period is the model date and its metrics are model inputs.
"""
import csv
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
# Keep prior immutable replays when the mutable universe ledger changes.
OUT = ROOT / 'work/history042' / sha256((ROOT / 'research/universe/universe.csv').read_bytes()).hexdigest()[:16]
CUTOFF = '2026-12-29'
FILES = {
    'MU.original.json': 'research/validation/examples/mu.json',
    'MU.ledger.json': 'research/validation/examples/mu.evidence.json',
    'NVDA.original.json': 'research/universe/nvda-v25-2026-12-08.json',
    'MRNA.original.json': 'valuations/MRNA/2026-12-29/record.json',
    'names.csv': 'research/universe/universe.csv',
    'issuers.csv': 'research/universe/sec-2026-12-29.csv',
}


def write(name, data):
    path = OUT / name
    if path.is_symlink():
        raise ValueError(f'Refusing to overwrite symlink {path}')
    if path.exists() and path.read_bytes() == data:
        return
    with path.open('xb') as stream:
        stream.write(data)


def save(name, obj):
    write(name, (json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode())


def row(name, ticker):
    with (OUT / name).open(encoding='utf-8-sig', newline='') as stream:
        match, = [r for r in csv.DictReader(stream) if r['ticker'] == ticker]
        return match


def identity(ticker, company, currency):
    url = row('issuers.csv', ticker)['submissions']
    cik, = re.findall(r'/CIK([0-9]{10})\.json$', url)
    return dict(ticker=ticker, company=company, currency=currency, cik=cik, security='unknown')


def emit(issuer, published, period, fields, risk, question, hashes):
    ticker = issuer['ticker']
    name = ticker + '.original.json'
    source = dict(id='archive', locator='attachment:' + name, published_at=published,
                  period_end=period, amends=None)
    facts = [dict(id=key, metric=metric, source_id='archive', raw_value=value,
                  currency=issuer['currency'], unit=unit, period=period, location=location)
             for key, metric, value, unit, location in fields]
    metrics = []
    if ticker == 'MU':
        statement = '历史样例中的单季 GAAP 稀释每股收益为 {{eps}} 美元。'
        refs = ['eps']
    else:
        net = Decimal(str(facts[0]['raw_value'])) - Decimal(str(facts[1]['raw_value']))
        metrics.append(dict(id='net_cash', op='sub', inputs=['cash', 'debt'], value=float(net)))
        amount = '十亿美元' if ticker == 'NVDA' else '百万美元'
        statement = ('历史模型的现金项为 {{cash}}，债务项为 {{debt}}，差额为 {{net_cash}}，'
                     f'单位均为{amount}。')
        refs = ['cash', 'debt', 'net_cash']
    record = dict(research_id=ticker, schema_version='0.4.2', author='archive-extractor',
                  company=issuer['company'], security_identity=issuer, research_type='quick-screen',
                  information_cutoff=CUTOFF, research_date=CUTOFF, sources=[source],
                  financial_facts=facts, calculated_metrics=metrics, assumptions=[],
                  claims=[dict(id='snapshot', kind='fact', statement=statement, refs=refs)],
                  investment_theses=[], counter_evidence=[], invalidation_conditions=[],
                  valuation_reference=None, risks=[risk], catalysts=[],
                  monitoring_requirements=[dict(metric=refs[0], next_review='2026-12-31')],
                  unresolved_questions=[question, '仅核对本地档案，仍需对照监管披露原文。'],
                  human_decisions=[], validation_status='DRAFT')
    doc = dict(source, status='verified', facts=facts, sha256=hashes[name],
               scope='Local archive only. No SEC verification or independent review.')
    save(ticker + '.json', record)
    save(ticker + '.evidence.json', dict(identity=issuer, documents={'archive': doc}))


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    if OUT.resolve() != OUT:
        raise ValueError('Snapshot output must be a local directory')
    hashes = {}
    for name, relative in FILES.items():
        data = (ROOT / relative).read_bytes()
        write(name, data)
        hashes[name] = sha256((OUT / name).read_bytes()).hexdigest()
        print(hashes[name], relative)
    save('manifest.json', {name: dict(path=path, sha256=hashes[name]) for name, path in FILES.items()})

    mu, ledger, nvda, mrna = [json.loads((OUT / name).read_bytes()) for name in
                              ('MU.original.json', 'MU.ledger.json', 'NVDA.original.json', 'MRNA.original.json')]
    eps = mu['claims'][0]
    src = mu['sources'][0]
    filing = ledger['filings'][0]
    if (mu['identity'] != ledger['identity'] or any(filing[k] != v for k, v in src.items())
            or eps['source_ids'] != [src['id']] or eps['period_end'] != src['period_end']
            or eps['scale'] != 1 or filing['metrics'][eps['metric']] !=
            {k: eps[k] for k in ('value', 'unit', 'scale', 'currency')}):
        raise ValueError('MU sample and historical ledger disagree')
    emit(mu['identity'], src['published_at'], src['period_end'],
         [('eps', eps['metric'], eps['value'], eps['unit'], '/claims/0/value')],
         '单季利润可能受存储周期影响。', mu['next_check'], hashes)

    ticker = nvda['company']
    issuer = identity(ticker, row('names.csv', ticker)['name'], nvda['currency'])
    fields = [(key, 'model_' + key, nvda['base'][key], nvda['units'].removesuffix('s'),
               '/base/' + key) for key in ('cash', 'debt')]
    emit(issuer, nvda['valuation_date'], nvda['valuation_date'], fields,
         '模型日期仅表示存档输入的时点，无法据此确定财报期末。',
         '核实证券类型、余额对应的财报期间及客户融资风险。', hashes)

    info = mrna['identity']
    issuer = identity(info['ticker'], info['company'], info['currency'])
    fields = []
    periods = set()
    for key in ('cash', 'debt'):
        source, = [s for s in mrna['sources'] if s['input'] == key]
        if source['value'] != mrna['history'][key]:
            raise ValueError(f'MRNA archive mismatch for {key}')
        periods.add(source['period'])
        fields.append((key, key, source['value'], mrna['model_input']['units'].removesuffix('s'),
                       '/history/' + key))
    period, = periods
    emit(issuer, info['valuation_date'], period, fields,
         '历史现金项包含投资，扣除面值债务后的余额无法直接衡量资金可支撑期限。',
         '核实证券类型、可变现投资和后续现金消耗。', hashes)


if __name__ == '__main__':
    main()
