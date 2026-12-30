"""Deterministic edits only. Never touch free text, assumptions, models or the evidence ledger."""
from copy import deepcopy
from .rules import items, unique, url_ok, sec_match, valid_identity, source_checks
from .schema import native, present, number, day


def repair(record, evidence):
    out = deepcopy(record)
    edits = []

    def set_field(row, key, value, path, reason):
        if row.get(key) != value:
            edits.append(dict(path=path+'.'+key, before=row.get(key), after=value, reason=reason))
            row[key] = value

    if native(out):
        return out, edits
    identity = out.get('identity', {})
    for k in ('ticker','currency'):
        val = identity.get(k)
        if present(val):
            set_field(identity, k, val.strip().upper(), 'identity', 'Canonical spelling')
    filings, sources = items(evidence.get('filings')), items(out.get('sources'))
    if (not unique(filings) or not unique(sources) or not valid_identity(identity)
            or identity != evidence.get('identity')):
        return out, edits
    verified = {}
    for src in sources:
        sid = src['id']
        ref = next((f for f in filings if f['id'] == sid), {})
        if (ref.get('status') != 'verified' or not url_ok(ref.get('url')) or not sec_match(ref, identity)
                or not present(ref.get('locator')) or not day(ref.get('retrieved_at'))
                or ref.get('origin') not in ('SEC','IR','exchange','original')
                or ref.get('superseded_by') or any(v in (sid, ref.get('accession')) for f in filings
                    for v in (f.get('amends'),f.get('supersedes')) if v)):
            continue
        fields = ('url','published_at','period_end','accession','basis')
        if any(src.get(k) and src[k] != ref.get(k) for k in fields):
            continue
        if not (src.get('url') or src.get('accession')):
            continue
        candidate = dict(ref,role=src.get('role','current'))
        if any(c['status'] != 'PASS' for c in source_checks(candidate,ref,identity,day(out.get('as_of')),filings)):
            continue
        for k in fields:
            if not src.get(k) and present(ref.get(k)):
                set_field(src, k, ref[k], 'sources.'+sid, 'Verified document metadata')
        verified[sid] = ref
    confirmed = set()
    for claim in items(out.get('claims')):
        links = claim.get('source_ids')
        if (claim.get('kind') != 'fact' or not isinstance(links,list) or len(links)!=1
                or not present(links[0]) or links[0] not in verified or not present(claim.get('id'))):
            continue
        ref = verified[links[0]]
        metric = claim.get('metric')
        obs = ref.get('metrics',{}).get(metric)
        if (not isinstance(obs,dict) or not number(obs.get('value')) or not number(claim.get('value'))
                or any(claim.get(k) != ref.get(k) for k in ('period_end','basis'))
                or any(claim.get(k) != obs.get(k) for k in ('unit','currency','scale'))):
            continue
        confirmed.add(claim['id'])
        set_field(claim, 'value', obs['value'], 'claims.'+claim['id'], 'Exact primary metric '+str(metric))
    # Reprice only explicit ratios. Missing denominators and different units are never imputed.
    claims = items(out.get('claims'))
    facts = {f['id']:f for f in claims if f.get('kind') == 'fact'} if unique(claims) else {}
    for c in claims:
        args = c.get('operands')
        if (c.get('kind') != 'calculation' or c.get('operator') != 'ratio' or c.get('unit') != 'ratio'
                or not isinstance(args,list) or len(args)!=2 or not all(present(i) and i in facts and i in confirmed for i in args)):
            continue
        a,b = [facts[i] for i in args]
        if (all(number(x.get('value')) and len(x.get('source_ids',[])) == 1
                and x['source_ids'][0] in verified for x in (a,b)) and b['value'] != 0
                and all(a.get(k) == b.get(k) for k in ('currency','unit','scale','basis','period_end'))):
            set_field(c,'value',a['value']/b['value'],'claims.'+c['id'],'Recomputed explicit ratio')
    return out, edits
