"""Collect recent SEC filings for S&P 500 drawdown candidates (stdlib only).

Run after prices.py. Set SEC_USER_AGENT to your project name and contact
when available. The feed is live, not a point-in-time backtesting dataset.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import sys
from threading import Lock
import time
from urllib.parse import quote
from urllib.request import Request, urlopen

WORK = Path(__file__).resolve().parent.parent / "work"
USER_AGENT = os.environ.get("SEC_USER_AGENT", "Contrarian screening research (investor research tool)")
LOCK = Lock()
NEXT = 0.0
# Verified via SEC EDGAR. Extra names outside the index may provide a CIK in prices.json.
EXTRA_CIK = {}


def candidates(rows, quality=(), extra=()):
    selected = {}
    for metric, count in (("r30", 35), ("dd52", 25)):
        usable = [r for r in rows if isinstance(r.get(metric), (int, float)) and math.isfinite(r[metric])]
        for row in sorted(usable, key=lambda x: x[metric])[:count]:
            selected[row["symbol"]] = row.get("cik")
    # A wider screen than the dashboard's two financial filters covers both.
    by_symbol = {r["symbol"]: r for r in quality}
    for row in rows:
        f = by_symbol.get(row["symbol"], {})
        if ((row.get("r30") or 0) <= -0.20 or (row.get("dd52") or 0) <= -0.30):
            if (f.get("fcf_yield") or 0) >= 0.05 and (f.get("roic") or 0) >= 0.10:
                selected[row["symbol"]] = row.get("cik")
    watch = Path(__file__).with_name("watchlist.txt")
    if watch.exists():
        symbols = {s.split("#")[0].strip().upper().replace(".", "-") for s in watch.read_text(encoding="utf-8").splitlines()}
        for r in rows:
            if r["symbol"] in symbols:
                selected[r["symbol"]] = r.get("cik")
    if extra:
        by_symbol = {r["symbol"]: r.get("cik") for r in rows}
        for raw in extra:
            symbol = raw.strip().upper().replace(".", "-")
            if by_symbol.get(symbol) or symbol in EXTRA_CIK:
                selected[symbol] = by_symbol.get(symbol)
            else:
                print(f"SEC: no CIK for extra ticker {symbol!r}", file=sys.stderr)
    return {s: c or EXTRA_CIK.get(s) for s, c in selected.items()}


def get_submissions(cik):
    global NEXT
    url = f"https://data.sec.gov/submissions/CIK{cik:010d}.json"
    for attempt in range(3):
        with LOCK:
            time.sleep(max(0, NEXT - time.monotonic()))
            NEXT = time.monotonic() + 0.25
        try:
            with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=12) as response:
                data = json.load(response)
            if int(data["cik"]) != cik:
                raise ValueError("CIK mismatch")
            return data
        except (OSError, ValueError, KeyError) as exc:
            if attempt == 2 or getattr(exc, "code", None) in (403, 404):
                raise
            time.sleep((5 if getattr(exc, "code", None) == 429 else 1) * 2**attempt)


def filings(data):
    cik = int(data["cik"])
    recent = data["filings"]["recent"]
    left = {"8-K": 5, "10-Q": 1, "10-K": 1, "6-K": 5, "20-F": 1, "40-F": 1}
    result = []
    for i in sorted(range(len(recent["form"])), key=recent["filingDate"].__getitem__, reverse=True):
        form = recent["form"][i]
        if not left.get(form):
            continue
        doc = recent["primaryDocument"][i]
        if not doc:
            continue
        acc = recent["accessionNumber"][i].replace("-", "")
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{quote(doc)}"
        result.append(dict(date=recent["filingDate"][i], form=form, url=url, items=recent["items"][i] or ""))
        left[form] -= 1
    return result


def fetch_one(cik):
    try:
        return filings(get_submissions(int(cik)))
    except (ValueError, OSError, KeyError, IndexError, TypeError) as exc:
        print(f"SEC CIK {cik}: {exc}", file=sys.stderr)
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=WORK / "prices.json")
    parser.add_argument("--output", type=Path, default=WORK / "events.json")
    parser.add_argument("--extra", type=Path, help="JSON list of extra tickers in prices.json")
    args = parser.parse_args()
    qpath = args.input.with_name("quality.json")
    quality = json.loads(qpath.read_text(encoding="utf-8")) if qpath.exists() else []
    extra = json.loads(args.extra.read_text(encoding="utf-8-sig")) if args.extra else []
    if not isinstance(extra, list) or any(not isinstance(s, str) or not s.strip() for s in extra):
        parser.error("--extra must be a JSON array of non-empty ticker strings")
    selected = candidates(json.loads(args.input.read_text(encoding="utf-8")), quality, extra)
    if not selected:
        raise SystemExit("No usable prices")
    ciks = list(dict.fromkeys(selected.values()))
    with ThreadPoolExecutor(max_workers=4) as pool:
        by_cik = dict(zip(ciks, pool.map(fetch_one, ciks)))
    result = {s: by_cik[c] for s, c in selected.items() if by_cik[c] is not None}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.output.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(args.output)
    print(f"SEC: {len(result)}/{len(selected)} symbols retrieved, {sum(map(len, result.values()))} filings")
    if not result:
        raise SystemExit("SEC unavailable")


if __name__ == "__main__":
    main()
