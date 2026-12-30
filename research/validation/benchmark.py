"""Paired labelled-document regression. No score for parse failure or generic rejection."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
from .documents import inspect, replace

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT/'tests/fixtures/validator041'


def target(m, text):
    category = m['category']
    if category in ('ticker','currency','cik','security'):
        return 'identity.'+category
    if category == 'lookahead':
        return '.dates'
    if category == 'next_check':
        return 'section.next_check'
    if category == 'valuation_math':
        return 'finance.pe.'
    if category == 'cash_flow_math':
        return 'finance.history.FY2023.fcf'
    before, after = m['before'],m['after']
    prefix = next(i for i,(a,b) in enumerate(zip(before,after)) if a!=b)
    line = text[:text.index(before)+prefix].count('\n')+1
    return '.L'+str(line)


def run(legacy=None):
    results = []
    originals = {p.name:p.read_text() for p in DATA.glob('*.md')}
    mutations = json.loads((DATA/'mutations.json').read_text())
    cases = [dict(id=f,file=f,category='control',severity=None,fixable=False) for f in originals]+mutations
    for m in cases:
        clean = originals[m['file']]
        positive = m['category']!='control'
        expected = target(m,clean) if positive else None
        if positive:
            assert clean.count(m['before'])==1 and m['before']!=m['after']
        text = clean.replace(m['before'],m['after']) if positive else clean
        fixed = stable = False
        if legacy:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)/'input.md'
                path.write_text(text)
                p = subprocess.run([sys.executable,'-m','research.validation','--profile','quick-screen',
                                    '--input',str(path),'--out',tmp,'--repair'],
                                   capture_output=True,text=True,cwd=legacy)
                data = json.loads(p.stdout)
                issues = data['unresolved']
                parsed = data['digest']!='unavailable'
        else:
            for i in range(4):
                result,doc,edits = inspect(text,'quick-screen',{},None,True)
                if i==0:
                    parsed = True
                    issues = result['checks']
                if not edits or i==3:
                    break
                text,log = replace(doc,edits)
                if not log:
                    break
            stable = not edits and inspect(text,'quick-screen',{},None,True)[0]==result
            fixed = positive and stable and text==clean and result['machine_decision']=='PASS'
        alarms = [c['id'] for c in issues if c['status']=='FAIL' and not c['id'].startswith('review.')]
        hit = bool(positive and parsed and any(
            (key.startswith('fact.') and key.endswith(expected)) if expected.startswith('.L')
            else key.endswith('.dates') if expected=='.dates' else key.startswith(expected) for key in alarms))
        results.append(dict(id=m['id'],expected=expected,category=m['category'],severity=m['severity'],
                            fixable=m['fixable'],parsed=parsed,alarms=alarms,hit=hit,stable=stable,fixed=fixed))
    tp = sum(r['hit'] for r in results)
    fp = sum(bool(r['parsed'] and r['alarms'] and not r['hit']) for r in results)
    critical = [r for r in results if r['severity']=='Critical']
    fixable = [r for r in results if r['fixable']]
    return dict(positives=len(mutations),controls=len(originals),parsed=sum(r['parsed'] for r in results),
                TP=tp,FP=fp,FN=len(mutations)-tp,precision=tp/(tp+fp) if tp+fp else None,
                recall=tp/len(mutations),mutation_detection=tp/len(mutations),
                critical_recall=sum(r['hit'] for r in critical)/len(critical),
                critical=len(critical),fixable=len(fixable),auto_fix=sum(r['fixed'] for r in fixable)/len(fixable),
                stable=sum(r['stable'] for r in results),cases=results)


if __name__=='__main__':
    print(json.dumps(run(*sys.argv[1:]),indent=2))
