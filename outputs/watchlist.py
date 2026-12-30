"""Parse watchlist.txt into market-aware symbols."""
from __future__ import annotations

import re
from pathlib import Path

WATCHLIST = Path(__file__).with_name("watchlist.txt")


COVERAGE = WATCHLIST.parents[1] / "research" / "coverage" / "watchlist.txt"


def parse_symbol(raw: str) -> dict | None:
    text = raw.split("#")[0].strip().upper()
    if not text:
        return None
    if text.endswith(".HK"):
        code = text[:-3]
        if not code.isdigit():
            return None
        return {"symbol": str(int(code)).zfill(4) + ".HK", "market": "HK", "currency": "HKD"}
    if text.endswith(".SS") or text.endswith(".SZ"):
        code = text[:-3]
        if not code.isdigit():
            return None
        suffix = text[-2:]
        return {"symbol": code.zfill(6) + "." + suffix, "market": "CN", "currency": "CNY"}
    symbol = text.replace(".", "-")
    if not re.fullmatch(r"[A-Z0-9-]+", symbol):
        return None
    return {"symbol": symbol, "market": "US", "currency": "USD"}


def load(path: Path | None = None) -> list[dict]:
    source = path if path is not None else (WATCHLIST if WATCHLIST.exists() else COVERAGE)
    if not source.exists():
        return []
    rows = []
    seen = set()
    for line in source.read_text(encoding="utf-8").splitlines():
        item = parse_symbol(line)
        if item and item["symbol"] not in seen:
            seen.add(item["symbol"])
            rows.append(item)
    return rows


def symbols(market: str | None = None) -> set[str]:
    return {row["symbol"] for row in load() if market is None or row["market"] == market}
