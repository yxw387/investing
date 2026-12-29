"""Validate one dated run. Archive screened securities separately from analyst decisions."""
import argparse
import csv
from datetime import date
from pathlib import Path
from math import isfinite

ROOT = Path(__file__).resolve().parents[1]
CAPS = (25,20,15,15,10,10,5)
FIELDS = 'ticker company market industry discovery_date discovery_source business why_now market_expectation potential_mispricing evidence counterargument key_risks driver scores rationale priority confidence next_checkpoint research_status last_updated source_url'.split()

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def rows(path, sep=','):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f, delimiter=sep))

def normalize(t):
    if t.isdigit() and len(t)==4:
        return t+'.HK'
    if t.isdigit() and len(t)==6:
        return t+('.SS' if t.startswith('6') else '.SZ')
    return t

def validate(records, day):
    seen=set()
    for r in records:
        require(set(r)==set(FIELDS) and all(r.values()),'incomplete record')
        t=r['ticker']
        require(t not in seen and t==normalize(t),t)
        seen.add(t)
        require(date.fromisoformat(r['discovery_date'])<=date.fromisoformat(r['last_updated'])==day,t)
        require(r['research_status'] in 'NEW SCREENED WATCH DEEP_RESEARCH REJECTED ARCHIVED'.split(),t)
        scores=[int(x) for x in r['scores'].split('/')]
        require(len(scores)==7 and all(0<=v<=c for v,c in zip(scores,CAPS)) and sum(scores)==int(r['priority']),t)
        require(len(r['rationale'].split('；'))==7 and r['source_url'].startswith('https://'),t)
    return seen

def screen(path,day):
    result={}
    for r in rows(path):
        t=r['symbol']
        require(t not in result and t not in {'AAA','BBB','TRAP'} and t==normalize(t),t)
        require(r['currency']=={'CN':'CNY','US':'USD','HK':'HKD'}[r['market']],t)
        require(date.fromisoformat(r['date'])<=day and 0<float(r['price']) and isfinite(float(r['price'])),t)
        result[t]=r
    require(len({r['date'] for r in result.values()})==1,'mixed or absent close dates')
    ranks=sorted(int(r['alpha_rank']) for r in result.values() if r['alpha_rank'])
    require(ranks==list(range(1,len(ranks)+1)),'ranks')
    return result

def latest_records(day, root=ROOT):
    """Replay dated decisions in order, applying only the revised tickers."""
    batches = {}
    for folder in ('ideas','rejected'):
        for path in (root/folder).glob('????-??-??*.tsv'):
            stamp, _, rev = path.stem.partition('.')
            when = date.fromisoformat(stamp)
            if when > day:
                continue
            require(path.stem == stamp or (len(rev)==2 and rev.isdigit() and int(rev)>0), path)
            part = rows(path, '\t')
            require(all((r['research_status']=='REJECTED')==(folder=='rejected') for r in part),path)
            batches.setdefault((when, int(rev or 0)), []).extend(part)
    latest = {}
    for (when, _), records in sorted(batches.items()):
        validate(records, when)
        for r in records:
            latest[r['ticker']] = r
    return latest

def run():
    p=argparse.ArgumentParser()
    p.add_argument('day',type=date.fromisoformat)
    p.add_argument('screen',type=Path)
    p.add_argument('--previous',type=Path)
    p.add_argument('--save',action='store_true')
    args=p.parse_args()
    day=args.day
    require(day<=date.today(),'future run')
    universe=ROOT/'universe'
    past={normalize(r['ticker']) for r in rows(universe/'universe.csv')}
    batch={normalize(r['ticker']) for r in rows(universe/'screens.csv')}
    current=screen(args.screen,day)
    previous=screen(args.previous,day) if args.previous else {}
    if previous:
        require(next(iter(previous.values()))['date'] < next(iter(current.values()))['date'],'snapshot order')
    latest = latest_records(day)
    records = list(latest.values())
    covered = set(latest)
    for r in records:
        print(r['ticker'], r['research_status'], r['next_checkpoint'])
    require(all(t in covered for t,r in current.items() if r['alpha_rank']),'unreviewed ranked name')
    for r in records:
        t=r['ticker']
        if t in current:
            require(r['market']==current[t]['market'],t)
    print('history, batch, union, screen, combined',len(past),len(batch),len(past|batch),len(current),len(past|batch|set(current)|covered))
    output=[]
    for t,r in sorted(current.items()):
        old=previous.get(t,{})
        if r['alpha_rank'] or old.get('alpha_rank'):
            print(t,old.get('alpha_rank','?'),r['alpha_rank'])
        output.append([r[k] for k in 'date market currency symbol name industry price alpha_bucket alpha_rank source'.split()]+
                      [int(t in past),int(t in batch),old.get('alpha_rank','')])
    if args.save:
        with (universe/f'screen-{day}.csv').open('x',encoding='utf-8',newline='') as f:
            writer=csv.writer(f,lineterminator='\n')
            writer.writerow('date market currency symbol name industry price alpha_bucket alpha_rank source in_history in_batch previous_rank'.split())
            writer.writerows(output)

if __name__=='__main__':
    run()
