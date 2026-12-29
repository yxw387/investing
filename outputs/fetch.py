"""Shared HTTP fetch. StockAnalysis requests are globally throttled."""
from __future__ import annotations

import random
import subprocess
import threading
import time
from pathlib import Path

SA_WORKERS = threading.Semaphore(2)
SA_LOCK = threading.Lock()
SA_NEXT = 0.0
SA_PAUSE_UNTIL = 0.0
SA_INTERVAL = (0.5, 1.0)


class FetchError(ValueError):
    pass


def is_stockanalysis(url: str) -> bool:
    return "stockanalysis.com" in url


def _wait_stockanalysis() -> None:
    global SA_NEXT
    while True:
        with SA_LOCK:
            now = time.monotonic()
            wait = max(SA_NEXT, SA_PAUSE_UNTIL) - now
            if wait <= 0:
                SA_NEXT = now + random.uniform(*SA_INTERVAL)
                return
        time.sleep(min(wait, 0.25))


def _pause_stockanalysis(seconds: float) -> None:
    global SA_PAUSE_UNTIL
    with SA_LOCK:
        SA_PAUSE_UNTIL = max(SA_PAUSE_UNTIL, time.monotonic() + seconds)


def curl(url: str, timeout: int = 18, user_agent: str | None = None, payload: str | None = None) -> tuple[int, str]:
    args = ["curl", "-sS", "-L", "--compressed", "--max-time", str(timeout), "-w", "%{http_code}"]
    if user_agent:
        args += ["-A", user_agent]
    if payload is not None:
        args += ["-H", "Content-Type: application/json", "-d", payload]
    completed = subprocess.run(args + [url], capture_output=True)
    raw = completed.stdout
    if completed.returncode:
        detail = (completed.stderr or b"curl failed").decode()[:120]
        raise FetchError(f"curl {completed.returncode}: {detail}")
    if len(raw) < 3:
        raise FetchError((completed.stderr or b"empty response").decode()[:120])
    status = int(raw[-3:] or b"0")
    body = raw[:-3].decode("utf-8", "replace")
    return status, body


def fetch_text(
    url: str,
    path: Path | None = None,
    *,
    max_age: float | None = None,
    offline: bool = False,
    retry_missing: bool = False,
    timeout: int = 18,
    user_agent: str | None = None,
    payload: str | None = None,
    validator=None,
    attempts: int = 5,
) -> str:
    if path is not None and path.exists():
        age_ok = max_age is None or time.time() - path.stat().st_mtime < max_age
        if offline or age_ok or retry_missing:
            text = path.read_text(encoding="utf-8")
            if validator:
                validator(text)
            return text
    if offline:
        raise FetchError(f"missing cache {path}")

    last_error: Exception | None = None
    stockanalysis = is_stockanalysis(url)
    for attempt in range(attempts):
        try:
            if stockanalysis:
                with SA_WORKERS:
                    _wait_stockanalysis()
                    status, body = curl(url, timeout=timeout, user_agent=user_agent, payload=payload)
            else:
                status, body = curl(url, timeout=timeout, user_agent=user_agent, payload=payload)
            if status == 429 or status == 403:
                delay = min(32.0, (2 ** attempt) + random.uniform(0.2, 0.8))
                if stockanalysis:
                    _pause_stockanalysis(delay)
                time.sleep(delay)
                last_error = FetchError(f"{status} {url}")
                continue
            if status == 404:
                raise FetchError(f"404 {url}")
            if status != 200:
                raise FetchError(f"{status} {url}")
            if validator:
                validator(body)
            if path is not None:
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(path.suffix + ".tmp")
                tmp.write_text(body, encoding="utf-8")
                tmp.replace(path)
            return body
        except FetchError as exc:
            last_error = exc
            if str(exc).startswith("404"):
                raise
            if attempt + 1 < attempts:
                time.sleep(min(8.0, 1.5 ** attempt))
    raise FetchError(str(last_error) if last_error else f"fetch failed {url}")
