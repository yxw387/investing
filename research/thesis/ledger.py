"""Append-only evidence, dated assessments and a local research queue."""
import json
import re
from .metrics import compare
from datetime import date
from urllib.parse import urlparse, parse_qsl, urlencode
from .registry import EDGES, UNKNOWN, dump, fingerprint, now, read, inbox

STATES={'PROPOSED','SUPPORTED','UNCHANGED','WEAKENED','CHALLENGED','INVALIDATED','UNKNOWN','REVIEW_PENDING','ARCHIVED'}
PROTECTED={'planned_capacity','delay','guidance','single_quarter'}


def current(db,at=None):
    at=at or now()
    if len(at)==10:
        at+='T23:59:59.999999+00:00'
    result={}
    valid={(r['tid'],r['version']):r['ok'] for r in db.execute(
        'SELECT * FROM eligibility WHERE at<=? ORDER BY at',(at,))}
    for row in db.execute('SELECT * FROM registry WHERE available<=? ORDER BY version',(at[:10],)):
        x=json.loads(row['data'])
        archive=any(k in x['source_research_id'] for k in ('/theses.json#','/research.json#'))
        if valid.get((row['id'],row['version']),not archive):
            result[row['id']]=x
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
    parsed=urlparse(e['original_url'])
    query=urlencode([(k,v) for k,v in parse_qsl(parsed.query,keep_blank_values=True)
                     if not k.lower().startswith('utm_') and k.lower() not in ('fbclid','gclid')])
    event=e.get('event_id') or e.get('accession_number') or parsed._replace(query=query,fragment='').geturl()
    if not isinstance(event,str) or not event.strip():
        raise ValueError('Missing canonical event')
    version=str(e.get('document_version','1'))
    key=fingerprint(issuer,event,version)
    if historical:
        key=fingerprint('history',key)
    prior=db.execute('SELECT data FROM evidence WHERE id=?',(key,)).fetchone()
    if prior:
        previous=json.loads(prior[0])
        if previous.get('historical')!=historical:
            key=fingerprint('live',key)
            if db.execute('SELECT 1 FROM evidence WHERE id=?',(key,)).fetchone():
                return []
        elif previous['verification_status']!='verified' and e.get('verification_status')=='verified':
            version+=('-history' if historical else '')+'-verified'
            key=fingerprint(issuer,event,version)
            if db.execute('SELECT 1 FROM evidence WHERE id=?',(key,)).fetchone():
                return []
        elif previous.get('direction')!=e.get('direction') and e.get('verification_status')=='verified':
            raise ValueError('Conflicting event, supply an explicit revision')
        else:
            return []
    data=current(db)
    default=next(([issuer+'.'+k] for k in ('core0','question','model') if issuer+'.'+k in data),[])
    edges={a+('.core4' if b=='Delivery Hero' else '.core0') for a,b,_,_ in EDGES if b==issuer}
    targets=list(dict.fromkeys(e.get('related_theses') or default+sorted(edges & data.keys())))
    for tid in targets:
        if tid not in data or (issuer!=data[tid]['ticker'] and tid not in edges):
            raise ValueError('Unmapped issuer or thesis')
    if not targets:
        raise ValueError('No registered issuer or dependency')
    parent=e.get('supersedes')
    if e.get('withdrawn') and not parent:
        raise ValueError('Missing parent')
    if parent:
        old=effective(db,today).get(parent)
        if (e.get('verification_status')!='verified' or e.get('source_type') not in ('SEC',*HOSTS)
                or not old or old.get('historical')!=historical or not set(old['related_theses'])<=set(targets)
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
    if parent and e.get('verification_status')!='verified':
        raise ValueError('Invalid correction')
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
    for tid in targets:
        x=data[tid]
        candidate,priority=assess(e)
        linked=issuer==x['ticker']
        if not linked:
            # Escalate investigation only for a matching dependency channel.
            linked=tid in raw.get('related_theses',[]) or (issuer,tid,e.get('kind')) in {('MRK','MRNA.core0','clinical_failure'),
                                                 ('NVDA','MU.core0','orders')}
            candidate,priority='REVIEW_PENDING',priority if linked else 'P2'
        if parent and e.get('withdrawn'):
            candidate,priority='UNKNOWN','P2'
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
            def replaced(a):
                if a=='price' or a.get('thesis')!=tid:
                    return False
                old_event=db.execute('SELECT event,data FROM evidence WHERE id=?',(a['evidence'],)).fetchone()
                return old_event[0]==event and json.loads(old_event[1])['verification_status']!='verified'
            j['causes']=[a for a in j['causes'] if not replaced(a)]
        j['causes'].append(dict(thesis=tid,version=x['thesis_version'],evidence=key,candidate=candidate,linked=linked))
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
    pending=[json.loads(row[0]) for row in db.execute('SELECT data FROM jobs')]
    reviewed=set()
    for cause in j['causes']:
        if cause=='price':
            continue
        if 'day' in cause:
            if archive['information_cutoff']<cause['day'] or archive.get('reviewed_events',[]).count(cause)!=1:
                raise ValueError('Event not reviewed')
            continue
        x=data[cause['thesis']]
        tid=cause['thesis']
        if tid in reviewed:
            continue
        reviewed.add(tid)
        if x['current_status']=='ARCHIVED' or x['thesis_version']!=cause['version']:
            raise ValueError('Inactive thesis version')
        related=[a for job in pending if job['status']!='PASS'
                 for a in job['causes'] if a!='price' and a.get('thesis')==tid]
        if any(job['priority']=='P0' and any(a in related for a in job['causes']) for job in pending
               if job['status']!='PASS') and archive['research_type']!='deep-research':
            raise ValueError('Open critical conflict')
        ids={a['evidence'] for a in related}
        originals={row['id']:json.loads(row['data']) for row in db.execute('SELECT * FROM evidence') if row['id'] in ids}
        if set(originals)!=ids or any(ev['publication_date']>archive['information_cutoff']
                or ev['original_url'] not in [a['locator'] for a in archive['sources']] for ev in originals.values()):
            raise ValueError('Stale evidence')
        choice=archive['thesis_assessments'][tid]
        if set(choice.get('evidence_ids',[choice.get('evidence_id')]))!=ids or choice.get('thesis_version')!=cause['version']:
            raise ValueError('Review all outstanding evidence for this hypothesis')
        primary=choice.get('evidence_id')
        e=live.get(primary)
        if not e and choice['status']=='UNKNOWN' and not ids.intersection(live) and originals.get(primary,{}).get('withdrawn'):
            e=originals[primary]
        if e and e['issuer']!=x['ticker'] and choice['status']!='UNKNOWN' and not any(
                a['evidence']==primary and a.get('linked') for a in related):
            raise ValueError('No direct dependency evidence')
        if not e or e['evidence_id'] not in ids:
            raise ValueError('Select an active primary source')
        status=choice['status']
        if status not in STATES-{'PROPOSED','REVIEW_PENDING'} or not all(choice.get(k) for k in
                ('reason','counterargument','alternative','failure_mode','sufficiency','early_signal')):
            raise ValueError('Incomplete review')
        if status in ('INVALIDATED','CHALLENGED','WEAKENED','SUPPORTED','UNCHANGED') and (
                e['verification_status']!='verified' or e['source_type'] not in ('SEC','IR','FDA','TRIAL','EXCHANGE','REGULATOR')
                or (status=='INVALIDATED' and (e.get('kind') in PROTECTED or not choice.get('condition') in x['invalidation_conditions']))):
            raise ValueError('Insufficient evidence')
        critical=any(job['priority']=='P0' and any(a in related and a['evidence'] in live
                     for a in job['causes']) for job in pending if job['status']!='PASS')
        if status in ('UNCHANGED','SUPPORTED','ARCHIVED','UNKNOWN') and (critical or any(
                a['candidate']=='CHALLENGED' and a['evidence'] in live for a in related)):
            raise ValueError('Resolve critical conflict before clearing')
        transition(db,x,e,status,choice['reason'],entry['digest'])
    if j['priority'] in ('P0','P1'):
        db.execute('INSERT OR IGNORE INTO alerts VALUES(?,?,?)',(fingerprint(jid,entry['digest']),now(),
            j['ticker']+' · 独立复核完成 · '+key+' · '+archive['changes']))
    for other in pending:
        if other['id']!=jid and other['status']!='PASS' and all(
                a=='price' or a.get('thesis') in reviewed for a in other['causes']):
            other.update(status='PASS',review=entry['digest'],joint_review=jid)
            db.execute('UPDATE jobs SET data=? WHERE id=?',(dump(other),other['id']))
    j.update(status='PASS',review=entry['digest'])
    db.execute('UPDATE jobs SET data=? WHERE id=?',(dump(j),jid))
