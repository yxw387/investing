"""Local only. No push transport or automatic adoption of hypotheses."""
import argparse
import fcntl
import json
import time
from collections import Counter
from datetime import date
from pathlib import Path
from research.watchlist.__main__ import save,public,embed
from .registry import ROOT,UNKNOWN,connect,dump,read,seed,now,fingerprint,inbox
from .ledger import current,effective,ingest,resolve
from .sources import scan

HOME=ROOT/'work/thesis'
WATCH=ROOT/'work/watchlist/state.json'
VALIDATION=ROOT/'work/validation'


def calendar(t,c,events):
    items=[dict(kind='event' if c['checkpoint']!=UNKNOWN else 'unknown',day=UNKNOWN,
                label=c['checkpoint'],source='watchlist')]
    if c['next_review']!=UNKNOWN:
        items.append(dict(kind='confirmed',day=c['next_review'],label='内部复核期限',source='watchlist'))
    if t=='QURE':
        items.append(dict(kind='confirmed',day='2027-05-01',label='PDUFA 目标，非审批结果',
                          source='research/universe/views.md#L9'))
    for e in events:
        if e.get('catalyst'):
            a=e['catalyst']
            if a['kind'] not in ('confirmed','estimated','event','unknown'):
                raise ValueError('Invalid event type')
            if a['kind'] in ('confirmed','estimated'):
                date.fromisoformat(a['day'])
            items.append(dict(a,source=e['evidence_id'],historical=e.get('historical',False)))
    return items


def snapshot(db,companies,prices,at):
    registry=current(db,at)
    active=effective(db,at)
    timeline=[json.loads(row[0]) for row in db.execute('SELECT data FROM evidence WHERE observed<=? ORDER BY observed DESC',(at,))]
    for e in timeline:
        if e['evidence_id'] not in active:
            e['ended']=next((rev['observed_at'] for rev in reversed(timeline) if rev.get('supersedes')==e['evidence_id']
                             and e['evidence_id'] not in effective(db,rev['observed_at'])),e['observed_at'])
    jobs={j['id']:j for j in (json.loads(r[0]) for r in db.execute('SELECT data FROM jobs'))}
    for p in prices:
        if p['status']=='PASS':
            continue
        if p['id'] in jobs:
            job=jobs[p['id']]
            job['price_status']=p['status']
            job['priority']=min(job['priority'],p['priority'])
            if job['status']=='PASS':
                job.update(fundamental_status='PASS',status=p['status'])
        else:
            jobs[p['id']]=dict(id=p['id'],ticker=p['ticker'],priority=p['priority'],status=p['status'],causes=['price'])
    view={}
    for t,c in companies.items():
        theses=[x for x in registry.values() if x['ticker']==t]
        events=sorted([e for e in active.values() if any(k in registry and registry[k]['ticker']==t
                      for k in e['related_theses'])],key=lambda e:e['publication_date'],reverse=True)
        for x in theses:
            for e in events:
                if e['issuer']==t and x['thesis_id'] in e['related_theses'] and e['verification_status']=='verified' and e['source_type'] in ('SEC','IR','FDA','TRIAL'):
                    if e['evidence_direction'] in ('weaken','challenge','invalidate'):
                        x['contradicting_evidence'].append(e['evidence_id'])
                    elif e['evidence_direction']=='support':
                        x['supporting_evidence'].append(e['evidence_id'])
        core=[x for x in theses if x['materiality']=='high' or x['ownership']=='USER' or x['review_history']]
        counts=Counter(x['current_status'] for x in core)
        schedule=calendar(t,c,events)
        for x in theses:
            for d in x.get('deadlines',[]):
                schedule.append(dict(kind='confirmed',day=d['next_review'],label='内部复核 '+d['metric'],source=x['thesis_id']))
        for a in schedule:
            if not a.get('historical') and a['kind'] in ('confirmed','estimated') and a['day']<=at[:10]:
                key=fingerprint(t,a['day'],a['source'])
                job=jobs.setdefault(key,dict(id=key,ticker=t,priority='P2',status='REVIEW_PENDING',causes=[]))
                if a not in job['causes']:
                    job['causes'].append(a)
                db.execute('INSERT OR REPLACE INTO jobs VALUES(?,?)',(key,dump(job)))
        pending=[j for j in jobs.values() if j['ticker']==t and j['status']!='PASS']
        view[t]=dict(health=dict(counts),count=len(core),priority=min((j['priority'] for j in pending),default='—'),
                     verified=max((x['last_verified_at'] for x in theses if x['last_verified_at']!=UNKNOWN),default=UNKNOWN),
                     theses=theses,events=events,schedule=schedule,
                     timeline=[e for e in timeline if any(k in registry and registry[k]['ticker']==t for k in e['related_theses'])],
                     focus=next((x['original_statement'] for x in core),c['checkpoint']))
    return dict(at=at,companies=view,jobs=jobs,ownership=Counter(x['ownership'] for x in registry.values()))


def attach(payload,view):
    for c in payload['companies']:
        m=view.get(c['ticker'])
        if m:
            # Only local screening dashboards receive this projection.
            c['monitor']=dict({k:v for k,v in m.items() if k!='timeline'},theses=[{k:x[k] for k in ('original_statement','ownership','source_research_id',
                'key_metrics','invalidation_conditions','valuation_dependencies','current_status','thesis_id','review_history',
                'contradicting_evidence')} for x in m['theses'] if x['materiality']=='high' or x['ownership']=='USER' or x['review_history']],
                events=[{k:e[k] for k in ('ended','publication_date','original_url','observed_at','factual_summary','reason',
                        'related_theses','historical','evidence_direction','verification_status','impact','alternative') if k in e}
                        for e in m.get('timeline',m['events'])])


def publish(db,out,result):
    out.mkdir(parents=True,exist_ok=True)
    view=result['companies']
    jobs=[j for j in result['jobs'].values() if j['status']!='PASS']
    save(out/'checks.json',dump([dict(r) for r in db.execute('SELECT * FROM checks ORDER BY at DESC')]))
    save(out/'snapshot.json',dump(result))
    save(out/'queue.json',dump(dict(research=jobs,decisions=inbox(VALIDATION)[1],
         notices=[dict(r) for r in db.execute('SELECT * FROM alerts ORDER BY at')])))
    report=['# 假设复核清单 · '+result['at'],'','仅供研究。历史证据不表示本轮有新披露。','',dump(result['ownership'])]
    for t,m in view.items():
        report+=['','## '+t+' · '+m['priority'],m['focus'] or UNKNOWN]
        for x in m['theses']:
            if x['materiality']=='high' or x['ownership']=='USER':
                report+=['- '+x['ownership']+' · '+x['current_status']+' · '+x['original_statement']+' · '+x['source_research_id']]
        for e in m['events']:
            report+=['- ['+e['publication_date']+']('+e['original_url']+') '+e['factual_summary']+' '+e.get('reason','')]
    save(out/'report.md','\n'.join(report)+'\n')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--home',type=Path,default=HOME)
    p.add_argument('--input',type=Path)
    p.add_argument('--historical',action='store_true')
    p.add_argument('--scan',nargs='+')
    p.add_argument('--since',type=date.fromisoformat)
    p.add_argument('--as-of',type=date.fromisoformat)
    p.add_argument('--resolve')
    p.add_argument('--cycles',type=int,default=1)
    p.add_argument('--interval',type=int,default=3600)
    p.add_argument('--site',type=Path,action='append',default=[])
    a=p.parse_args()
    if a.cycles<1 or a.interval<1 or (a.since and a.since.isoformat()>now()[:10]):
        p.error('Invalid date or interval')
    a.home.mkdir(parents=True,exist_ok=True)
    db=connect(a.home/'monitor.sqlite')
    if a.as_of:
        print(dump(dict(registry=current(db,str(a.as_of)),evidence=effective(db,str(a.as_of)))))
        return
    for cycle in range(a.cycles):
        if cycle:
            time.sleep(a.interval)
        with (a.home/'lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            state=read(WATCH) if WATCH.exists() else {}
            prices=list(state.get('tasks',{}).values())
            with db:
                companies=seed(db)
                if a.input:
                    for raw in read(a.input):
                        ingest(db,raw,prices,a.historical)
            if a.scan:
                tickers=[t for t,c in companies.items() if c['cik'].isdigit()]+['MRK'] if a.scan==['all'] else a.scan
                scan(db,companies,tickers,str(a.since) if a.since else None,prices=prices)
            with db:
                if a.resolve:
                    resolve(db,a.resolve,VALIDATION)
                result=snapshot(db,companies,prices,now())
            publish(db,a.home,result)
            for site in a.site:
                if not state.get('updated') or state.get('synced'):
                    p.error('Refresh watchlist first')
                payload=public(state)
                attach(payload,result['companies'])
                embed(site,payload)
            print(dump(dict(at=result['at'],companies=len(companies),ownership=result['ownership'],
                       pending=sum(j['status']!='PASS' for j in result['jobs'].values()),
                       checks=[dict(r) for r in db.execute('SELECT * FROM checks ORDER BY at DESC LIMIT 4')])),flush=True)
    db.close()


if __name__=='__main__':
    main()
