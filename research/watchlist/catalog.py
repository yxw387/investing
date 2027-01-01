"""Join personal models to research. Screen scores are never models."""
import csv
import json
import re
from hashlib import sha256
from pathlib import Path

from research.validation.record import fingerprint
from research.validation.validator import model_checks
from .quotes import ROOT

UNKNOWN='UNKNOWN'
POLICY=json.loads(Path(__file__).with_name('policy.json').read_text())
VENUES={'NASDAQ':('US','','USD',['NMS','NGM','NCM']), 'NYSE':('US','','USD',['NYQ']),
        'SZSE':('CN','.SZ','CNY',['SHZ']), 'SSE':('CN','.SS','CNY',['SHH']),
        'HKEX':('HK','.HK','HKD',['HKG']), 'TSE':('JP','.T','JPY',['JPX'])}


def share_class(value):
    label=value.lower().strip()
    aliases={'ads','adr','american depositary shares','american depositary receipts'}
    return 'ads' if label in aliases else label


def read(path):
    return json.loads(path.read_text())


def rows(path):
    with path.open(encoding='utf-8-sig') as f:
        yield from csv.DictReader(f,delimiter='\t' if path.suffix=='.tsv' else ',')


def inbox(folder):
    path=folder/'inbox.json'
    index=read(path) if path.exists() else {}
    passed={}
    for entry in index.get('packages',{}).values():
        if entry['decision']!='PASS':
            continue
        d=Path(entry['archive'])
        manifest=read(d/'manifest.json')
        if manifest.get('environment')!='research':
            raise ValueError('Simulation excluded from production')
        report=read(d.parent/'report.json')
        files=manifest['files']
        if (manifest['environment']!='research' or not manifest.get('reviewer')
                or report['decision']!='PASS' or report['environment']!='research'
                or report['review_status']!='RECEIVED' or report['digest']!=entry['digest']
                or entry['digest']!=manifest['digest'] or not {'research.json','theses.json'}<=files.keys()
                or any(Path(k).name!=k or sha256((d/k).read_bytes()).hexdigest()!=v for k,v in files.items())):
            raise ValueError('Invalid archive '+entry['research_id'])
        r=read(d/'research.json')
        if (r['research_id']!=entry['research_id'] or r['validation_status']!='PASS'
                or r['author'].strip().casefold()==manifest['reviewer'].strip().casefold()):
            raise ValueError('Unbound review')
        r['investment_theses']=read(d/'theses.json')['theses']
        if r.get('valuation_reference'):
            raw=read(d.parent/'evidence.json')['valuation']
            if fingerprint(raw)!=r['valuation_reference'] or raw['saved_output']!=read(d/'valuation.json'):
                raise ValueError('Valuation digest mismatch')
            r['_model']=raw
            r['_path']=d.parent/'evidence.json'
            passed[r['valuation_reference']]=r
    return passed,index.get('decisions',[])


def version(path,src,ticker,cik,passed,r=None):
    if r is None:
        r=read(path)
    i=r['identity']
    key=fingerprint(r)
    accepted=passed.get(key,{})
    venue=i['market'].split()[0]
    market,suffix,ccy,exchanges=VENUES.get(venue,(UNKNOWN,'',None,[]))
    security=i.get('security') or (i['market'].split()[-1] if ' AD' in i['market'] else UNKNOWN)
    failures=[v['id'] for v in model_checks(r,'valuation',path.resolve(),{'identity':{}})
              if v['status']=='FAIL' or (v['status']=='UNKNOWN' and not v['id'].startswith('model.identity.'))]
    if (ticker!=i['ticker'] or ccy!=i['currency'] or
            (cik and i.get('cik',cik)!=cik) or (accepted and accepted['security_identity']['ticker']!=ticker)):
        failures.append('identity')
    values={s['name'].lower():s.get('equity_bridge',s).get('value_per_share')
            for s in r['saved_output']['scenario_results']}
    return dict(id=key,path=src,date=i['valuation_date'],price=i.get('price'),price_date=i.get('price_date'),
                name=i['company'],currency=i['currency'],market=market,exchange=venue,venues=exchanges,
                symbol=ticker+suffix,security=security,cik=i.get('cik') or cik or UNKNOWN,
                values=[values.get(k) for k in ('bear','base','bull')],method=r['tool']['name'],
                version=r['tool']['version'],kind=r['company_type'],assumptions=r['assumptions'].get('assumptions',[]),
                human=r.get('human_judgment',{}).get('key_assumptions_reviewed',UNKNOWN),
                failures=failures,validation='FAIL' if failures else 'PASS' if accepted else 'MODEL_ONLY',
                review=accepted.get('research_id',UNKNOWN),levels=r.get('research_triggers'),
                theses=accepted.get('investment_theses',[]))


def catalog(extra=(),validation=None):
    validation=validation or ROOT/'work/validation'
    passed,decisions=inbox(validation)
    pending={}
    index=validation/'inbox.json'
    for pkg in (read(index)['packages'].values() if index.exists() else []):
        if pkg['decision']!='PASS' and pkg.get('output'):
            original=Path(pkg['output'])/'original.json'
            if original.exists():
                r=read(original)
                ticker=r.get('security_identity',{}).get('ticker')
                pending.setdefault(ticker,[]).append([r.get('research_date',''),pkg['decision'],pkg.get('research_id')])
    universe=ROOT/'research/universe'
    sec={r['ticker']:r['submissions'].split('CIK')[-1][:10] for r in rows(universe/'sec-2026-12-29.csv') if 'CIK' in r['submissions']}
    seed=validation.parent/'daily-screen/work/universe.json'
    screener={x['symbol']:x for x in read(seed) if x.get('cik')} if seed.exists() else {}
    for symbol,x in screener.items():
        sec.setdefault(symbol,str(x['cik']).zfill(10))
    master={r['ticker']:r for r in rows(universe/'universe.csv') if r['depth'] not in
            ('withdrawn','machine_dcf','machine_value60','screen_only','instrument') and r['tier']!='abandoned'}
    ideas={r['ticker']:(r,str(p.relative_to(ROOT))) for p in sorted((ROOT/'research/ideas').glob('*.tsv'))
           for r in rows(p) if r.get('ticker') and r.get('market')=='US'}
    if any((x/'285A').is_dir() for x in [*extra,ROOT/'valuations']) and 'KIOXIA' in master:
        master['285A']=master.pop('KIOXIA')
    models={}
    for folder in [*extra,ROOT/'valuations']:
        if not folder.is_dir():
            raise ValueError('Unavailable archive '+str(folder))
        for p in sorted(folder.rglob('record.json')):
            rel=p.relative_to(folder)
            ticker=rel.parts[0]
            src=('valuations/' if folder==ROOT/'valuations' else 'local/')+str(rel)
            try:
                v=version(p,src,ticker,sec.get(ticker),passed)
                from datetime import date
                date.fromisoformat(v['date'])
            except (ValueError,TypeError,KeyError,AttributeError,IndexError):
                v=dict(id=sha256(p.read_bytes()).hexdigest(),path=src,date=rel.parts[1],price=None,
                       price_date=None,name=ticker,currency=UNKNOWN,market=UNKNOWN,exchange=UNKNOWN,venues=[],
                       symbol=ticker,security=UNKNOWN,cik=UNKNOWN,values=[None]*3,method=UNKNOWN,
                       kind=UNKNOWN,failures=['malformed'],validation='FAIL')
            models.setdefault(ticker,{})[v['id']]=v
    for key,r in passed.items():
        ticker=r['security_identity']['ticker']
        if key not in models.setdefault(ticker,{}):
            src='local/validator/'+r['research_id']
            models[ticker][key]=version(r['_path'],src,ticker,sec.get(ticker),passed,r['_model'])
    companies={}
    for t in sorted(set(master)|set(models)):
        versions=sorted(models.get(t,{}).values(),key=lambda x:(x['date'],x['path'].startswith('valuations/'),
                                                             x['path'].count('/'),x['path']))
        for i,v in enumerate(versions):
            # Carry an independently documented class only for the same listing and issuer.
            if v.get('security')==UNKNOWN and v.get('cik')!=UNKNOWN:
                peers=[x for x in versions if x['security']!=UNKNOWN and not x['failures'] and
                       all(v.get(k)==x.get(k) for k in ('symbol','cik','currency','exchange','name'))]
                if len({x['security'] for x in peers})==1:
                    v.update(security=peers[0]['security'],security_source=peers[0]['path'])
        a=master.get(t,{})
        idea,ref=ideas.get(t,({},UNKNOWN))
        v=versions[-1] if versions else {}
        theses=v.get('theses',[])
        thesis=theses[0] if theses else {}
        checkpoint=idea.get('next_checkpoint') or a.get('open_hypotheses') or UNKNOWN
        deadline=re.search(r'\d{4}-\d\d-\d\d',checkpoint)
        depth=a.get('depth')
        preliminary=depth in ('cycle_model','historical_model','conditional_model','fcff','sotp','rnpv','excess_return','earnings_model')
        companies[t]=dict(ticker=t,name=v.get('name',a.get('name')),versions=versions,industry=idea.get('industry') or screener.get(t,{}).get('sector') or UNKNOWN,
            references=[str(p.relative_to(ROOT)) for p in sorted((ROOT/'research/reviews').glob('*.md'))
                        if t in p.stem.upper().split('-')]+({'MU':['research/coverage/README.md'],
                        'NVDA':['research/coverage/README.md','research/universe/nvda-v25-2026-12-08.json']}.get(t,[])),
            open_reviews=[x for x in pending.get(t,[]) if x[0]>=v.get('date','')],
            status='正式估值' if v else '初步模型' if preliminary else '研究线索',priority=idea.get('priority',UNKNOWN),
            research=idea.get('research_status',depth or UNKNOWN),idea=ref,ledger=a.get('sources',UNKNOWN),
            history_note=a.get('ai_or_machine_view',UNKNOWN),cik=sec.get(t,UNKNOWN),
            thesis=thesis.get('statement',idea.get('driver',UNKNOWN)),
            counter=thesis.get('contradicting_evidence',idea.get('counterargument',UNKNOWN)),
            invalidation=thesis.get('invalidation_conditions',UNKNOWN),risks=idea.get('key_risks',UNKNOWN),
            checkpoint=checkpoint,next_review=deadline[0] if deadline else UNKNOWN)
    return companies,decisions


def listing(company):
    if company['versions']:
        return company['versions'][-1]
    t=company['ticker']
    market,ccy=next(((m,c) for suffix,m,c in [
        ('.HK','HK','HKD'),('.SS','CN','CNY'),('.SZ','CN','CNY'),('.AX','AU','AUD')]
        if t.endswith(suffix)),('US','USD') if company['cik']!=UNKNOWN else (UNKNOWN,UNKNOWN))
    return dict(symbol=t,market=market,currency=ccy,venues=[])
