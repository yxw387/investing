"""Local single-writer journal and scanner projection."""
import argparse
import fcntl
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from research.validation.record import fingerprint
from research.validation.inbox import digest as submission_digest
from .catalog import catalog, listing, read, ROOT, UNKNOWN, POLICY, inbox, share_class
from .engine import update, notification, days
from .filings import start, reprice
from .quotes import session, fetch


def save(path,text):
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False,encoding='utf-8') as tmp:
        tmp.write(text)
    os.replace(tmp.name,path)


def dump(item):
    return json.dumps(item,ensure_ascii=False,allow_nan=False,indent=2)


def embed(path,payload):
    html=path.read_text()
    start,end='<!--valuation-watch:start-->','<!--valuation-watch:end-->'
    if not all(x in html for x in ['id="markets"','<main','<header']):
        raise ValueError('Expected existing screening dashboard')
    if start in html:
        prefix,rest=html.split(start,1)
        html=prefix+rest.split(end,1)[1]
    script=(ROOT/'outputs/watchpanel.js').read_text()
    block=start+'<script>('+script+')('+dump(payload).replace('<','\\u003c')+')</script>'+end
    pos=html.rfind('</body>')
    if pos<0:
        pos=html.rfind('</html>')
    if pos<0:
        pos=len(html)
    save(path,html[:pos]+block+html[pos:])


def bind_trigger(task,record,report,submission):
    """A matching ticker alone is insufficient to close a specific price event."""
    prior=[s for s in record['sources'] if s.get('locator')=='attachment:prior.json']
    if len(prior)!=1 or 'old'!=prior[0]['id']:
        raise ValueError('Missing prior model evidence')
    expected=report['attempts'][-1]['originals'].get('old')
    from hashlib import sha256
    # The archived source directory may be outside the checkout. Read only
    # the fixed local submission name, never a path supplied by a report.
    path=submission/'prior.json'
    if path.is_symlink() or submission.is_symlink() or not path.is_file():
        raise ValueError('Original model attachment unavailable')
    raw=path.read_bytes()
    if not expected or sha256(raw).hexdigest()!=expected or fingerprint(json.loads(raw))!=task['model']:
        raise ValueError('Trigger model digest mismatch')
    identity=record['security_identity']
    issuer=task.get('issuer',{})
    if issuer.get('cik') not in (None,UNKNOWN) and str(identity['cik']).zfill(10)!=str(issuer['cik']).zfill(10):
        raise ValueError('Trigger issuer mismatch')
    if issuer.get('security') not in (None,UNKNOWN) and share_class(identity['security'])!=share_class(issuer['security']):
        raise ValueError('Trigger security mismatch')
    q=task['quote']
    if identity['ticker']!=task['ticker'] or identity['currency']!=q['currency']:
        raise ValueError('Trigger listing mismatch')
    if not any(f['metric']=='close_price' and f['period']==q['date'] and f['currency']==q['currency']
               and f['unit']=='per_share' and f['raw_value']==q['price'] for f in record['financial_facts']):
        raise ValueError('Missing original trigger close')


def review_result(task,folder,extra=()):
    """Consume only validator-indexed production packages linked to this trigger."""
    index=read(folder/'inbox.json')
    key='watch-'+task['id']
    entry=index['packages'][key]
    submission=folder.parent/'inbox'/key
    if submission.is_symlink() or submission_digest(submission)!=entry['stamp']:
        raise ValueError('Submission changed. Revalidate before resolving.')
    out=Path(entry['output'])
    record=read(out/'original.json')
    result=read(out/'report.json')
    if (result['environment']!='research' or result['research_id']!=key or result['digest']!=entry['digest']
            or result['decision']!=entry['decision'] or record['security_identity']['ticker']!=task['ticker']
            or record['information_cutoff']<task['day']):
        raise ValueError('Research task mismatch')
    if result['decision']=='PASS':
        accepted,_=inbox(folder)
        archive=read(Path(entry['archive'])/'research.json')
        if (archive['research_id']!=key or archive['security_identity']!=record['security_identity']
                or result['profile'] not in {1:['quick-screen','thesis-review','deep-research'],
                                            2:['thesis-review','deep-research'],3:['deep-research']}[task['level']]
                or (task['level']==3 and (not archive['valuation_reference'] or
                    archive['valuation_reference']==task['model'] or archive['valuation_reference'] not in accepted))):
            raise ValueError('Review depth or revised model missing')
        current=catalog(extra,validation=folder)[0][task['ticker']]['versions']
        prior=next((v for v in current if v['id']==task['model']),None)
        if not prior:
            raise ValueError('Missing trigger model')
        task.setdefault('issuer',{k:prior[k] for k in ('cik','security','exchange')})
        bind_trigger(task,archive,result,submission)
        if task['level']==3:
            if (current[-1]['id']!=archive['valuation_reference'] or current[-1]['failures']
                    or current[-1]['date']<task['day'] or task['model'] not in {v['id'] for v in current}):
                raise ValueError('Missing model history')
        task.pop('validation_issues',None)
        task.update(status='PASS',review=key,review_digest=entry['digest'],decisions=[],
                    reviewed_at=archive['research_date'],monitor=read(Path(entry['archive'])/'theses.json')['theses'],
                    follow_up=archive['monitoring_requirements'],unresolved=archive['unresolved_questions'],
                    checks=task['checks']+['独立复核与验收通过'],evidence=task['evidence']+[entry['digest']])
    else:
        task.update(status=entry['decision'],review=key,decisions=read(out/'decisions.json'),
                    validation_issues=[x['id'] for x in result['unresolved']])


def requested(c,policy):
    return policy['overrides'].get(c['ticker'],{}).get('conversion') or listing(c)


def refresh(state,companies,quotes,policy,now,live=False):
    tasks=state.setdefault('tasks',{})
    old=set(tasks)
    notices=[]
    for t,c in companies.items():
        v=listing(c)
        if v['market']==UNKNOWN:
            if c['versions']:
                c.update(status='REVALUATION REQUIRED',reason=v['failures'])
            c.update(quote=None,lines=[],metrics={},series={},trigger='标识待核',zone=UNKNOWN)
            continue
        day=session(v['market'],now)
        update(c,quotes.get(requested(c,policy)['symbol'],{}),day,state,policy,now.date().isoformat())
        health=state.setdefault('health',{}).setdefault(t,{})
        if not c['quote']:
            since=health.setdefault('missing',day)
            if days(day,since)>=4 and not health.get('alert'):
                notices.append(t+' 收盘行情自 '+since+' 不可用，已暂停价格触发')
                health['alert']=True
        else:
            health.pop('missing',None)
            health.pop('alert',None)
        if c['status']=='REVALUATION REQUIRED':
            reason=fingerprint(v['id'],c['reason'])
            if health.get('reason')!=reason and (health.get('valid') or policy['overrides'].get(t,{}).get('invalidated')):
                notices.append(t+' 原估值失效，请重新估值 · '+str(c['reason']))
            health.update(valid=False,reason=reason)
        else:
            health.update(valid=True)
    created=[x for k,x in tasks.items() if k not in old]
    for task in created:
        reprice(task)
    if live:
        for task in tasks.values():
            if task['status']=='RESEARCH_PENDING' and task.get('filing_status')!='INDEX_ONLY':
                model=next((v for v in companies.get(task['ticker'],{}).get('versions',[])
                            if v['id']==task['model']),None)
                if model and task.get('attempt')!=now.date().isoformat():
                    start(task,model)
                    task['attempt']=now.date().isoformat()
    notices.extend(map(notification,created))
    state.update(companies=companies,updated=now.isoformat(),created=[x['id'] for x in created])
    return notices


def public(state):
    companies=[]
    for t,c in state.get('companies',{}).items():
        recent=[{k:task[k] for k in ('day','priority','level','status','action','hits','id','model')}
                for task in state.get('tasks',{}).values() if task['ticker']==t]
        row=dict(c,tasks=recent)
        completed=[task for task in state.get('tasks',{}).values() if task['ticker']==t
                   and task['status']=='PASS' and task.get('monitor')]
        if completed:
            review=max(completed,key=lambda x:(x['reviewed_at'],x['day']))
            row.update(last_review=review['review'],reviewed_at=review['reviewed_at'],
                       review_trigger=review['monitor'][0]['next_review_trigger'],
                       follow_up=review['follow_up'])
        companies.append(row)
    return dict(companies=companies,updated=state.get('updated'),decisions=len(state.get('decisions',[])))


def main():
    p=argparse.ArgumentParser()
    group=p.add_mutually_exclusive_group(required=True)
    for option in ('sync','refresh','status','triggers'):
        group.add_argument('--'+option,action='store_true')
    group.add_argument('--history')
    group.add_argument('--resolve')
    p.add_argument('--site',type=Path,action='append',default=[])
    p.add_argument('--archive',type=Path,action='append',default=[])
    p.add_argument('--validation',type=Path,default=ROOT/'work/validation')
    p.add_argument('--state-dir',type=Path,default=ROOT/'work/watchlist')
    p.add_argument('--offline',action='store_true')
    args=p.parse_args()
    folder=args.state_dir
    folder.mkdir(parents=True,exist_ok=True)
    with (folder/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        path=folder/'state.json'
        state=read(path) if path.exists() else {}
        notices=[]
        if args.refresh or args.sync:
            extra=sorted(set(state.get('archives',[]))|{str(a.resolve()) for a in args.archive})
            companies,decisions=catalog(list(map(Path,extra)),args.validation)
            policy=POLICY
            if (folder/'overrides.json').exists():
                policy=dict(POLICY,overrides={**POLICY['overrides'],**read(folder/'overrides.json')})
            state.update(archives=extra,decisions=decisions)
            if args.refresh:
                ids=[requested(c,policy) for c in companies.values()]
                quotes=fetch([(v['symbol'],v['market'],v['currency']) for v in ids if v['market']!=UNKNOWN],
                             ROOT,folder/'cache',args.offline)
                state['synced']=False
                notices=refresh(state,companies,quotes,policy,datetime.now(timezone.utc),not args.offline)
            else:
                state.update(catalog=companies,synced=True)
        if args.resolve:
            task=state['tasks'][args.resolve]
            previous=task['status']
            if task['status']!='PASS':
                review_result(task,args.validation,list(map(Path,state.get("archives",[]))))
                state['decisions']=inbox(args.validation)[1]
                if previous!=task['status'] and task['status'] in ('PASS','HUMAN REVIEW'):
                    notices.append(notification(task))
        if args.resolve or args.sync or args.refresh:
            if notices:
                state.setdefault('log',[]).append(dict(time=datetime.now(timezone.utc).isoformat(),messages=notices))
            state.setdefault('undelivered',[]).extend(notices)
            save(path,dump(state))
        payload=public(state)
        if args.site and (state.get('synced') or not payload['updated']):
            p.error('--refresh required before deployment')
        monitor=ROOT/'work/thesis/snapshot.json'
        if args.site and folder==ROOT/'work/watchlist' and monitor.exists():
            from research.thesis.__main__ import attach
            attach(payload,read(monitor)['companies'])
        for site in args.site:
            embed(site,payload)
        if args.resolve or args.refresh:
            notices=state.pop('undelivered',[])
            save(path,dump(state))
        records=state.get('catalog',{}) if state.get('synced') else state.get('companies',{})
        if args.history:
            print(dump(records[args.history.upper()]))
        elif args.triggers:
            print(dump(state.get('tasks',{})))
        else:
            print(dump(dict(companies=len(records),formal=sum(bool(c['versions']) for c in records.values()),
                versions=sum(len(c['versions']) for c in records.values()),quotes=sum(bool(c.get('quote')) for c in records.values()),
                updated=payload['updated'],pending=[k for k,t in state.get('tasks',{}).items() if t['status']!='PASS'],
                decisions=len(state.get('decisions',[])),notifications=notices)))


if __name__=='__main__':
    main()
