"""Build a point-in-time field ledger. Never fetch URLs or open paths from a report."""
from collections import defaultdict
from hashlib import sha256
from math import isclose
import re

from .markdown import _period
from .rules import url_ok
from .schema import IDENTITY, check, day, number, present, today

OBSERVED = set('cost_of_revenue revenue gross_profit ebit net_income ocf capex cash debt assets total_assets '
               'da nwc_change shares price eps diluted_eps'.split())


def reconcile(doc, evidence, test):
    checks, edits, ledger = [], [], {}
    meta, sources = doc['meta'], doc['sources']
    cutoff = day(meta.get('as_of'))
    lines = doc['text'].splitlines(keepends=True)
    def add(key, ok, note, fix='Reconcile with dated primary evidence.'):
        checks.append(check(key, ok, note, fix, 'Critical'))

    simulated = (evidence.get('simulated') or any(d.get('simulated') for d in evidence.get('documents',{}).values())
                 or meta.get('simulated') or any(s.get('simulated') for s in sources))
    add('environment', bool(simulated) == test, f'simulation marker={bool(simulated)}, test-mode={test}')
    add('date.cutoff', bool(cutoff and cutoff <= today()), meta.get('as_of'))
    if meta.get('valuation_date') or 'valuation' in doc['required']:
        add('date.valuation', bool(cutoff and day(meta.get('valuation_date')) == cutoff), meta.get('valuation_date'))
    add('source.coverage', True if sources else None, len(sources))
    identities = defaultdict(set)
    seen, available, ambiguous = set(), {}, set()
    for i, s in enumerate(sources):
        end = sources[i+1]['line']-1 if i+1 < len(sources) else len(lines)
        s['sha256'] = sha256(''.join(lines[s['line']-1:end]).encode()).hexdigest()
    for s in sorted(sources, key=lambda x:x.get('published_at') or ''):
        prefix = 'source.'+s['id']
        key, parent = s.get('document_id'), s.get('amends')
        when, end = day(s.get('published_at')), day(s.get('period_end'))
        valid = present(key) and key not in seen
        add(prefix+'.document', valid, f"L{s['line']} {key}")
        seen.add(key)
        if parent and when and cutoff and when > cutoff:
            body = ''.join(lines[:sources[0]['line']-1])
            if key and (key in body or re.search(r'(?:Appendix|附录)\s*'+re.escape(s['id'])+r'\b', body, re.I)):
                add(prefix+'.dates',False, f'Future amendment cited {key}')
            add(prefix+'.excluded', 'NA', f'Later amendment {key} excluded as of {cutoff}')
            continue
        ok = when <= cutoff and (not end or end <= when) if when and cutoff else None
        add(prefix+'.dates', ok, f'{end} / {when} / cutoff {cutoff}')
        if not valid or not ok:
            continue
        proof = evidence.get('documents', {}).get(key, {})
        url = s.get('url') or proof.get('locator')
        if not test:
            external = url_ok(url) and proof.get('locator') == url
            internal = bool(re.fullmatch(r'attachment:[\w.-]+', str(url))) and proof.get('locator') == url
            verified = (external or internal) and proof.get('sha256') == s['sha256']
            verified = verified and proof.get('status') == 'verified' and proof.get('published_at') == when.isoformat()
            add(prefix+'.verified', True if verified else None, f"{key} {s['sha256']}",
                'Verify the original and supply a matching dated block hash and exact HTTPS or attachment locator.')
            if not verified:
                continue
        if end and when and end > when:
            continue
        if parent:
            original = available.get(parent)
            ok = bool(original and day(original['published_at']) < when and s['cells'])
            add(prefix+'.parent', ok, f'{key} -> {parent}')
            if not ok:
                continue
        available[key] = s
        for field in IDENTITY:
            v = s.get('identity',{}).get(field) or s.get(field)
            if present(v):
                identities[field].add(v)
        for c in s['cells']:
            metric, period = c['key'], c['period']
            if metric not in ('outstanding','net_debt') and metric not in OBSERVED and not metric.startswith('component_'):
                continue
            if metric in ('price','eps','diluted_eps') and c.get('unit'):
                add(prefix+'.per_share_unit.L'+str(c['line']),False,c['raw'])
                continue
            if metric == 'price':
                quote = day(c.get('price_date',s['published_at']))
                valid_price = bool(quote and quote <= when and 0 <= (cutoff-quote).days <= 7)
                add(prefix+'.price_date',valid_price,quote)
                if not valid_price:
                    continue
            elif not period or (not end and not parent):
                add(prefix+'.period.'+metric, None, f"L{c['line']} {period}")
                continue
            year = re.match(r'(?:FY)?(\d{4})',period)
            if year and int(year[1]) > (end or when).year+1:
                add(prefix+'.future_period.'+period,False,f'{period} vs {end} / {when}')
                continue
            if year and int(year[1]) > (end or when).year and _period(s.get('period') or '')!=period:
                add(prefix+'.unconfirmed_period.'+period,None,'Provide the fiscal-year mapping.')
                continue
            if metric != 'shares' and c.get('currency') and c['currency']!=meta.get('currency'):
                add(prefix+'.currency.L'+str(c['line']),False,c['currency'])
            item = (period, metric)
            prior = ledger.get(item)
            if (parent and (not prior or prior[0] != parent)) or (prior and not parent):
                ambiguous.add(item)
                add(prefix+'.conflict.'+'.'.join(item), False, f'Conflicting or unmatched {key} / {parent}')
                continue
            ledger[item] = (key, c)
    for field in IDENTITY:
        actual = meta.get(field)
        choices = identities[field]
        expected = next(iter(choices)) if len(choices)==1 else None
        ok = actual == expected if expected and present(actual) else None
        add('identity.'+field, ok, f'{actual} vs {sorted(choices)}')
        # Only an isolated label typo with corroborating identity, never FX conversion.
        if ok is False and test and field!='company':
            edits.append(dict(field=field, before=actual, after=expected, reason='identity.'+field))
    if (sum(c['id'].startswith('identity.') and c['status']=='PASS' for c in checks) < 3
            or len(edits)>1):
        edits.clear()
    identity_edits = edits[:]
    mismatch = [c['id'] for c in checks if c['id'].startswith('identity.') and c['status']!='PASS']
    periods = [p for p,k in ledger if re.fullmatch(r'FY\d{4}',p)]
    latest = max(periods, default='')
    doc['multiple_inputs'] = {}
    for pair in [('', 'price'),(latest,'eps')]:
        if pair in ledger and pair not in ambiguous:
            c = ledger[pair][1]
            if c.get('currency')==meta.get('currency'):
                doc['multiple_inputs'][pair[1]]=c['value']
    ends = [day(s.get('period_end')) for s in available.values() if not s.get('amends') and s['cells']]
    last = max(filter(None, ends), default=None)
    if last and cutoff:
        add('source.freshness', 0 <= (cutoff-last).days <= (460 if latest else 155), last)
    count = 0
    for c in doc['cells']:
        market_input = c['scope']=='market' and c['key'] in ('outstanding','net_debt')
        if c['scope'] not in ('history','base','output','market') or (
                not market_input and c['key'] not in OBSERVED and not c['key'].startswith('component_')):
            continue
        count += 1
        metric = c['key']
        period = c['period'] or (latest if c['scope'] in ('base','output') and metric!='price' else '')
        item = (period,metric)
        ref, expected = ledger.get(item, (None,{}))
        name = f"fact.{c['scope']}.{period}.{metric}.L{c['line']}"
        value = expected.get('value')
        if item in ambiguous or not number(value) or not number(c['value']):
            add(name,None,f"L{c['line']} {c['raw']} / {ref} missing or ambiguous")
            continue
        units = metric in ('price','eps','diluted_eps')
        if units and c.get('unit'):
            add(name+'.per_share_unit',False,c['raw'])
            continue
        same = units or c['scale']==expected['scale']
        if not units and (not c.get('unit') or not expected.get('unit')):
            add(name+'.units',None,'Scale not explicitly disclosed')
            continue
        if metric != 'shares' and expected.get('currency') and c.get('currency'):
            same &= c['currency']==expected['currency']
        ok = same and isclose(c['value'],value,rel_tol=1e-9)
        add(name,ok,f"{c['raw']} x {c['scale']} vs {ref} L{expected['line']} {value} x {expected['scale']}")
        if not market_input and same and not ok and (metric in ('price','eps','diluted_eps') or (expected.get('unit') and c.get('unit'))):
            edits.append(dict(c, value=value, reason=name))
    add('facts.coverage', True if count else None, f'{count} observations')
    unsafe = any(c['status'] in ('UNKNOWN','FAIL') and not c['id'].startswith(('fact.','identity.')) and not c['id'].endswith('.dates')
                 for c in checks)
    if 'identity.company' in mismatch:
        return checks,[]
    if unsafe:
        if identity_edits and all(c['status']=='PASS' or '.currency.L' in c['id'] or c['id'].startswith(('fact.', 'identity.')) for c in checks):
            return checks, identity_edits
        return checks, []
    if mismatch and not (test and mismatch==['identity.security'] and not meta.get('security')):
        return checks,identity_edits
    return checks,edits
