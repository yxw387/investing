"""Poll recent SEC submissions. Private data stays under work/research."""
import argparse
import json
import os
import re
import sqlite3
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "outputs"))
import events
import watchlist

FORMS = {"8-K", "10-Q", "10-K", "6-K", "20-F", "40-F", "13F-HR"}
ROOT = BASE / "work" / "research"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
OVERRIDES = BASE / "outputs" / "data" / "sec_overrides.json"


def extract(data, cik):
    if int(data["cik"]) != cik:
        raise ValueError("CIK mismatch")
    recent = data["filings"]["recent"]
    columns = [recent[k] for k in ("form", "accessionNumber", "filingDate", "primaryDocument")]
    if not all(isinstance(c, list) and c for c in columns):
        raise ValueError("missing recent submissions")
    seen = set()
    for form, accession, filed, doc in zip(*columns, strict=True):
        if form.removesuffix("/A") not in FORMS:
            continue
        date.fromisoformat(filed)
        if not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession) or accession in seen:
            raise ValueError("bad or repeated accession")
        if not doc:
            continue
        if ".." in str(doc) or str(doc).startswith("/"):
            raise ValueError("bad document")
        seen.add(accession)
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{quote(doc)}"
        yield accession, filed, form, url


def poll(db, companies, fetch):
    failures = {}
    added = 0
    for symbol, raw in companies.items():
        try:
            cik = int(raw or 0)
            if not 0 < cik < 10**10:
                raise ValueError("missing or invalid CIK")
            rows = list(extract(fetch(cik), cik))
            baseline = not db.execute("SELECT 1 FROM baseline WHERE cik=?", (cik,)).fetchone()
            with db:
                for acc, filed, form, url in rows:
                    state = "baseline" if baseline else "pending"
                    cur = db.execute("INSERT OR IGNORE INTO filings VALUES (?,?,?,?,?,?,?)",
                                     (cik, acc, symbol, filed, form, url, state))
                    if not baseline:
                        added += cur.rowcount
                db.execute("INSERT OR IGNORE INTO baseline VALUES (?)", (cik,))
        except (OSError, KeyError, ValueError, TypeError, AttributeError) as exc:
            failures[symbol] = str(exc)
    return added, failures


def connect(path):
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS baseline(cik INTEGER PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS filings(
          cik INTEGER, accession TEXT, symbol TEXT, filed TEXT, form TEXT,
          url TEXT, state TEXT, PRIMARY KEY(cik,accession));
    """)
    return db


def ticker_key(symbol):
    return str(symbol or "").upper().replace(".", "-")


def ticker_map(payload):
    rows = payload.values() if isinstance(payload, dict) else payload
    mapping = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        ticker = ticker_key(row.get("ticker"))
        cik = row.get("cik_str", row.get("cik"))
        if ticker and cik:
            mapping[ticker] = int(cik)
    return mapping


def load_overrides(path=OVERRIDES):
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {ticker_key(symbol): int(cik) for symbol, cik in (data.get("extra_cik") or {}).items()}


def fetch_company_tickers():
    for attempt in range(3):
        with events.LOCK:
            time.sleep(max(0, events.NEXT - time.monotonic()))
            events.NEXT = time.monotonic() + 0.25
        try:
            request = Request(TICKERS_URL, headers={"User-Agent": events.USER_AGENT})
            with urlopen(request, timeout=12) as response:
                return json.load(response)
        except (OSError, ValueError, KeyError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def load_company_tickers(cache, fetch=fetch_company_tickers):
    if cache.exists() and time.time() - cache.stat().st_mtime < 86400:
        payload = json.loads(cache.read_text(encoding="utf-8"))
    else:
        payload = fetch()
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(payload), encoding="utf-8")
    return ticker_map(payload)


def resolve_cik(symbol, prices=None, overrides=None, tickers=None):
    key = ticker_key(symbol)
    for source in (prices or {}, overrides or {}, tickers or {}):
        raw = source.get(symbol, source.get(key))
        try:
            cik = int(raw or 0)
        except (TypeError, ValueError):
            continue
        if 0 < cik < 10**10:
            return cik
    return None


def resolve_companies(symbols, prices, overrides, manual, lookup):
    companies = {s: resolve_cik(s, prices, overrides) for s in sorted(symbols)}
    companies.update(manual)
    missing = [s for s, cik in companies.items() if cik is None and s not in manual]
    if missing:
        try:
            tickers = lookup()
        except (OSError, ValueError, TypeError) as exc:
            # poll() reports unresolved symbols and still processes known issuers.
            print(f"SEC ticker lookup failed: {exc}", file=sys.stderr)
        else:
            for symbol in missing:
                companies[symbol] = resolve_cik(symbol, tickers=tickers)
    return companies


def acknowledge(db, accession):
    with db:
        cur = db.execute(
            "UPDATE filings SET state='reviewed' WHERE accession=? AND state='pending'",
            (accession,),
        )
        if cur.rowcount:
            return cur.rowcount
        reviewed = db.execute(
            "SELECT 1 FROM filings WHERE accession=? AND state='reviewed'",
            (accession,),
        ).fetchone()
        if reviewed:
            return 0
    raise SystemExit("no matching filing")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--fixtures", type=Path, help="offline directory of CIK##########.json")
    mode.add_argument("--ack", help="mark one pending accession reviewed")
    mode.add_argument("--list", action="store_true", help="show pending filings offline")
    args = parser.parse_args()
    root = ROOT if not args.fixtures else args.fixtures / "sandbox"
    root.mkdir(parents=True, exist_ok=True)
    db = connect(root / "inbox.sqlite")
    errors = {}
    if args.ack:
        acknowledge(db, args.ack)
    elif not args.list:
        if args.fixtures:
            companies = {p.stem[3:]: p.stem[3:] for p in args.fixtures.glob("CIK*.json")}
            def fetch(cik):
                return json.loads((args.fixtures / f"CIK{cik:010d}.json").read_text())
        else:
            if not os.environ.get("SEC_USER_AGENT", "").strip():
                raise SystemExit("Set SEC_USER_AGENT with a project name and contact email")
            prices_path = BASE / "work" / "prices.json"
            prices = {r["symbol"]: r.get("cik") for r in json.loads(prices_path.read_text())} if prices_path.exists() else {}
            overrides = load_overrides()
            extra = root / "companies.json"
            manual = json.loads(extra.read_text(encoding="utf8")) if extra.exists() else {}
            companies = resolve_companies(
                watchlist.symbols("US"), prices, overrides, manual,
                lambda: load_company_tickers(root / "company_tickers.json"),
            )
            fetch = events.get_submissions
        if not companies:
            raise SystemExit("No issuers. See research/README.md")
        added, errors = poll(db, companies, fetch)
        print(f"New after baseline: {added}. Failed: {len(errors)}")
        for name, reason in errors.items():
            print(name, reason, file=sys.stderr)
    for row in db.execute("SELECT filed,symbol,form,accession,url FROM filings WHERE state='pending' ORDER BY filed DESC,accession"):
        print(*row)
    db.close()
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
