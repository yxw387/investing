"""Profiles and strict JSON shared by the CLI, replay and CI."""
import json
import math
from datetime import date, datetime, timezone
from hashlib import sha256

PROFILES = {
    'quick-screen': (),
    'initial-research': ('hypotheses', 'risks'),
    'deep-research': ('hypotheses', 'risks', 'changes', 'valuation'),
    'valuation': ('valuation',),
    'earnings-update': ('changes', 'earnings_period', 'comparison'),
    'thesis-review': ('hypotheses', 'risks', 'changes', 'previous_thesis'),
}
VERSION = '0.4.1'
JSON_REVIEW_CONTRACT = '0.4.0'  # unchanged JSON review payload
IDENTITY = ('ticker', 'company', 'cik', 'security', 'currency')
AGES = {'quarter': 155, 'annual': 460, 'ttm': 155, 'ytd': 155, 'instant': 155, 'price': 7}


def present(x):
    return isinstance(x, str) and x.strip().casefold() not in {'', 'unknown', 'n/a', 'tbd', '未知', '待补'}


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def day(value):
    if isinstance(value, str):
        try:
            d = date.fromisoformat(value)
            if d.isoformat() == value:
                return d
        except ValueError:
            pass
    return None


def today():
    return datetime.now(timezone.utc).date()


def load(path):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError('Duplicate JSON key')
        return obj
    obj = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=unique)
    json.dumps(obj, allow_nan=False)
    if not isinstance(obj, dict):
        raise ValueError('Expected a JSON object')
    return obj


def digest(record, profile, evidence):
    raw = json.dumps([JSON_REVIEW_CONTRACT, profile, record, evidence], sort_keys=True, allow_nan=False,
                     ensure_ascii=False, separators=(',', ':'))
    return sha256(raw.encode()).hexdigest()


def native(record):
    return 'model_input' in record and 'tool' in record


def check(key, ok, evidence, fix='', severity='Major'):
    status = {True:'PASS', False:'FAIL', None:'UNKNOWN', 'NA':'NA'}[ok]
    return dict(id=key, status=status, severity=severity, evidence=str(evidence),
                fix=fix if status in ('FAIL', 'UNKNOWN') else '')
