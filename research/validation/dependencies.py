"""Validate an evidence-backed dependency graph. Never infer missing observations."""
from copy import deepcopy
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
import math
import re

from .rules import items, unique, url_ok, valid_identity
from .schema import check, day, number, present, today

SCALE = {'one': 1, 'unit': 1, 'thousand': 1000, 'million': 10**6, 'billion': 10**9}
ARITY = {'add': 2, 'sub': 2, 'mul': 2, 'ratio': 2, 'terminal_value': 3}
FIELDS = ('source_id', 'metric', 'period', 'location', 'currency', 'unit', 'raw_value')
DERIVED = {'fcf', 'fcff', 'fcfe', 'gross_margin', 'operating_margin', 'net_margin',
           'free_cash_flow', 'terminal_value', 'net_debt', 'nopat', 'upside',
           'enterprise_value', 'equity_value', 'fair_value', 'per_share', 'gross_profit',
           'wacc', 'terminal_growth', 'roic', 'reinvestment_rate'}


def _finite(value):
    try:
        return number(value)
    except OverflowError:
        return False


def _locator(value, test):
    if not present(value):
        return False
    if not test and url_ok(value):
        return True
    prefix = 'simulated:' if test else 'attachment:'
    return value.startswith(prefix) and bool(re.fullmatch(r'[\w-][\w.-]*', value[len(prefix):]))


@dataclass(frozen=True)
class Amount:
    value: float
    dimension: str = 'scalar'
    unit: str = 'decimal'
    scale: float = 1


def _calculate(op, args):
    """Keep amount precision in the left operand's display unit."""
    a, b = args[:2]
    x, y = a.value, b.value
    if op == 'terminal_value':
        g = args[2]
        if not y > g.value > -1 or y <= 0:
            raise ValueError(f'requires WACC > 0 and WACC > g > -1; WACC={y}, g={g.value}')
        if a.dimension != 'money' or b.dimension != 'scalar' or g.dimension != 'scalar':
            raise ValueError('terminal_value requires money and two decimal rates')
        value = x / (y - g.value)
    elif op == 'mul':
        if a.dimension == 'scalar':
            a = b
        elif b.dimension != 'scalar':
            raise ValueError('mul needs a scalar factor')
        value = x * y
    elif a.dimension != b.dimension:
        raise ValueError('incompatible dimensions')
    else:
        y *= b.scale / a.scale
        if op == 'ratio':
            return Amount(x / y)
        value = x + y if op == 'add' else x - y
    return Amount(value, a.dimension, a.unit, a.scale)


def _amount(f):
    if not _finite(f.get('raw_value')) or not present(f.get('unit')):
        return None
    unit = f['unit']
    if unit == 'per_share':
        return Amount(f['raw_value'], 'per_share', unit)
    scale = SCALE.get(unit.lower().removesuffix('s'))
    if scale:
        dim = 'shares' if 'shares' in str(f.get('metric')).lower() else 'money'
        return Amount(f['raw_value'], dim, unit, scale)


def _derived(f):
    name = re.sub('[^a-z0-9]+', '_', str(f.get('metric')).lower())
    return (name in DERIVED or name.endswith(('_margin', '_growth', '_ratio'))
            or any(key in f for key in ('op', 'formula', 'inputs'))
            or f.get('kind') in ('calculated', 'derived', 'assumption'))


def _resolve(f, docs):
    """Only a field included in an amendment supersedes its predecessor."""
    sid = f.get('source_id')
    if not present(sid) or sid not in docs:
        return None, 'unknown source'
    rows = [x for x in items(docs[sid].get('facts')) if x.get('id') == f['id']]
    if len(rows) != 1:
        return None, 'missing or ambiguous fact ID'
    anchor = rows[0]
    key = (anchor.get('metric'), anchor.get('period'))
    candidates = {}
    for source_id, doc in docs.items():
        facts = items(doc.get('facts'))
        if any(x.get('id') == f['id'] and (x.get('metric'), x.get('period')) != key
               for x in facts):
            return False, f'inconsistent metric or period for {f["id"]} in {source_id}'
        matches = [x for x in facts if (x.get('metric'), x.get('period')) == key]
        if matches:
            if len(matches) != 1 or matches[0].get('source_id') != source_id:
                return None, 'ambiguous source binding'
            candidates[source_id] = matches[0]
    current = candidates.copy()
    for source_id in candidates:
        parent = docs[source_id].get('amends')
        while parent:
            current.pop(parent, None)
            parent = docs[parent].get('amends')
    if len(current) > 1:
        amounts = [_amount(row) for row in current.values()]
        if any(a is None for a in amounts):
            return None, 'unresolved competing evidence'
        if len({(a.dimension, a.value*a.scale) for a in amounts}) > 1:
            return False, f'conflicting documents {list(current)}'
    if sid in current:
        return anchor, ''
    if len(current) != 1:
        return None, 'ambiguous replacement'
    ref = next(iter(current.values()))
    if ref.get('id') != f['id']:
        return None, 'amendment requires stable fact ID'
    return ref, ''


def evaluate(record, evidence, test=False, repair=False):
    """Return a copy, checks on the returned copy and a JSON Pointer edit log."""
    out = deepcopy(record)
    checks, edits = [], []

    def report(key, status, detail, severity='Critical'):
        checks.append(check(key, status, detail, 'Verify '+key+' against primary evidence.', severity))
        return status

    def update(row, path, field, target, reason, source_id):
        if repair:
            edits.append(dict(path=f'/{path}/{field}', before=row.get(field), after=target,
                              reason=reason, source_id=source_id))
            row[field] = target

    if not isinstance(out, dict) or not isinstance(evidence, dict):
        report('global.structure', False, 'record and evidence must be objects')
        return out, checks, edits
    ident = out.get('security_identity')
    report('global.identity', isinstance(ident, dict) and valid_identity(ident)
           and ident == evidence.get('identity') and out.get('company') == ident['company'],
           (ident, evidence.get('identity'), out.get('company')))
    cutoff, research = day(out.get('information_cutoff')), day(out.get('research_date'))
    report('global.dates', bool(cutoff and research and cutoff <= research <= today()),
           (cutoff, research))
    sources, facts, metrics, assumptions = groups = [
        items(out.get(k)) for k in ('sources', 'financial_facts', 'calculated_metrics', 'assumptions')]
    valid = all(rows == out.get(k, []) for k, rows in zip(
        ('sources', 'financial_facts', 'calculated_metrics', 'assumptions'), groups))
    docs = evidence.get('documents')
    if not report('global.structure', valid and unique(sources) and bool(facts)
                  and unique(facts+metrics+assumptions) and isinstance(docs, dict)
                  and all(isinstance(doc, dict) for doc in docs.values()),
                  'Check source IDs, fact/assumption/metric IDs and evidence documents'):
        return out, checks, edits
    by_id = {s['id']: s for s in sources}
    report('global.documents', set(docs) == set(by_id), (list(docs), list(by_id)))
    for sid, source in by_id.items():
        doc = docs.get(sid, {})
        prefix = 'source.'+sid+'.'
        verified = doc.get('status') == 'verified'
        report(prefix+'access', True if verified else None, doc.get('status'))
        report(prefix+'locator', _locator(source.get('locator'), test), source.get('locator'))
        report(prefix+'binding', all(source.get(k) == doc.get(k)
                                    for k in ('id', 'locator', 'published_at', 'period_end', 'amends')),
               (sid, source.get('locator'), doc.get('locator')))
        end, pub = day(source.get('period_end')), day(source.get('published_at'))
        report(prefix+'dates', bool(end and pub and cutoff and end <= pub <= cutoff), (end, pub, cutoff))
        parent = source.get('amends')
        if parent is not None:
            base = by_id.get(parent, {}) if present(parent) else {}
            prev = day(base.get('published_at'))
            report(prefix+'revision', bool(prev and pub and prev < pub and
                                           source.get('period_end') == base.get('period_end')), parent)
        report(prefix+'facts', items(doc.get('facts')) == doc.get('facts'), sid)
    currency = ident.get('currency') if isinstance(ident, dict) else None
    for prefix, rows in (('fact.',facts), ('metric.',metrics), ('assumption.',assumptions)):
        for row in rows:
            if present(row.get('currency')) and row['currency'] != currency:
                report(prefix+row['id']+'.currency', False, (row['currency'], currency))
    for sid, doc in docs.items():
        for ref in items(doc.get('facts')):
            if present(ref.get('currency')) and ref['currency'] != currency:
                report(f"source.{sid}.{ref.get('id')}.currency", False, (ref['currency'], currency))
    if any(c['status'] != 'PASS' for c in checks):
        return out, checks, edits

    values, origins, periods = {}, {}, {}
    for i, f in enumerate(facts):
        fid = f['id']
        prefix = 'fact.'+fid+'.'
        if _derived(f):
            report(prefix+'kind', False, 'Derived quantities require calculated_metrics')
            continue
        ref, detail = _resolve(f, docs)
        if not ref:
            report(prefix+'evidence', ref, detail)
            continue
        sid = ref['source_id']
        amount = _amount(ref)
        if _derived(ref) or ref.get('metric') != f.get('metric'):
            report(prefix+'metric', False, (f.get('metric'), ref.get('metric')))
            continue
        if not amount or not all(present(ref.get(k)) for k in FIELDS[:-1]):
            report(prefix+'evidence', None, f'{sid}: incomplete value, unit or provenance')
            continue
        if not day(ref['period']) or ref['period'] > docs[sid]['period_end']:
            report(prefix+'period', False, (ref['period'], docs[sid]['period_end']))
            continue
        for field in FIELDS:
            equal = f.get(field) == ref[field] and (field != 'raw_value' or _finite(f.get(field)))
            if not equal:
                update(f, f'financial_facts/{i}', field, ref[field], prefix+field, sid)
            report(prefix+field, equal or repair,
                   f"{sid} {ref['location']} reported={f.get(field)} verified={ref[field]}")
        values[fid], origins[fid] = amount, {sid}
        periods[fid] = {ref['period']}

    for a in assumptions:
        aid = a['id']
        if _finite(a.get('value')):
            amount = _assumed(a)
            if not amount:
                report('assumption.'+aid+'.input', None, 'unresolved unit')
                continue
            periods[aid] = set()
            values[aid], origins[aid] = amount, set()
            report('assumption.'+aid+'.input', True, 'owner input; arithmetic only', 'Major')
        else:
            report('assumption.'+aid+'.input', None, 'missing scalar input', 'Major')

    graph = TopologicalSorter()
    formulas = {}
    for i, m in enumerate(metrics):
        mid, op, deps = m['id'], m.get('op'), m.get('inputs')
        if not (present(op) and op in ARITY and isinstance(deps, list)
                and len(deps) == ARITY[op] and all(present(d) for d in deps)):
            report('metric.'+mid, False, (op, deps))
            continue
        formulas[mid] = i, m
        graph.add(mid, *deps)
    try:
        graph.prepare()
    except CycleError as exc:
        report('global.cycle', False, exc.args[1])
    while graph.is_active():
        ready = graph.get_ready()
        for mid in ready:
            if mid not in formulas:
                continue
            i, m = formulas.pop(mid)
            op, deps = m['op'], m['inputs']
            key = 'metric.'+mid
            detail = f'{op}({", ".join(deps)})'
            missing = [d for d in deps if d not in values]
            if missing:
                report(key, None, f'{detail} missing={missing}')
                continue
            periods[mid] = set().union(*(periods[d] for d in deps))
            if len(periods[mid])>1:
                report(key,False,f'{detail} mixed periods {sorted(periods[mid])}')
                continue
            try:
                result = _calculate(op, [values[d] for d in deps])
                if not _finite(result.value):
                    raise ValueError('non-finite output')
            except (ValueError, ArithmeticError) as exc:
                report(key, False, f'{detail} {exc}')
                continue
            if 'unit' in m and m['unit'] != result.unit:
                report(key, False, f"{detail} declared unit={m['unit']} computed={result.unit}")
                continue
            source_ids = set().union(*(origins[d] for d in deps))
            equal = _finite(m.get('value')) and math.isclose(
                result.value, m['value'], rel_tol=1e-10, abs_tol=1e-12)
            if not equal:
                update(m, f'calculated_metrics/{i}', 'value', result.value, key, sorted(source_ids))
            report(key, equal or repair, f"{detail} reported={m.get('value')} expected={result.value} "
                   f"unit={result.unit} sources={sorted(source_ids)}",
                   'Critical' if op == 'terminal_value' else 'Major')
            values[mid], origins[mid] = result, source_ids
        graph.done(*ready)
    for mid in formulas:
        report('metric.'+mid, None, 'cyclic dependency')
    return out, checks, edits


def _assumed(a):
    if not _finite(a.get('value')):
        return None
    if a.get('unit', 'decimal') in ('decimal', 'ratio'):
        return Amount(a['value'])
    return _amount(dict(a, raw_value=a['value']))


def display_units(record):
    """Label evaluated rows for display only. This does not establish provenance."""
    values = {f['id']: _amount(f) for f in items(record.get('financial_facts')) if present(f.get('id'))}
    values.update({a['id']: _assumed(a) for a in items(record.get('assumptions')) if present(a.get('id'))})
    pending = items(record.get('calculated_metrics'))
    while pending:
        deferred = []
        for m in pending:
            deps = m.get('inputs')
            op = m.get('op')
            if not (present(m.get('id')) and present(op) and op in ARITY and isinstance(deps, list)
                    and len(deps) == ARITY[op] and all(present(d) for d in deps)):
                continue
            if not all(values.get(d) for d in deps):
                deferred.append(m)
                continue
            try:
                values[m['id']] = _calculate(op, [values[d] for d in deps])
            except (ValueError, ArithmeticError):
                continue
        if len(deferred) == len(pending):
            break
        pending = deferred
    ident = record.get('security_identity')
    currency = ident.get('currency', '') if isinstance(ident, dict) else ''
    return {key: (currency if a.dimension in ('money', 'per_share') else '', a.unit)
            for key, a in values.items() if a}
