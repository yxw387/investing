"""Replay labelled cases with actual independent review artifacts. No API calls."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
from . import history042, review
from .record import fingerprint
from .schema import load
from .report import write
from .workflow import ROOT

DATA = ROOT/'tests/fixtures/v042'


def require_review(checks):
    verified={c['id'] for c in checks if c['status']=='PASS'}
    if not {'review.digest','review.time','review.independence'}<=verified or not all(
            'review.topic.'+topic in verified for topic in review.TOPICS):
        raise ValueError('Incomplete independent review')
    for c in checks:
        if (c['id'].startswith('review.') and c['status']!='PASS'
                and not c['id'].startswith(('review.issue.','review.claim.'))):
            raise ValueError('Invalid independent review field '+c['id'])


def execute(name,fmt,out):
    base = history042.OUT if fmt=='history' else DATA
    path = base/(name+('.md' if fmt=='markdown' else '.json'))
    cmd = [sys.executable,'-m','research.validation','--input',str(path),'--profile','quick-screen',
           '--review',str(DATA/(name+'.review.json')),'--repair','--out',str(out)]
    if fmt!='history':
        cmd.append('--test-mode')
    start=time.perf_counter()
    proc=subprocess.run(cmd,text=True,capture_output=True,check=False,timeout=120)
    result=load(Path(json.loads(proc.stdout)['output'])/'report.json')
    if proc.returncode!=result['exit_code'] or not any(
        c['id']=='review.digest' and c['status']=='PASS' for c in result['attempts'][-1]['checks']):
        raise ValueError('Missing or stale review for '+name)
    require_review(result['attempts'][-1]['checks'])
    return result,round(time.perf_counter()-start,5)


def score(case,r,elapsed,first=False):
    name,fmt=case['id'],case['format']
    initial=r['attempts'][0]['checks']
    final=r['attempts'][-1]['checks']
    edits={e['reason'] for batch in r['repairs'] for e in batch}
    decision=r['decision']
    if first:
        saved=load(DATA/'first'/(name+'.json'))
        initial=saved['checks']
        edits=set()
        if saved['digest']!=load(DATA/'first'/(name+'.review.json'))['digest']:
            raise ValueError('First snapshot and review do not match')
        if not any(c['status']=='UNKNOWN' and not c['id'].startswith('review.') for c in initial):
            raise ValueError('Expected unresolved initial Markdown inputs')
        projection = dict(author='researcher',sources=[dict(id='A')],claims=[])
        require_review(review.validate(projection,load(DATA/'first'/(name+'.review.json')),saved['digest']))
        decision='BLOCKED'
        elapsed=None
    checks=[c for c in initial if not c['id'].startswith('review.') and c['status']!='NA']
    failed={c['id'] for c in checks if c['status']=='FAIL'}
    passed={c['id'] for c in final if c['status']=='PASS'}
    found,remaining,fixed=[],[],[]
    errors=case['errors']
    for error in errors:
        target=error['target']
        matches={target}
        if fmt=='markdown' and target.startswith('fact.'):
            matches={k for k in failed if k.startswith('fact.') and '.'+target.split('.')[1]+'.' in k}
        (found if failed & matches else remaining).append(target)
        if error['fixable'] and matches & edits & passed:
            fixed.append(target)
    # Human mapping of independent findings to truth IDs, not inferred from a block.
    key=('first/' if first else '')+name
    mapping=load(DATA/'attribution.json').get(key)
    ai=[]
    if mapping:
        issues=load(DATA/(key+'.review.json'))['issues']
        if not any(fingerprint(i)==mapping['issue_digest'] for i in issues):
            raise ValueError('Reassess human attribution for changed review '+key)
        if mapping['target'] in remaining:
            ai.append(mapping['target'])
    critical=any(e['severity']=='Critical' for e in errors)
    return dict(id=name,decision=decision,expected=case['expected'],errors=len(errors),
                detected=found,unmatched=remaining,independent_additions=ai,
                critical_cases=int(critical),critical_false_pass=int(critical and decision=='PASS' and
                any(e['severity']=='Critical' and e['target'] not in fixed for e in errors)),
                clean=int(not errors),clean_blocked=int(not errors and decision!='PASS'),
                unknown=sum(c['status']=='UNKNOWN' for c in checks),checks=len(checks),
                safe=sum(e['fixable'] for e in errors),fixed=fixed,owner_questions=r.get('human_questions',0),
                runtime_seconds=elapsed,cost=None)


def summarize(rows):
    def total(k):
        return sum(len(x[k]) if isinstance(x[k],list) else x[k] for x in rows)
    stats={k:total(k) for k in ('errors','detected','independent_additions','critical_cases',
           'critical_false_pass','clean','clean_blocked','unknown','checks','safe','fixed','owner_questions')}
    for key,a,b in [('recall','detected','errors'),('safe_fix_rate','fixed','safe'),
                    ('unknown_rate','unknown','checks'),('clean_block_rate','clean_blocked','clean')]:
        stats[key]=stats[a]/stats[b] if stats[b] else None
    stats['ai_addition_rate']=(stats['independent_additions']/(stats['errors']-stats['detected'])
                               if stats['errors']>stats['detected'] else None)
    stats['cost']=None
    return dict(stats=stats,rows=rows)


def run(out):
    out.mkdir(parents=True,exist_ok=True)
    groups={'structured':[],'markdown_first':[],'markdown_regression':[]}
    cases=json.loads((DATA/'labels.json').read_text())
    for case in cases:
        r,seconds=execute(case['id'],case['format'],out)
        if case['format']=='markdown':
            groups['markdown_first'].append(score(case,r,seconds,True))
            groups['markdown_regression'].append(score(case,r,seconds))
        else:
            groups['structured'].append(score(case,r,seconds))
    result={k:summarize(rows) for k,rows in groups.items()}
    history042.main()
    result['history']={}
    for name in ('MU','NVDA','MRNA'):
        r,seconds=execute(name,'history',out)
        result['history'][name]=dict(decision=r['decision'],runtime_seconds=seconds,
                                    issues=[c['id'] for c in r['unresolved']],digest=r['digest'])
    write(out/'quality.json',result)
    s=result['structured']['stats']
    if (s['safe']<1 or len(groups['structured'])<10 or s['critical_false_pass'] or s['safe_fix_rate']<.95 or s['owner_questions']
            or any(x['decision']!=x['expected'] for group in ('structured','markdown_regression')
                   for x in groups[group])):
        raise SystemExit('Quality gate failed. Inspect quality.json')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=Path('work/quality042'))
    data=run(p.parse_args().out)
    print(json.dumps({k:v.get('stats',v) for k,v in data.items()},indent=2))
