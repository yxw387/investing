"""Build a private overlap snapshot from the local Whale's Tail roster and SEC.

Read-only seed. Only whole original reports and complete restatements are
eligible. Per-manager exclusions are returned to the caller for notification.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'outputs'))
import events

CACHE = ROOT / 'work/research/13f'


def previous(day):
    return day.replace(month=(day.month - 1) // 3 * 3 + 1, day=1) - timedelta(days=1)


def select(recent, period):
    columns = ('reportDate', 'form', 'accessionNumber', 'filingDate', 'acceptanceDateTime')
    found, accessions = {}, {}
    for end, form, acc, filed, accepted in zip(*(recent[k] for k in columns), strict=True):
        if form not in ('13F-HR', '13F-HR/A') or end != period:
            continue
        if not re.fullmatch(r'\d{10}-\d{2}-\d{6}', acc) or date.fromisoformat(filed) < date.fromisoformat(end):
            raise ValueError('invalid filing metadata')
        when = datetime.fromisoformat(accepted.replace('Z', '+00:00'))
        item = dict(period=end, form=form, accession=acc, filed=filed)
        if acc in accessions and accessions[acc] != (item, when):
            raise ValueError('conflicting duplicate accession')
        accessions[acc] = (item, when)
        if when in found and found[when] != item:
            raise ValueError('ambiguous latest filing')
        found[when] = item
    if not found:
        raise ValueError('no recent 13F for ' + period)
    if len([item for item in found.values() if item['form'] == '13F-HR']) > 1:
        raise ValueError('multiple originals for quarter')
    return found[max(found)]


def parse(text, cik, meta):
    """Reconcile the two SEC XML documents against submissions and cover totals."""
    if '<!DOCTYPE' in text or '<!ENTITY' in text:
        raise ValueError('unexpected XML declarations')
    docs = [ET.fromstring(x.strip()) for x in re.findall(r'<XML>(.*?)</XML>', text, re.S)]
    cover, table = docs
    if table.tag.split('}')[-1] != 'informationTable' or not len(table):
        raise ValueError('empty or missing table')
    def get(tag):
        return cover.findtext('.//{*}' + tag, '').strip()
    if (not re.search(r'ACCESSION NUMBER:\s*' + re.escape(meta['accession']) + r'\b', text)
            or not re.search(r'FILED AS OF DATE:\s*' + meta['filed'].replace('-', '') + r'\b', text)
            or int(get('credentials/{*}cik')) != cik
            or get('submissionType') != meta['form']
            or datetime.strptime(get('periodOfReport'), '%m-%d-%Y').date().isoformat() != meta['period']):
        raise ValueError('filing identity mismatch')
    amendment = get('amendmentType')
    if amendment != ('RESTATEMENT' if meta['form'] == '13F-HR/A' else ''):
        raise ValueError('amendment requires reconciliation')
    rows = {}
    for entry in table:
        def field(tag):
            return entry.findtext('.//{*}' + tag, '').strip()
        cusip, unit, option = field('cusip').upper(), field('sshPrnamtType'), field('putCall').upper()
        title = ' '.join(field('titleOfClass').upper().split())
        value, qty = int(field('value')), int(field('sshPrnamt'))
        if (not title or not cusip or unit not in ('SH', 'PRN')
                or option not in ('', 'PUT', 'CALL') or min(value, qty) < 0):
            raise ValueError('invalid position')
        key = '|'.join([cusip, title, option, unit])
        row = rows.setdefault(key, dict(key=key, issuer=field('nameOfIssuer'), cusip=cusip,
                                        type=option or 'Holding', unit=unit, quantity=0, value=0,
                                        **{'class': title}))
        row['quantity'] += qty
        row['value'] += value
    total = sum(r['value'] for r in rows.values())
    if len(table) != int(get('tableEntryTotal')) or total <= 0 or total != int(get('tableValueTotal')):
        raise ValueError('cover totals mismatch')
    acc = meta['accession']
    return dict(**meta, cik=f'{cik:010}', amendment=amendment, total=total, rows=list(rows.values()),
                source=f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{acc}-index.html")


def report(seed, meta, cik, cache):
    for label, flag in [('current', 'valueVerified'), ('previous', 'previousValueVerified')]:
        item = seed.get(label)
        if item and item['accession'] == meta['accession'] and seed.get(flag):
            if (int(item['cik']) != cik or any(item[k] != v for k, v in meta.items())
                    or (item.get('amendment') or '') != ('RESTATEMENT' if meta['form'] == '13F-HR/A' else '')
                    or not item['rows'] or sum(r['value'] for r in item['rows']) != item['total']):
                raise ValueError('seed mismatch')
            return item
    acc = meta['accession']
    path = cache / (acc + '.txt')
    if path.exists():
        return parse(path.read_text(encoding='utf8'), cik, meta)
    url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{acc}.txt"
    for attempt in range(3):
        time.sleep(.25)
        try:
            with urlopen(Request(url, headers={'User-Agent': events.USER_AGENT}), timeout=45) as response:
                text = response.read().decode('utf8')
            result = parse(text, cik, meta)
            with TemporaryDirectory(dir=cache) as tmp:
                new = Path(tmp) / path.name
                new.write_text(text, encoding='utf8')
                new.replace(path)
            return result
        except OSError as exc:
            if attempt == 2 or getattr(exc, 'code', None) in (403, 404):
                raise
            time.sleep((5 if getattr(exc, 'code', None) == 429 else 1) * 2**attempt)


def changes(old, new, symbols):
    prev, cur = ({r['key']: r for r in x['rows']} for x in (old, new))
    if len(prev) != len(old['rows']) or len(cur) != len(new['rows']):
        raise ValueError('duplicate seed position')
    for key in sorted(prev.keys() | cur.keys()):
        row = dict(cur.get(key) or prev[key])
        row['previousQuantity'] = prev[key]['quantity'] if key in prev else 0
        if key not in cur:
            row.update(value=0, quantity=0)
        identity = symbols.get(row['cusip'], {})
        if not row.get('ticker') and identity.get('symbolStatus') == 'matched':
            for k in ('ticker', 'symbolStatus', 'symbolSource', 'symbolCheckedAt'):
                row[k] = identity.get(k)
        yield row


def refresh(source, period=None, cache=CACHE):
    if not os.environ.get('SEC_USER_AGENT', '').strip():
        raise ValueError('SEC_USER_AGENT required')
    # The default publication window deliberately allows 45 calendar days.
    today = datetime.now(timezone.utc).date()
    end = date.fromisoformat(period) if period else previous(today - timedelta(days=44))
    if end != previous(end + timedelta(days=1)) or end > today:
        raise ValueError('expected completed calendar quarter')
    source = Path(source)
    cache.mkdir(parents=True, exist_ok=True)
    symbols = json.loads((source/'security-identifiers.json').read_text(encoding='utf8'))
    roster = json.loads((source/'manifest.json').read_text(encoding='utf8'))['funds']
    funds, excluded, seen, updated = [], [], set(), 0
    digest = hashlib.sha256()
    with TemporaryDirectory(dir=cache) as tmp:
        stage = Path(tmp) / 'data'
        stage.mkdir()
        def save(name, obj):
            payload = json.dumps(obj, separators=(',', ':'), ensure_ascii=False).encode()
            digest.update(payload)
            (stage/name).write_bytes(payload)
        save('security-identifiers.json', symbols)
        for f in roster:
            key, cik = f['id'], int(f['cik'])
            if (not re.fullmatch('[A-Za-z0-9_-]+', key) or key in {'manifest', 'security-identifiers'}
                    or key in seen or cik in seen or not 0 < cik < 10**10):
                raise ValueError('invalid roster')
            seen.update((key, cik))
            seed = json.loads((source/(key+'.json')).read_text(encoding='utf8'))
            if seed['id'] != key or int(seed['cik']) != cik:
                raise ValueError('seed CIK mismatch')
            recent = events.get_submissions(cik)['filings']['recent']
            try:
                cur, prev = [report(seed, select(recent, q.isoformat()), cik, cache)
                             for q in (end, previous(end))]
                if prev['filed'] > cur['filed'] or cur['filed'] > today.isoformat():
                    raise ValueError('review late amendment or future filing')
                rows = list(changes(prev, cur, symbols))
            except (ValueError, ET.ParseError) as exc:
                # Keep malformed filings out of the comparison. Transport errors
                # propagate, so a network outage cannot silently shrink the roster.
                excluded.append([key, str(exc)])
                continue
            summary = dict(id=key, name=f['name'], cik=f'{cik:010}',
                           current={k:v for k,v in cur.items() if k != 'rows'})
            funds.append(summary)
            save(key+'.json', dict(summary, comparable=True, valueVerified=True, previousValueVerified=True,
                                    previous={k:v for k,v in prev.items() if k != 'rows'}, changes=rows))
            updated += any((seed.get(k) or {}).get('accession') != x['accession']
                           for k, x in [('current', cur), ('previous', prev)])
        if not funds:
            raise ValueError('no verified managers: ' + str(excluded))
        save('manifest.json', dict(funds=funds, excluded=excluded))
        folder = cache / digest.hexdigest()
        if not folder.exists():
            stage.rename(folder)
    return dict(folder=str(folder.resolve()), period=end.isoformat(), updated=updated, excluded=excluded,
                managers=len(funds), checked_at=datetime.now(timezone.utc).isoformat())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--period')
    args = parser.parse_args()
    result = refresh(args.source, args.period)
    print(json.dumps(result))
