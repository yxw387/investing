"""Private, append-only portfolio storage. No broker connection."""
import csv
import os
import json
import sqlite3
from datetime import date
from pathlib import Path
from math import isfinite, isclose

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT.parent / 'Portfolio-private'


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    db.execute('PRAGMA recursive_triggers=ON')
    db.executescript(Path(__file__).with_name('schema.sql').read_text())
    for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        if not table.isidentifier():
            raise ValueError(table)
        for op in ('UPDATE', 'DELETE'):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS protect_{table}_{op}
              BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'append a revision'); END""")
    return db


def weights(db, snapshot):
    rows = db.execute('SELECT * FROM marks WHERE snapshot=?', (snapshot,)).fetchall()
    count = db.execute('SELECT count(*) FROM positions WHERE snapshot=?', (snapshot,)).fetchone()[0]
    if not rows or len(rows) != count:
        raise ValueError('incomplete snapshot or unsupported instruments')
    for r in rows:
        if (not r['base'] or r['base_value'] is None or not isfinite(r['base_value'])
                or r['quantity'] < 0 or r['price'] <= 0
                or (r['kind']=='cash' and r['price'] != 1)
                or r['price_date'] != r['asof']
                or (r['currency']==r['base'] and r['fx'] not in (None,1))):
            raise ValueError('check price, cash, leverage and FX dates/direction')
    total = sum(r['base_value'] for r in rows)
    if total <= 0:
        raise ValueError('invalid NAV')
    result = [dict(r, weight=r['base_value']/total) for r in rows]
    if not isclose(sum(r['weight'] for r in result),1):
        raise ValueError('weights')
    return result


def read(path, sep=','):
    with path.open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f, delimiter=sep))


def ranking(day):
    research = ROOT/'research'
    ideas = read(research/'ideas'/f'{day}.tsv','\t')
    prices = {r['symbol']:r for r in read(research/'universe'/f'screen-{day}.csv')}
    universe = {r['ticker']:r for r in read(research/'universe/universe.csv')}
    for item in sorted(ideas, key=lambda x:-int(x['priority'])):
        t = item['ticker']
        p = prices.get(t,{})
        u = universe.get(t,{})
        row = {k:item[k] for k in ('ticker','company','market','research_status','priority',
               'confidence','market_expectation','driver','key_risks','counterargument','next_checkpoint')}
        row.update(price=p.get('price'),currency=p.get('currency'),price_date=p.get('date'),
                   price_source=p.get('source'),model=None)
        if day=='2026-12-29' and t in ('TCOM','YMM') and u['last_model_date']==day:
            row.update(price=u['price_2026_12_28'],currency='USD',price_date='2026-12-28',
                       price_source='research/universe/universe.csv',model=u['ai_or_machine_view'])
        for k in ('return_3y','return_5y','bear_loss','overlap','switch_cost','allocation_rank'):
            row[k]=None
        yield row


def export(day, path):
    date.fromisoformat(day)
    rows=list(ranking(day))
    with path.open('x', encoding='utf-8', newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
        for t in ('CASH','RISK_FREE','PASSIVE_TOTAL_RETURN'):
            writer.writerow(dict(ticker=t))


def sync(db):
    base=ROOT/'research'
    with db:
        for path,category in [(base/'universe/universe.csv','research'),
                              (base/'coverage/watchlist.txt','watchlist'),
                              *((p,'candidate') for p in sorted((base/'ideas').glob('????-??-??.tsv')))]:
            if path.suffix=='.txt':
                items=[dict(ticker=t.strip()) for t in path.read_text().splitlines()
                       if t.strip() and not t.startswith('#')]
            else:
                items=read(path,'\t' if path.suffix=='.tsv' else ',')
            import hashlib
            source=str(path.relative_to(ROOT))+'@'+hashlib.sha256(path.read_bytes()).hexdigest()
            db.executemany("""INSERT INTO research_history VALUES(?,?,?,?)
                ON CONFLICT(source,category,symbol) DO NOTHING""",
                [(source,category,r['ticker'],json.dumps(r,ensure_ascii=False)) for r in items])
    for row in db.execute('SELECT category,count(distinct symbol) FROM research_history GROUP BY category'):
        print(*row)


if __name__=='__main__':
    os.umask(0o077)
    PRIVATE.mkdir(mode=0o700,exist_ok=True)
    db=connect(PRIVATE/'portfolio.sqlite')
    sync(db)
    print('integrity', db.execute('PRAGMA integrity_check').fetchone()[0])
    print('verified snapshots', db.execute('SELECT count(*) FROM snapshots WHERE verified_complete=1').fetchone()[0])
    print('foreign key exceptions',len(db.execute('PRAGMA foreign_key_check').fetchall()))
