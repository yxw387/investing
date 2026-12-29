"""Offline integrity checks for the screener export and annual SEC observations.

Usage: python3 outputs/validate.py [--csv FILE] [--history FILE] [--min-rows N]
Exit status 1 means an integrity error. Warnings call for review, not rejection.
"""
import argparse
from collections import Counter
import csv
from datetime import date
import json
import math
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
FIELDS = set("symbol date price r30 r90 dd52 drop deep group score years cycle selected reason".split())
GROUPS = {"优质复利", "周期股", "困境反转", "待核验"}


def numeric(x):
    if isinstance(x, bool) or not isinstance(x, (str, int, float)):
        return None
    try:
        value = float(x)
    except (ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def day(x):
    try:
        return date.fromisoformat(x)
    except (ValueError, TypeError):
        return None


def validate(rows, history, min_rows=470):
    errors, warnings = [], []
    if not rows or not isinstance(history, dict):
        return ["Empty CSV or invalid history mapping"], []
    missing = FIELDS - set(rows[0])
    if missing:
        return [f"Missing CSV fields {sorted(missing)}"], []
    if len(rows) < min_rows:
        errors.append(f"Unexpectedly small universe ({len(rows)})")
    for market in {r.get('market','US') for r in rows}:
        marketrows=[r for r in rows if r.get('market','US')==market]
        sessions={day(r.get('date')) for r in marketrows}
        if len(sessions)!=1 or None in sessions or next(iter(sessions)).weekday()>=5:
            errors.append(f"{market} inconsistent or invalid close dates")
        if any(r.get('currency','USD')!={'US':'USD','CN':'CNY','HK':'HKD'}.get(market) for r in marketrows):
            errors.append(f"{market} incorrect currency")
    if not history or not any(history.values()):
        errors.append("No annual observations")
    if sum(bool(history.get(r.get("symbol"))) for r in rows) < 0.8 * len(rows):
        errors.append("Annual history coverage below 80%")
    if len({r.get("symbol") for r in rows}) != len(rows):
        errors.append("Duplicate symbols")
    counts = Counter()
    for r in rows:
        asof = day(r.get("date"))
        sym = r.get("symbol")
        if not sym or None in r or any(r.get(k) is None for k in FIELDS):
            errors.append(f"{sym}: incomplete or malformed row")
            continue
        if r.get('pb') or r.get('bvps'):
            pb, bvps, price = (numeric(r.get(key)) for key in ('pb', 'bvps', 'price'))
            if None in (pb, bvps, price) or bvps <= 0 or not math.isclose(pb, price / bvps):
                errors.append(f'{sym}: inconsistent price to book')
        if 'blue_group' in r:
            for ret,cost,diff in [('roe','ke','equity_spread'),('roic_used','wacc','spread')]:
                a,b,c=[numeric(r.get(f)) for f in (ret,cost,diff)]
                if a is not None and b is not None:
                    if c is None or abs(a-b-c)>1e-8:errors.append(f"{sym}: incorrect {diff}")
                elif c is not None:errors.append(f"{sym}: missing inputs for {diff}")
            if r['blue_group']=='金融蓝筹' and r.get('wacc'):errors.append(f"{sym}: financial WACC")
            if r.get('industry')=='Electric Utilities' and r.get('market')!='US' and sym!='000301.SZ':
                if int(r['years'])<4 or int(r['roic_years'])<4 or not r.get('op_margin'):
                    warnings.append(f"{sym}: incomplete electricity data")
            for keys in [('blue_bear','blue_base','blue_bull'),('dcf_bear','dcf','dcf_bull')]:
                lo,mid,hi=[numeric(r.get(f)) for f in keys]
                if any(r.get(k) for k in keys) and (None in (lo,mid,hi) or not 0<=lo<=mid<=hi or mid<=0):
                    errors.append(f"{sym}: incorrect scenarios {keys}")
            base=numeric(r.get('blue_base'))
            passed=r.get('blue_qualified')=='True'
            if passed and not base:warnings.append(f"{sym}: missing blue chip valuation")
            if r.get('blue_discount')!=str(bool(passed and base and base>(numeric(r['price']) or 0))):
                errors.append(f"{sym}: invalid blue chip discount")
        values = {}
        for k in ("price", "r30", "r90", "dd52", "score", "years", "pe",
                  "roic", "fcf_yield", "debt_equity", "op_margin"):
            v = values[k] = numeric(r.get(k))
            if r.get(k) and v is None:
                errors.append(f"{sym}: invalid {k}")
        if (values["price"] or 0) <= 0:
            errors.append(f"{sym}: invalid price")
        for k in ("r30", "r90", "dd52"):
            v = values[k]
            if v is None:
                counts[k] += 1
            elif v <= -1 or (k == "dd52" and v > 1e-8):
                errors.append(f"{sym}: impossible {k}")
        drop = values["r30"] is not None and values["r30"] <= -0.2
        deep = values["dd52"] is not None and values["dd52"] <= -0.3
        quality=r["group"]=="优质复利"
        chosen = (drop or deep or (quality and values["dd52"] is not None and values["dd52"]<=-.10)) and r["group"] != "待核验"
        if r.get("quality_pool")!=str(quality) or bool(r.get("tier"))!=quality:
            errors.append(f"{sym}: compounder membership or tier mismatch")
        for k, expected in (("drop", drop), ("deep", deep), ("selected", chosen)):
            if r[k] != str(expected):
                errors.append(f"{sym}: {k} should be {expected}")
        if r["group"] not in GROUPS or r["cycle"] not in {"high", "medium", "low", "unknown"}:
            errors.append(f"{sym}: unknown group or cycle")
        if values["score"] is not None and not 0 <= values["score"] <= 100:
            errors.append(f"{sym}: score out of range")
        if r["group"] == "优质复利" and (values["score"] or 0) < 70:
            errors.append(f"{sym}: compounder below score threshold")
        if "alpha_score" in r:
            alpha_score = numeric(r.get("alpha_score"))
            if r.get("alpha_score") not in ("", None) and (alpha_score is None or not 0 <= alpha_score <= 100):
                errors.append(f"{sym}: 捡垃圾分超出范围")
            if r.get("alpha") == "True" and (alpha_score or 0) < 50:
                errors.append(f"{sym}: 捡垃圾分数低于门槛")
            if r.get("alpha") == "True" and r.get("cycle_trap") == "True":
                errors.append(f"{sym}: 周期陷阱被标为捡垃圾")
            implied = numeric(r.get("implied_g"))
            if r.get("implied_g") not in ("", None) and implied is None:
                errors.append(f"{sym}: invalid implied growth")
        if r["group"] == "周期股" and r["cycle"] != "high":
            errors.append(f"{sym}: cyclical with no high cycle exposure")
        if r.get("sector") in {"Financials", "Financial Services", "Real Estate"} and (
                r["group"] != "待核验" or values["score"] is not None):
            errors.append(f"{sym}: unsupported sector scored or classified")
        if chosen and not r["reason"].strip():
            errors.append(f"{sym}: selected without explanation")
        records = history.get(sym, [])
        if not isinstance(records, list):
            errors.append(f"{sym}: annual observations not a list")
            continue
        years = values["years"]
        if years is None or not years.is_integer() or not 0 <= years <= min(10, len(records)):
            errors.append(f"{sym}: years={years}, available={len(records)}")
        if values["score"] is not None and (years or 0) < 5:
            errors.append(f"{sym}: score with fewer than five years")
        if chosen and not records:
            warnings.append(f"{sym}: selected without annual observations")
        seen, usable = set(), []
        for rec in records:
            if not isinstance(rec, dict):
                errors.append(f"{sym}: malformed annual record")
                continue
            year, end = rec.get("year"), day(rec.get("end"))
            if not isinstance(year, int) or year in seen or not end or (asof and end > asof):
                errors.append(f"{sym}: duplicate year or invalid annual period {year}, {end}")
                continue
            seen.add(year)
            if (numeric(rec.get("revenue")) or 0) > 0 and numeric(rec.get("op")) is not None:
                usable.append(rec)
            for k in ("revenue", "op", "fcf", "capex", "roic"):
                if rec.get(k) is None:
                    continue
                v = numeric(rec[k])
                if v is None:
                    errors.append(f"{sym}: invalid {k} in {year}")
                elif k == "capex" and v < 0:
                    warnings.append(f"{sym}: negative capex in {year}")
                elif k == "roic" and abs(v) > 3:
                    warnings.append(f"{sym}: unusually large ROIC in {year}")
        if years != len(usable):
            errors.append(f"{sym}: CSV years differ from usable operating histories")
        roi = [numeric(rec.get("roic")) for rec in usable if numeric(rec.get("roic")) is not None]
        fcf = [numeric(rec.get("fcf")) for rec in usable if numeric(rec.get("fcf")) is not None]
        for field, actual in (("roic_years", len(roi)), ("fcf_years", len(fcf)),
                              ("positive_fcf", sum(x > 0 for x in fcf))):
            if field in r and numeric(r[field]) != actual:
                errors.append(f"{sym}: inconsistent {field}")
        if usable:
            margins = [numeric(rec["op"]) / numeric(rec["revenue"]) for rec in usable]
            for field, source in (("median_margin", margins), ("median_roic", roi)):
                if r.get(field) and (not source or numeric(r[field]) is None or
                                    not math.isclose(numeric(r[field]), median(source), abs_tol=1e-8)):
                    errors.append(f"{sym}: inconsistent {field}")
            if values["score"] is not None and min(len(roi), len(fcf)) < 5:
                errors.append(f"{sym}: too few ROIC or FCF observations for score")
    for k, n in counts.items():
        if n > 0.1 * len(rows):
            errors.append(f"Missing {k} for {n} symbols")
    return errors, warnings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=HERE / "screen.csv")
    parser.add_argument("--history", type=Path, default=HERE.parent / "work" / "combined.json")
    parser.add_argument("--min-rows", type=int, default=470)
    args = parser.parse_args()
    try:
        with args.csv.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f, strict=True)
            rows = list(reader)
        history = json.loads(args.history.read_text(encoding="utf-8-sig"))
        errors, warnings = validate(rows, history, min_rows=args.min_rows)
    except (OSError, ValueError, csv.Error) as e:
        print(str(e), file=sys.stderr)
        return 1
    print(f"Rows {len(rows)}, selected {sum(r.get('selected') == 'True' for r in rows)}, "
          f"errors {len(errors)}, warnings {len(warnings)}")
    for kind, notes in (("ERROR", errors), ("WARN", warnings)):
        for note in notes[:30]:
            print(kind, note)
        if len(notes) > 30:
            print(f"... {len(notes) - 30} more {kind}")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
