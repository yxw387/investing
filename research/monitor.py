"""Poll recent SEC submissions. Private data stays under work/research."""
import argparse
import json
import os
import re
import sqlite3
import sys
from datetime import date
from pathlib import Path
from urllib.parse import quote

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "outputs"))
import events
import watchlist

FORMS = {"8-K", "10-Q", "10-K", "6-K", "20-F", "40-F", "13F-HR"}
ROOT = BASE / "work" / "research"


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
        if not doc or '..' in doc or doc.startswith('/'):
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
        with db:
            cur = db.execute("UPDATE filings SET state='reviewed' WHERE accession=? AND state='pending'",
                             (args.ack,))
            if cur.rowcount != 1:
                raise SystemExit("expected a single pending filing")
    elif not args.list:
        if args.fixtures:
            companies = {p.stem[3:]: p.stem[3:] for p in args.fixtures.glob("CIK*.json")}
            def fetch(cik):
                return json.loads((args.fixtures / f"CIK{cik:010d}.json").read_text())
        else:
            if not os.environ.get("SEC_USER_AGENT", "").strip():
                raise SystemExit("Set SEC_USER_AGENT with a project name and contact email")
            prices = BASE / "work" / "prices.json"
            mapping = {r["symbol"]: r.get("cik") for r in json.loads(prices.read_text())} if prices.exists() else {}
            companies = {s: mapping.get(s) for s in sorted(watchlist.symbols("US"))}
            extra = root / "companies.json"
            if extra.exists():
                companies.update(json.loads(extra.read_text(encoding="utf8")))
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
