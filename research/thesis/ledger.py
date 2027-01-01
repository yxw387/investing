"""Append-only evidence, dated assessments and a local research queue."""
import json
import re
from .metrics import compare
from datetime import date
from urllib.parse import urlparse
from .registry import EDGES, UNKNOWN, dump, fingerprint, now, read, inbox

STATES={'PROPOSED','SUPPORTED','UNCHANGED','WEAKENED','CHALLENGED','INVALIDATED','UNKNOWN','REVIEW_PENDING','ARCHIVED'}
PROTECTED={'planned_capacity','delay','guidance','single_quarter'}


def current(db,at=None):
    at=at or now()
    if len(at)==10:
        at+='T23:59:59.999999+00:00'
    result={}
    for row in db.execute('SELECT * FROM registry WHERE available<=? ORDER BY version',(at[:10],)):
        result[row['id']]=json.loads(row['data'])
    for r in db.execute('SELECT * FROM history WHERE at<=? ORDER BY at,seq',(at,)):
        x=result.get(r['tid'])
        if x and x['thesis_version']==r['version']:
            x['current_status']=r['status']
            x['review_history'].append(json.loads(r['data']))
            if r['status'] not in ('UNKNOWN','REVIEW_PENDING'):
                x['last_verified_at']=r['at']
    return result


def effective(db,at):
    if len(at)==10:
        at+='T23:59:59.999999+00:00'
    active={}
    for row in db.execute('SELECT data FROM evidence WHERE observed<=? ORDER BY observed,rowid',(at,)):
        e=json.loads(row[0])
        if e['publication_date']>at[:10]:
            continue
        parent=e.get('supersedes')
        if parent and parent in active:
            for field in e.get('replaces',[]):
                active[parent]['fields'].pop(field,None)
            if e.get('withdrawn') or not active[parent]['fields']:
                active.pop(parent)
        if not e.get('withdrawn'):
            active[e['evidence_id']]=e
    return active


def assess(e):
    if e.get('verification_status')=='unavailable':
        return 'UNKNOWN','P3'
    if e.get('source_type') not in ('SEC','IR','FDA','EXCHANGE','TRIAL','REGULATOR'):
        return 'REVIEW_PENDING','P2'
    if e.get('kind') in PROTECTED:
        return 'REVIEW_PENDING','P2'
    if e.get('kind') in ('clinical_failure','solvency','major_dilution','hard_stop'):
        return 'CHALLENGED','P0'
    if e.get('verification_status')!='verified':
        return 'REVIEW_PENDING','P2' if e.get('materiality')=='high' else 'P3'
    if e.get('direction')=='weaken' and e.get('materiality')=='high':
        return 'WEAKENED','P1'
    return {'support':('SUPPORTED','P3'),'neutral':('UNCHANGED','P3'),
            'weaken':('WEAKENED','P2'),'challenge':('CHALLENGED','P1'),
            'invalidate':('CHALLENGED','P0')}.get(e.get('direction'),('REVIEW_PENDING','P2'))


def transition(db,x,e,status,reason,review=None):
    if status not in STATES:
        raise ValueError(status)
    log=dict(before=x['current_status'],after=status,evidence=e['evidence_id'],reason=reason,
             at=now(),impact=e.get('impact',UNKNOWN),parameters=x['valuation_dependencies'],review=review)
    db.execute('INSERT OR IGNORE INTO history(tid,version,eid,at,status,data) VALUES(?,?,?,?,?,?)',
               (x['thesis_id'],x['thesis_version'],e['evidence_id'],log['at'],status,dump(log)))


HOSTS={'IR':{'MRK':'www.merck.com','UBER':'investor.uber.com','MU':'investors.micron.com',
             'MRNA':'investors.modernatx.com','NVDA':'investor.nvidia.com'},
       'FDA':{'FDA':'www.fda.gov'},'TRIAL':{'ClinicalTrials.gov':'clinicaltrials.gov'}}


def validate_source(db,e):
    url=urlparse(e['original_url'])
    issuer=e['issuer']
    if url.scheme!='https' or not url.hostname or url.username or '..' in url.path:
        raise ValueError('Invalid URL')
    identity=db.execute('SELECT cik,name FROM identities WHERE ticker=?',(issuer,)).fetchone()
    typ=e.get('source_type')
    if typ=='SEC':
        m=re.fullmatch(r'/Archives/edgar/data/(\d+)/(\d{18})/[^/]+',url.path)
        if (url.hostname!='www.sec.gov' or not m or not identity or int(identity[0])!=int(m[1])
                or e.get('accession_number',m[2]).replace('-','')!=m[2]):
            raise ValueError('Unbound SEC filing')
        e.setdefault('accession_number',m[2][:10]+'-'+m[2][10:12]+'-'+m[2][12:])
    elif typ in HOSTS or typ in ('EXCHANGE','REGULATOR'):
        if HOSTS.get(typ,{}).get(issuer)!=url.hostname:
            raise ValueError('Register official issuer host first')
    if e.get('verification_status')=='verified' and not all(e.get(k) and e[k]!=UNKNOWN for k in ('source_location','factual_summary')):
        raise ValueError('Missing original excerpt')
    return identity[1] if identity else issuer


def ingest(db,raw,prices=(),historical=False):
    e=dict(raw)
    issuer=e['issuer']
    today=now()
    pub=date.fromisoformat(e['publication_date'])
    name=validate_source(db,e)
    if pub.isoformat()!=e['publication_date'] or pub>date.fromisoformat(today[:10]):
        raise ValueError('Invalid publication or URL')
    event=e.get('event_id') or e.get('accession_number') or e['original_url']
    if not isinstance(event,str) or not event.strip():
        raise ValueError('Missing canonical event')
    version=str(e.get('document_version','1'))
    key=fingerprint(issuer,event,version)
    prior=db.execute('SELECT data FROM evidence WHERE id=?',(key,)).fetchone()
    if prior:
        previous=json.loads(prior[0])
        if previous['verification_status']!='verified' and e.get('verification_status')=='verified':
            version+='-verified'
            key=fingerprint(issuer,event,version)
            if db.execute('SELECT 1 FROM evidence WHERE id=?',(key,)).fetchone():
                return []
        elif previous.get('direction')!=e.get('direction') and e.get('verification_status')=='verified':
            raise ValueError('Conflicting event, supply an explicit revision')
        else:
            return []
    data=current(db)
    default=next(([issuer+'.'+k] for k in ('core0','question','model') if issuer+'.'+k in data),[])
    targets=e.get('related_theses') or default
    if issuer=='Delivery Hero' and 'UBER.core4' in data:
        targets=['UBER.core4']
    targets=list(dict.fromkeys(targets+[a+'.core0' for a,b,_,_ in EDGES if b==issuer and issuer!="Delivery Hero" and a+'.core0' in data]))
    for tid in targets:
        if tid not in data or (issuer!=data[tid]['ticker'] and not any(
                a==data[tid]['ticker'] and b==issuer for a,b,_,_ in EDGES)):
            raise ValueError('Unmapped issuer or thesis')
    if not targets:
        raise ValueError('No registered issuer or dependency')
    parent=e.get('supersedes')
    if e.get('withdrawn') and not parent:
        raise ValueError('Missing parent')
    if parent:
        old=effective(db,today).get(parent)
        if (e.get('verification_status')!='verified' or e.get('source_type') not in ('SEC',*HOSTS)
                or not old or not set(old['related_theses'])<=set(targets)
                or (not e.get('withdrawn') and (not e.get('replaces')
                    or not set(e['replaces'])<=old['fields'].keys() & e.get('fields',{}).keys()))):
            raise ValueError('Unverified revision')
        if not old or old['issuer']!=issuer or old['publication_date']>pub.isoformat():
            raise ValueError('Invalid revision')
    if 'series' in e:
        rows=e['series']
        if any(r['issuer']!=issuer or date.fromisoformat(r['published'])>pub for r in rows):
            raise ValueError('Unavailable metric')
        e['comparison']=compare(rows,e['metric'],e.get('baseline'),e.get('limit'))
        if not e['comparison']:
            e.update(verification_status='unavailable',direction=UNKNOWN)
        elif e['comparison']['warning'] and e.get('kind') not in PROTECTED|{'clinical_failure','hard_stop','major_dilution','solvency'} and e.get('direction') not in ('challenge','invalidate'):
            e.update(direction='weaken',kind='threshold',reason='可比指标低于预设下限')
    e.update(historical=historical,evidence_id=key,observed_at=today,document_version=version,related_theses=targets,
             evidence_direction=e.get('direction',UNKNOWN),supersedes=parent)
    for k in ('accession_number','source_type','reporting_period','source_location','factual_summary',
              'evidence_strength','materiality','verification_status'):
        e.setdefault(k,UNKNOWN)
    e.setdefault('fields',{})
    if not isinstance(e['fields'],dict):
        raise ValueError('Invalid fields')
    db.execute('INSERT INTO evidence VALUES(?,?,?,?)',(key,event,today,dump(e)))
    if historical:
        return targets
    candidate,priority=assess(e)
    if parent and e.get('withdrawn'):
        candidate,priority='UNKNOWN','P2'
    for tid in targets:
        x=data[tid]
        if x['current_status']=='ARCHIVED':
            continue
        if priority=='P3' and candidate=='REVIEW_PENDING':
            continue
        status='UNKNOWN' if candidate=='UNKNOWN' else 'REVIEW_PENDING'
        transition(db,x,e,status,e.get('reason','需核对原件'),e.get('reviewer'))
        t=x['ticker']
        name_row=db.execute('SELECT name FROM identities WHERE ticker=?',(t,)).fetchone()
        name=name_row[0] if name_row else t
        price=next((p for p in prices if p['ticker']==t and p['status']!='PASS' and
                    p['id']==e.get('price_task')),None)
        jid=price['id'] if price else fingerprint(t,issuer,event)
        row=db.execute('SELECT data FROM jobs WHERE id=?',(jid,)).fetchone()
        j=json.loads(row[0]) if row else dict(id=jid,ticker=t,causes=[],priority='P3',status='REVIEW_PENDING')
        j['status']='REVIEW_PENDING'
        j['priority']=min(j['priority'],priority,price['priority'] if price else 'P3')
        if price and 'price' not in j['causes']:
            j['causes'].append('price')
        if e['verification_status']=='verified':
            j['causes']=[a for a in j['causes'] if a=='price' or a['thesis']!=tid or
                         a['candidate']!='REVIEW_PENDING' or a['evidence']==key]
        j['causes'].append(dict(thesis=tid,version=x['thesis_version'],evidence=key,candidate=candidate))
        db.execute('INSERT OR REPLACE INTO jobs VALUES(?,?)',(jid,dump(j)))
        if priority in ('P0','P1'):
            msg=f"{name} {t} · {priority} 待核实 · {pub}｜{x['original_statement']}｜{e['factual_summary']} {e['original_url']}｜{candidate} {e.get('reason',UNKNOWN)}｜参数 {x['valuation_dependencies']}｜已建复核任务，暂无投资者决策"
            db.execute('INSERT OR IGNORE INTO alerts VALUES(?,?,?)',(fingerprint(jid,priority),today,msg))
    return targets


def resolve(db,jid,folder):
    """Only a current, independently validated structured package can change conviction."""
    from research.validation.inbox import digest
    j=json.loads(db.execute('SELECT data FROM jobs WHERE id=?',(jid,)).fetchone()[0])
    key='thesis-'+jid
    entry=read(folder/'inbox.json')['packages'][key]
    if (folder.parent/'inbox'/key).is_symlink() or entry['decision']!='PASS' or digest(folder.parent/'inbox'/key)!=entry['stamp']:
        raise ValueError('Independent review required')
    inbox(folder)
    if j['status']=='PASS':
        return
    r=read(folder/'inbox.json')['packages'][key]
    from pathlib import Path
    archive=read(Path(r['archive'])/'research.json')
    issuer=db.execute('SELECT cik FROM identities WHERE ticker=?',(j['ticker'],)).fetchone()
    if issuer and issuer[0]!=UNKNOWN and str(archive['security_identity']['cik']).zfill(10)!=issuer[0]:
        raise ValueError('Wrong issuer')
    if archive['research_id']!=key or archive['security_identity']['ticker']!=j['ticker'] or archive['research_type'] not in (
            ['deep-research'] if j['priority']=='P0' else ['deep-research','thesis-review']):
        raise ValueError('Wrong assignment')
    live=effective(db,now())
    data=current(db)
    for cause in j['causes']:
        if cause=='price':
            continue
        if 'day' in cause:
            if archive['information_cutoff']<cause['day'] or archive.get('reviewed_events',[]).count(cause)!=1:
                raise ValueError('Event not reviewed')
            continue
        x=data[cause['thesis']]
        e=live[cause['evidence']]
        if x['current_status']=='ARCHIVED' or (x['review_history'] and x['review_history'][-1]['evidence']!=cause['evidence']):
            raise ValueError('A newer event needs joint review')
        if (x['thesis_version']!=cause['version'] or e['publication_date']>archive['information_cutoff']
                or e['original_url'] not in [a['locator'] for a in archive['sources']]):
            raise ValueError('Stale evidence')
        choice=archive['thesis_assessments'][cause['thesis']]
        status=choice['status']
        if status not in STATES-{'PROPOSED','REVIEW_PENDING'} or not all(choice.get(k) for k in
                ('reason','counterargument','alternative','failure_mode','sufficiency','early_signal')):
            raise ValueError('Incomplete review')
        if status in ('INVALIDATED','CHALLENGED','WEAKENED','SUPPORTED','UNCHANGED') and (
                e['verification_status']!='verified' or e['source_type'] not in ('SEC','IR','FDA','TRIAL','EXCHANGE','REGULATOR')
                or (status=='INVALIDATED' and (e.get('kind') in PROTECTED or not choice.get('condition') in x['invalidation_conditions']))):
            raise ValueError('Insufficient evidence')
        if choice.get('evidence_id')!=cause['evidence'] or choice.get('thesis_version')!=cause['version']:
            raise ValueError('Unbound assessment')
        if status in ('UNCHANGED','SUPPORTED','ARCHIVED') and cause['candidate']=='CHALLENGED':
            raise ValueError('Resolve critical conflict before clearing')
        transition(db,x,e,status,choice['reason'],entry['digest'])
    if j['priority'] in ('P0','P1'):
        db.execute('INSERT OR IGNORE INTO alerts VALUES(?,?,?)',(fingerprint(jid,entry['digest']),now(),
            j['ticker']+' · 独立复核完成 · '+key+' · '+archive['changes']))
    j.update(status='PASS',review=entry['digest'])
    db.execute('UPDATE jobs SET data=? WHERE id=?',(dump(j),jid))
