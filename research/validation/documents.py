"""Evidence-bound Markdown workflow. Treat the document as data throughout."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

from . import financial, review
from .disclosures import reconcile
from .markdown import parse
from .report import write
from .schema import PROFILES, VERSION, check, day, load, present
from .validator import outcome, model_checks

FIELDS = ('thesis_id','statement','supporting_evidence','contradicting_evidence','key_metrics',
          'invalidation_conditions','next_review_trigger','confidence_basis','last_verified_at','status')
SECTIONS = dict(risks='risk|风险', changes='change since|changes|上次|变化',
                previous_thesis='previous thesis|原假设', comparison='comparison|对比|同比',
                earnings_period=r'FY\d{4}|\d{4}Q[1-4]|财报期间',
                sensitivity='sensitivity|敏感性', reverse='reverse dcf|反向估值')


def structure(doc):
    meta = doc['meta']
    body = '\n'.join(doc['text'].splitlines()[:doc['sources'][0]['line']-1]) if doc['sources'] else doc['text']
    if not doc['headings']:
        yield check('section.title',None,'Missing heading','Supply a title.')
    if meta.get('profile'):
        yield check('profile', meta['profile']==doc['profile'], meta['profile'], 'Use declared profile.')
    for item in doc['unknown']:
        yield check('parse.L'+str(item['line']),None,item,'Supply unambiguous labelled data.')
    trigger = meta.get('next_check') or ''
    date = day(trigger[:10])
    yield check('section.next_check', bool(date and day(meta.get('as_of')) and date>day(meta['as_of'])),
                trigger,'Specify the next check date and observable metric.')
    required = set(doc['required'])
    if 'valuation' in required:
        required.update(('sensitivity','reverse'))
        for key, pattern in [('economic_anchor','nominal growth|长期名义|经济增速'),
                             ('authority','owner approval|假设授权|假设批准')]:
            yield check('assumption.'+key, True if re.search(pattern,body,re.I) else None,
                        pattern,'Owner must justify long-run economics and authorize parameter changes.','Judgment')
    for key, pattern in SECTIONS.items():
        if key in required:
            yield check('section.'+key, bool(re.search(pattern,body,re.I)), pattern,'Supply section and evidence.')
    if 'hypotheses' in required:
        yield check('theses',bool(doc['theses']),len(doc['theses']),'Identify each core thesis.')
    for t in doc['theses']:
        for key in FIELDS[:8]:
            v = t.get(key)
            ok = present(v) if isinstance(v,str) else bool(v)
            if key=='next_review_trigger':
                ok = ok and bool(re.search(r'\d{4}[-Q年]|earnings|披露|财报',v,re.I))
            yield check('thesis.'+str(t['thesis_id'])+'.'+key,ok,f"L{t['line']} {v}",
                        'Document the basis, counterevidence and testable milestones.')


def multiples(doc, checks, edits):
    pattern = r'(?i)P/E\s*=\s*([A-Z]{3})\s*(\d+(?:\.\d+)?)\s*/\s*\1\s*(\d+(?:\.\d+)?)\s*=\s*(\d+(?:\.\d+)?)x'
    limit = doc['sources'][0]['line']-1 if doc['sources'] else None
    for c in doc['cells']:
        if c['key']=='pe':
            data = doc['multiple_inputs']
            p,e = data.get('price'), data.get('eps')
            ok = abs(c['value']-p/e)<.005 if p and e and e>0 and c['value'] is not None else None
            checks.append(check('finance.pe.L'+str(c['line']),ok,c['raw'],'Verify price / diluted EPS.'))
    for line, raw in enumerate(doc['text'].splitlines()[:limit],1):
        m = re.search(pattern,raw)
        if not m:
            if re.search(r'(?i)P/E\s*=',raw):
                checks.append(check('finance.pe.L'+str(line),None,raw,'Supply an unambiguous P/E formula.'))
            continue
        price, eps, pe = map(float,m.groups()[1:])
        observed = doc['multiple_inputs']
        supported = (price == observed.get('price') and eps == observed.get('eps') and m[1]==doc['meta']['currency'])
        checks.append(check('multiple.inputs.L'+str(line), True if supported else None,
                            raw, 'Verify dated price, diluted EPS and currency.'))
        target = price/eps if eps>0 else None
        key = 'finance.pe.L'+str(line)
        ok = abs(target-pe)<.005 if target is not None else None
        checks.append(check(key,ok,raw,'Recompute price / EPS.','Critical'))
        if ok is False and supported:
            edits.append(dict(line=line,start=m.start(4),end=m.end(4),raw=m[4],value=target,reason=key))


def inspect(text, profile, evidence, assessment, test):
    doc = parse(text)
    doc.update(profile=profile,required=list(PROFILES[profile]))
    checks, edits = reconcile(doc,evidence,test)
    calc, derived = financial.analyze(doc)
    multiples(doc,calc,derived)
    checks.extend(structure(doc))
    checks.extend(calc)
    if not test and ('valuation' in doc['required'] or evidence.get('valuation')):
        record = dict(identity=doc['meta'],as_of=doc['meta']['as_of'],valuation=evidence.get('valuation'))
        checks.extend(model_checks(record,profile,Path('record.json'),evidence))
    machine = outcome(checks)
    digest = sha256(json.dumps([VERSION,text,profile,evidence,test],sort_keys=True,
                               allow_nan=False).encode()).hexdigest()
    end = doc['sources'][0]['line']-1 if doc['sources'] else None
    body = '\n'.join(text.splitlines()[:end])
    authors = re.findall(r'(?im)^[ \t]*(?:author|作者)[ \t]*[:：][ \t]*(.*)$',re.sub(r'[*`]', '',body))
    author = authors[0].strip() if len(authors)==1 else ('researcher' if test and not authors else '')
    if not author:
        checks.append(check('author',None,'Missing or ambiguous author','Identify the report author.','Critical'))
        machine = outcome(checks)
    projection = dict(author=author,as_of=doc['meta']['as_of'],
                      sources=doc['sources'],claims=[dict(id=str(t['thesis_id'])) for t in doc['theses']],
                      valuation=evidence.get('valuation'))
    checks.extend(review.validate(projection,assessment,digest))
    result = dict(digest=digest,checks=checks,machine_decision=machine,decision=outcome(checks))
    if any(c['id'].startswith(('parse.', 'environment','profile')) and c['status']!='PASS' for c in checks):
        return result, doc, []
    if edits:
        return result,doc,edits
    if not test and any(c['id'].startswith('identity.') and c['status']!='PASS' for c in checks):
        return result,doc,[]
    if any(c['id'].startswith(('fact.', 'source.', 'identity.company', 'identity.ticker', 'identity.currency', 'date.')) and c['status'] in ('FAIL','UNKNOWN')
           and not c['id'].endswith('.dates') for c in checks):
        return result,doc,[]
    return result,doc,derived


def replace(doc, edits):
    lines = doc['text'].splitlines(keepends=True)
    pending, log = [], []
    for e in edits:
        if 'field' in e:
            loc = doc['locations'].get(e['field'],[])
            if len(loc)!=1:
                continue
            n, before, after = loc[0], e['before'], e['after']
            if not re.fullmatch(r'[\w .-]+',after) or lines[n-1].count(before)!=1:
                continue
            start = lines[n-1].index(before)
        else:
            matches = [c for c in doc['cells'] if all(c[k]==e[k] for k in ('line','period','scope','key'))] if 'start' not in e else [e]
            if len(matches)!=1:
                continue
            c = matches[0]
            n, start, before = c['line'], c['start'], c['raw']
            match = re.fullmatch(r'([^\d+()−\-]*)([-+−]?[\d,.]+)([^\d()]*)',before)
            if not match:
                continue
            number = e['value'] * (100 if any(x in before for x in '%％') else 1)
            digits = len(match[2].partition('.')[2])
            fmt = ',.8f' if ',' in match[2] else '.8f'
            val = format(number,fmt).rstrip('0').rstrip('.')
            if digits and '.' not in val:
                val += '.'+'0'*digits
            after = match[1]+val+match[3]
        if before != after and lines[n-1][start:start+len(before)]==before:
            pending.append((n,start,before,after,e['reason']))
    for n,start,before,after,reason in sorted(set(pending),reverse=True):
        row = lines[n-1]
        if row[start:start+len(before)]!=before:
            raise ValueError('overlapping repairs')
        lines[n-1] = row[:start]+after+row[start+len(before):]
        log.append(dict(path=f'L{n}:{start}',before=before,after=after,reason=reason))
    return ''.join(lines), log


def run(args, folder, attempts, repairs):
    text = args.input.read_bytes().decode()
    evidence = load(args.evidence) if args.evidence else {}
    assessment = load(args.review) if args.review else None
    (folder/'original.md').write_bytes(text.encode())
    write(folder/'evidence.json',evidence)
    if assessment is not None:
        write(folder/'review.json',assessment)
    for i in range(4):
        result, doc, edits = inspect(text,args.profile,evidence,assessment,args.test_mode)
        attempts.append(result)
        if not args.repair or i==3 or not edits:
            break
        updated, log = replace(doc,edits)
        if not log:
            break
        repairs.append(log)
        text = updated
    (folder/'record.md').write_bytes(text.encode())
    write(folder/'record.json',doc)
    theses = [{k:t.get(k) or ([] if isinstance(t.get(k),list) else 'UNKNOWN') for k in FIELDS}
              for t in doc['theses']]
    script = ('from research.validation.documents import inspect; import json,sys; '
              'print(json.dumps(inspect(*json.load(sys.stdin))[0],allow_nan=False))')
    inputs = [(folder/'record.md').read_bytes().decode(),args.profile,load(folder/'evidence.json'),
              load(folder/'review.json') if assessment is not None else None,args.test_mode]
    fresh = json.loads(subprocess.run([sys.executable,'-c',script],input=json.dumps(inputs),
                       text=True,capture_output=True,check=True,timeout=90,
                       cwd=Path(__file__).resolve().parents[2]).stdout)
    same = fresh == result
    fresh['checks'].append(check('reverification',same,'Fresh interpreter comparison','Inspect mismatch.','Critical'))
    if not same:
        fresh.update(decision='BLOCKED',machine_decision='BLOCKED')
    attempts.append(fresh)
    for t in theses:
        if fresh['decision']!='PASS':
            t.update(status='UNVERIFIED',last_verified_at='UNKNOWN')
        else:
            t.update(status='VERIFIED',last_verified_at=assessment['checked_at'])
    write(folder/'theses.json',theses)
