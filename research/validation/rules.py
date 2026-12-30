"""Cross-check structured assertions with a separately collected evidence ledger."""
import re
from urllib.parse import urlsplit
from .schema import AGES, IDENTITY, PROFILES, check, day, number, present, today


def items(value):
    return value if isinstance(value, list) and all(isinstance(v, dict) for v in value) else []


def unique(rows):
    ids = [r.get('id') for r in rows]
    return bool(ids) and all(present(i) for i in ids) and len(set(ids)) == len(ids)


def url_ok(url):
    if not present(url) or any(x.isspace() for x in url):
        return False
    try:
        u = urlsplit(url)
        return (u.scheme == 'https' and bool(u.hostname and '.' in u.hostname)
                and u.username is None and bool(u.path.strip('/') or u.query))
    except ValueError:
        return False


def valid_identity(i):
    return (all(present(i.get(k)) for k in IDENTITY)
            and bool(re.fullmatch('[A-Z0-9.-]+', i['ticker']))
            and bool(re.fullmatch('[A-Z]{3}', i['currency']))
            and (bool(re.fullmatch('[0-9]{1,10}', i['cik'])) and int(i['cik']) > 0
                 or i['cik'] == 'not-applicable' and present(i.get('cik_reason'))))


def sec_match(source, identity):
    u = urlsplit(source['url'])
    if u.hostname not in ('sec.gov', 'www.sec.gov'):
        return True
    m = re.match(r'/Archives/edgar/data/(\d+)/(\d{18})/', u.path, re.I)
    return bool(m and m[1].lstrip('0') == str(identity.get('cik')).lstrip('0')
                and m[2] == str(source.get('accession')).replace('-', ''))


def logic(record, profile, claims):
    ids = {c['id'] for c in claims if c.get('kind') == 'fact'}
    for key in sorted(set().union(*PROFILES.values()) - {'valuation'}):
        required = key in PROFILES[profile]
        if key not in record and not required:
            yield check('section.'+key, 'NA', profile)
            continue
        value = record.get(key)
        if key == 'hypotheses':
            rows = items(value)
            ok = bool(rows)
            for idx, h in enumerate(rows):
                evidence = h.get('evidence')
                valid = (all(present(h.get(k)) for k in ('text','counterevidence','invalidation'))
                         and isinstance(evidence, list) and bool(evidence)
                         and all(present(i) and i in ids for i in evidence))
                yield check('hypothesis.'+str(idx), valid, str(evidence),
                            'Supply the thesis, cited fact IDs, counterevidence and a falsification condition.')
        elif key == 'earnings_period':
            ok = bool(day(value)) and any(c.get('kind') == 'fact' and c.get('period_end') == value for c in claims)
        else:
            ok = present(value)
        yield check('section.'+key, ok, f'{key} required={required}', 'Complete the section using evidence.')
    kinds = {c.get('kind') for c in claims}
    yield check('logic.facts', 'fact' in kinds, sorted(map(str,kinds)), 'Supply at least one sourced fact.')
    if profile in ('initial-research','deep-research','thesis-review'):
        yield check('logic.reasoning', {'assumption','inference'} <= kinds, str(sorted(map(str,kinds))),
                    'Separate assumptions from inference; label any personal opinion explicitly.')


def source_checks(source, ref, identity, as_of, ledger):
    sid = source['id']
    prefix = 'source.' + sid + '.'
    pub, end = day(source.get('published_at')), day(source.get('period_end'))
    basis = source.get('basis')
    url = source.get('url')
    yield check(prefix+'url', url_ok(url), sid, 'Provide the original document URL, not a landing page.')
    if url_ok(url):
        yield check(prefix+'sec_identity', sec_match(source, identity), source.get('accession'),
                    'Reconcile CIK and accession with EDGAR.', 'Critical')
    yield check(prefix+'dates', bool(as_of and end and pub and end <= pub <= as_of),
                f'{end} / {pub} / {as_of}', 'Use only results published by the research cutoff.', 'Critical')
    yield check(prefix+'basis', basis in AGES, basis, 'Identify annual, quarter, ytd, ttm, instant or price.')
    if end and as_of and basis in AGES and source.get('role') != 'historical':
        yield check(prefix+'fresh', (as_of-end).days <= AGES[basis], f'{(as_of-end).days} days',
                    'Obtain the latest report or explicitly separate historical comparisons.')
    if not ref or ref.get('status') != 'verified':
        yield check(prefix+'access', None, 'No independently verified source available',
                    'Retrieve the original or retain UNKNOWN. Do not substitute zero.')
        return
    retrieved = day(ref.get('retrieved_at'))
    yield check(prefix+'access', bool(retrieved and pub and pub <= retrieved <= today() and present(ref.get('locator'))),
                f"{retrieved} {ref.get('locator')}", 'Supply retrieval date and page/table locator.')
    for field in ('url','published_at','period_end','basis','accession'):
        if field == 'accession' and not (source.get(field) or ref.get(field)):
            continue
        yield check(prefix+field+'.match', present(ref.get(field)) and ref[field] == source.get(field),
                    f'{sid} vs evidence.{field}', 'Resolve against the original document.', 'Critical')
    origin = ref.get('origin')
    yield check(prefix+'primary', origin in ('SEC','IR','exchange','original'), origin,
                'Obtain primary evidence or explain the exception to the reviewer.', 'Minor')
    if origin == 'SEC':
        yield check(prefix+'edgar', url_ok(url) and urlsplit(url).hostname in ('sec.gov','www.sec.gov'),
                    sid, 'SEC origin requires an EDGAR document.')
    superseder = ref.get('superseded_by')
    revisions = [f for f in ledger if f.get('supersedes') == sid or f.get('amends') == sid
                 or (superseder and superseder in (f.get('id'), f.get('accession')))
                 or (ref.get('accession') and ref['accession'] in (f.get('amends'),f.get('supersedes')))]
    replaced = [f['id'] for f in revisions if day(f.get('published_at')) and as_of
                and day(f['published_at']) <= as_of and f.get('status') == 'verified']
    unknown = (superseder and not revisions) or any(
        not day(f.get('published_at')) or (as_of and day(f['published_at']) <= as_of
        and f.get('status') != 'verified') for f in revisions)
    yield check(prefix+'revision', False if replaced else None if unknown else True,
                replaced or superseder or 'No applicable amendment in supplied ledger',
                'Reconcile amendments and versions at cutoff.', 'Critical')


def claims_checks(claims, sources, refs, identity):
    for c in claims:
        key = 'claim.'+c['id']+'.'
        kind = c.get('kind')
        links = c.get('source_ids', [])
        yield check(key+'kind', kind in ('fact','assumption','inference','opinion','guidance','calculation') and present(c.get('text')),
                    kind, 'Classify and state the assertion.')
        linked = isinstance(links, list) and all(present(i) and i in sources for i in links)
        yield check(key+'references', linked and (bool(links) or kind in ('opinion','assumption')),
                    links, 'Link evidence to this claim.')
        if kind == 'opinion':
            yield check(key+'attribution', present(c.get('owner')), c.get('owner'), 'Identify whose view this is.')
        if kind == 'fact' and not any(k in c for k in ('metric','value')) and re.search(
                r'\d',re.sub(r'\b(?:8-K|10-Q|10-K|20-F|6-K|13F)\b','',str(c.get('text')),flags=re.I)):
            yield check(key+'numeric', False, c['id'], 'Represent numeric facts with a metric, value and unit.')
        if kind == 'calculation':
            args = c.get('operands')
            facts = {f['id']:f for f in claims if f.get('kind') == 'fact'}
            if (not isinstance(args,list) or len(args)!=2 or not all(present(i) and i in facts for i in args)
                    or c.get('operator') != 'ratio'):
                yield check(key+'calculation', False, args, 'Supply two reported metric IDs for a ratio.')
                continue
            a,b = [facts[i] for i in args]
            valid = (all(number(x.get('value')) for x in (a,b,c)) and b['value'] != 0
                     and all(a.get(k) == b.get(k) for k in ('currency','unit','scale','basis','period_end'))
                     and c.get('unit') == 'ratio' and all(i in links for i in a['source_ids']+b['source_ids']))
            expected = a['value']/b['value'] if valid else None
            yield check(key+'calculation', valid and abs(c['value']-expected) <= 1e-8,
                        f"{c.get('value')} vs {expected}", 'Recompute from aligned facts.', 'Critical')
            continue
        if kind != 'fact' or not any(k in c for k in ('metric','value')):
            continue
        ok = (number(c.get('value')) and present(c.get('metric')) and present(c.get('unit'))
              and number(c.get('scale')) and c['scale'] in (1,1000,1000000,100000000,1000000000)
              and c.get('currency') in (identity.get('currency'), 'N/A'))
        yield check(key+'dimensions', ok, [c.get(k) for k in ('value','currency','unit','scale')],
                    'Separate the reporting currency, unit and magnitude.', 'Critical')
        if not linked or not links:
            continue
        for pos, first in enumerate(links):
            key = 'claim.'+c['id']+'.' + (first+'.' if pos else '')
            src = sources[first]
            for k in ('period_end','basis'):
                yield check(key+k, bool(c.get(k)) and c[k] == src.get(k), f"{c.get(k)} vs {src.get(k)}",
                            'Do not combine quarter, cumulative, annual and TTM figures.', 'Critical')
            ref = refs.get(first, {})
            if ref.get('status') != 'verified':
                yield check(key+'observation', None, first, 'Verify the cited primary figure.')
                continue
            observation = ref.get('metrics', {}).get(c.get('metric'))
            if not isinstance(observation, dict):
                yield check(key+'observation', False, c.get('metric'), 'The cited evidence lacks this metric.')
                continue
            for k in ('value','currency','unit','scale'):
                same = k in observation and observation[k] == c.get(k)
                if k in ('value','scale'):
                    same = same and number(observation.get(k))
                yield check(key+k, same, f"{c.get(k)} vs {first}.{c.get('metric')}={observation.get(k)}",
                            'Reconcile the original reported figure and units.', 'Critical')


def structured(record, profile, evidence):
    identity = record.get('identity', {})
    as_of = day(record.get('as_of'))
    yield check('cutoff', bool(as_of and as_of <= today()), as_of, 'Set an ISO research cutoff, not in the future.')
    yield check('author', present(record.get('author')), record.get('author'), 'Identify the researcher.')
    yield check('identity', valid_identity(identity), identity.get('ticker'), 'Complete security identity.', 'Critical')
    master = evidence.get('identity')
    for k in IDENTITY:
        ok = None if not master or not present(master.get(k)) else master[k] == identity.get(k)
        yield check('identity.'+k, ok, f"{identity.get(k)} vs {(master or {}).get(k)}",
                    'Verify against an independent company and security master.', 'Critical')
    filings = items(evidence.get('filings'))
    sources, claims = items(record.get('sources')), items(record.get('claims'))
    for name, rows in [('sources',sources),('claims',claims),('filings',filings)]:
        yield check(name+'.ids', None if name == 'filings' and not filings else unique(rows),
                    len(rows), 'Supply distinct non-empty IDs and complete records.')
    if not unique(sources) or not unique(claims):
        return
    yield check('section.next_check', present(record.get('next_check')), record.get('next_check'),
                'Identify the next observable checkpoint.')
    yield from logic(record, profile, claims)
    refs = {x['id']:x for x in filings} if unique(filings) else {}
    for field in ('url','accession'):
        values = [(s[field],s.get('period_end'),s.get('basis')) for s in sources if s.get(field)]
        yield check('duplicate.'+field, len(values)==len(set(values)), len(values),
                    'Use one canonical filing and reference its ID.')
    for s in sources:
        yield check('source.'+s['id']+'.role', s.get('role','current') in ('current','historical'),
                    s.get('role','current'), 'Set current or historical.')
        yield from source_checks(s, refs.get(s['id']), identity, as_of, filings)
    current = {s['id'] for s in sources if s.get('role','current') == 'current'}
    yield check('current', any(c.get('kind') == 'fact' and c.get('source_ids')
                             and c['source_ids'][0] in current for c in claims),
                'At least one current source', 'Separate history from current evidence.')
    yield from claims_checks(claims, {s['id']:s for s in sources}, refs, identity)
