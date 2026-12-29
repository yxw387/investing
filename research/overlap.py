"""Build a local Whale's Tail snapshot and join screen.csv offline."""
import argparse
import csv
import json
import re
from collections import defaultdict, Counter
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def collect(folder, period, identifiers=None):
    extra = identifiers['rows'] if identifiers else {}
    reverse = {ticker: code for code, ticker in extra.items()}
    conflicts = set()
    recovered = Counter()
    end = date.fromisoformat(period)
    if (end.month, end.day) not in ((3,31),(6,30),(9,30),(12,31)):
        raise ValueError("Expected calendar quarter end")
    prior = (end.replace(month=end.month-2, day=1)-timedelta(days=1)).isoformat()
    groups = defaultdict(lambda: defaultdict(lambda: [0,0]))
    funds, seen, skipped, missing = [], set(), [], 0
    for f in read(folder/'manifest.json')['funds']:
        key = f['id']
        if not re.fullmatch(r'[A-Za-z0-9_-]+', key):
            raise ValueError("Bad fund ID")
        if f['current']['period'] != period:
            skipped.append([f['name'], '报告期不同'])
            continue
        d = read(folder/(key+'.json'))
        cur = d['current']
        if any(d[k] != f[k] for k in ('id','cik')) or any(
                cur[k] != f['current'][k] for k in ('period','accession','filed')):
            raise ValueError('Manifest mismatch: '+key)
        if not (d.get('comparable') and d.get('valueVerified') and d.get('previousValueVerified')
                and d['previous']['period'] == prior):
            skipped.append([f['name'], '缺少相邻两季核验'])
            continue
        if d['cik'] in seen or date.fromisoformat(cur['filed']) < end:
            raise ValueError('Duplicate manager or invalid date: '+key)
        seen.add(d['cik'])
        idx = len(funds)
        funds.append([f['name'], cur['filed'], cur['source']])
        keys = set()
        for r in d['changes']:
            if r['type'] != 'Holding' or r['unit'] != 'SH':
                continue
            if r['key'] in keys:
                raise ValueError('Duplicate position: '+key)
            keys.add(r['key'])
            code = r.get('cusip')
            ticker = (r.get('ticker') or '').strip().upper().replace('.', '-')
            if not ticker or r.get('symbolStatus') != 'matched' or not code:
                if code not in extra or (ticker and ticker != extra[code]):
                    missing += 1
                    if code in extra:
                        conflicts.update([ticker, extra[code]])
                    continue
                ticker = extra[code]
                recovered[ticker] += 1
            if extra.get(code, ticker) != ticker or reverse.get(ticker, code) != code:
                conflicts.update([ticker, extra.get(code, ticker)])
            pair = groups[(ticker,code)][idx]
            for i,k in enumerate(('previousQuantity','quantity')):
                if type(r[k]) not in (int,float) or not 0 <= r[k] < 1e16:
                    raise ValueError('Invalid quantity: '+key)
                pair[i] += r[k]
    if not funds or not groups:
        raise ValueError("No comparable data")
    counts = Counter(t for t,c in groups)
    aliases = defaultdict(set)
    for ticker, code in groups:
        aliases[code].add(ticker)
    for names in aliases.values():
        if len(names) > 1:
            conflicts.update(names)
    conflicts.update(t for t in counts if counts[t] > 1)
    rows = {}
    for (ticker,cusip), positions in sorted(groups.items()):
        if ticker in conflicts:
            continue
        items = [[i,old,new] for i,(old,new) in positions.items() if old or new]
        if items:
            rows[ticker] = [cusip,items]
    return dict(period=period,prior=prior,funds=funds,skipped=skipped,missing=missing,
                ambiguous=sorted(conflicts), rows=rows, manager_ciks=sorted(seen),
                mapping=dict(source=identifiers['source'], as_of=identifiers['as_of'],
                             recovered_positions=sum(recovered[t] for t in rows))
                if identifiers else None)


def cross(data, screen):
    latest = max(f[1] for f in data['funds'])
    reader = csv.DictReader(screen)
    required = {'symbol', 'date', 'market', 'alpha_rank', 'alpha_bucket'}
    if not required.issubset(reader.fieldnames or []):
        raise ValueError('Use outputs/screen.csv')
    seen, dates, results = set(), set(), []
    for row in reader:
        if row['market'] != 'US':
            continue
        symbol = row['symbol'].strip().upper().replace('.', '-')
        rank = row['alpha_rank'].strip()
        if not symbol or symbol in seen or (rank and not re.fullmatch('[1-9][0-9]*',rank)):
            raise ValueError('Invalid or duplicate symbol/rank')
        seen.add(symbol)
        dates.add(date.fromisoformat(row['date']))
        if symbol not in data['rows']:
            continue
        cusip, entries = data['rows'][symbol]
        added = sum(a == 0 and b > 0 for _,a,b in entries)
        up = sum(b > a > 0 for _,a,b in entries)
        results.append(dict(symbol=symbol, cusip=cusip, new=added, increased=up,
                            reduced=sum(a > b > 0 for _,a,b in entries),
                            exited=sum(a > 0 and b == 0 for _,a,b in entries),
                            holders=sum(b > 0 for _,a,b in entries),
                            rank=int(rank) if rank else None, bucket=row['alpha_bucket'],
                            both=bool(rank) and added+up >= 2))
    if len(dates)!=1 or min(dates)<date.fromisoformat(latest):
        raise ValueError('Expect one US date on or after latest filing')
    if data.get('mapping'):
        age = min(dates) - date.fromisoformat(data['mapping']['as_of'])
        if not 0 <= age.days <= 10:
            raise ValueError('Stale or future SPY holdings relative to screen')
    results.sort(key=lambda r:(not r['both'], -r['new']-r['increased'],r['symbol']))
    return dict(date=min(dates).isoformat(), period=data['period'], universe=len(seen),
                unmatched=len(seen)-len(results), excluded=data['skipped'],
                missing_positions=data['missing'], ambiguous=data['ambiguous'], mapping=data.get('mapping'), results=results)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path)
    p.add_argument('--period', required=True)
    p.add_argument('--screen',type=Path,default=HERE.parent/'outputs/screen.csv')
    p.add_argument('--spy', type=Path, help='State Street daily SPY holdings XLSX')
    args = p.parse_args()
    identifiers = None
    if args.spy:
        if __package__:
            from .identifiers import load_spy
        else:
            from identifiers import load_spy
        identifiers = load_spy(args.spy)
    data = collect(args.folder,args.period,identifiers)
    with args.screen.open(encoding='utf-8-sig',newline='') as f:
        report = cross(data,f)
    out = HERE.parent/'work/research/overlap.json'
    out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        path = Path(tmp)/out.name
        path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
        path.replace(out)
    print(len(report['results']), 'matches;', report['unmatched'], 'unmatched;',out)
