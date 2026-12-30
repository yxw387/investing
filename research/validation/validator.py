from pathlib import Path
from . import review, valuation
from .rules import structured, items, url_ok
from .schema import PROFILES, check, native, day, today, digest, present


def model_checks(record, profile, path, evidence):
    bare = native(record)
    model = record if bare else record.get('valuation')
    required = 'valuation' in PROFILES[profile]
    if model is None and not required:
        yield check('valuation', 'NA', 'No model supplied or required')
        return
    if not isinstance(model,dict) or not native(model):
        yield check('valuation', False, 'Model missing or malformed', 'Attach a personal-valuation record.', 'Critical')
        return
    if bare and profile != 'valuation':
        yield check('profile', False, profile, 'Use a research envelope for non-valuation profiles.')
    ident = model.get('identity', {})
    when = day(ident.get('valuation_date'))
    price = day(ident.get('price_date'))
    yield check('model.cutoff', bool(when and when <= today()), when, 'Correct future or invalid date.', 'Critical')
    if ident.get('price') is not None:
        yield check('model.price_date', bool(price and when and 0 <= (when-price).days <= 7),
                    price, 'Supply an aligned market close.')
    if bare:
        master = evidence.get('identity', {})
        for key in ('ticker','company','currency','cik','security'):
            actual = ident.get(key)
            expected = master.get(key)
            ok = actual == expected if present(actual) and present(expected) else None
            yield check('model.identity.'+key, ok, f'{actual} vs {expected}',
                        'Supply independently verified identity and security class.')
    if not bare:
        for k in ('ticker','company','currency','cik','security'):
            if k in ('cik','security') and k not in ident:
                continue
            expected = record.get('identity',{}).get(k)
            yield check('model.'+k, bool(expected and expected == ident.get(k)), ident.get(k),
                        'Reconcile report and model identity.', 'Critical')
        yield check('model.date', bool(when and record.get('as_of') == when.isoformat()), when,
                    'Use the valuation date as the research cutoff.')
    for index, s in enumerate(items(model.get('sources')),1):
        end, published = day(s.get('period')), day(s.get('publication_date'))
        if end:
            valid = bool(published and end <= published)
            if s.get('input') == 'close':
                valid = valid and end == price
            yield check('model.disclosure.'+str(index),valid,f'{end} vs {published}',
                        'Check report end, disclosure and price date.', 'Critical')
        yield check('model.document.'+str(index), url_ok(s.get('url')), s.get('input'),
                    'Cite the specific disclosure instead of an index or homepage.')
    yield from valuation.validate(model, Path(path))


def outcome(checks):
    open_items = [c for c in checks if c['status'] in ('FAIL','UNKNOWN')]
    if any(c['severity'] in ('Major','Critical') for c in open_items):
        return 'BLOCKED'
    if any(c['severity']=='Judgment' for c in open_items):
        return 'HUMAN REVIEW'
    return 'PASS'


def inspect(record, profile, evidence, assessment, path):
    fingerprint = digest(record,profile,evidence)
    checks = []
    def run(name, fn):
        try:
            checks.extend(fn())
        except (ValueError, TypeError, AttributeError, KeyError, IndexError, ArithmeticError, RecursionError) as err:
            checks.append(check(name+'.invalid', False, type(err).__name__, 'Correct malformed input.', 'Critical'))
    if (record.get('simulated') or evidence.get('simulated')
            or any(s.get('simulated') or str(s.get('document_id','')).upper().startswith('SIM-')
                   for s in items(record.get('sources')))):
        checks.append(check('environment',False,'Simulated JSON evidence','Isolate in Markdown test mode.','Critical'))
    if not native(record):
        run('record', lambda: structured(record,profile,evidence))
    run('model', lambda: model_checks(record,profile,path,evidence))
    run('review', lambda: review.validate(record,assessment,fingerprint))
    return dict(digest=fingerprint, checks=checks, decision=outcome(checks))
