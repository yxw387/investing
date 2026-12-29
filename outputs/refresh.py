"""Refresh the daily screen without writing into a user's dashboard.

Live builds require SEC_USER_AGENT. For US only, --quotes-only updates
Finviz/Yahoo against a local financial snapshot and fills missing DCF statements. --cached only
recalculates. --cache-dir seeds these two modes from an existing work/ tree.
"""
import argparse
import csv
from datetime import date, datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import prices
import watchlist

HERE = Path(__file__).resolve().parent
DAILY = HERE.parent / 'work' / 'daily-screen'
SNAPSHOT = ('prices', 'quality', 'history', 'events', 'spread', 'banks', 'stable')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def check_close(rows, targets, previous):
    dates = {}
    for market, target in targets.items():
        days = {r['date'] for r in rows if r['market'] == market}
        if len(days) != 1:
            raise ValueError(f'{market}: missing or mixed close dates')
        day = days.pop()
        if not 0 <= (target - date.fromisoformat(day)).days <= 4 or day < previous.get(market, ''):
            raise ValueError(f'{market}: stale, future or regressed close {day}, target {target}')
        dates[market] = day
    return dates


def check_identity(seed, latest):
    ciks = {r['symbol']: r.get('cik') for r in seed}
    for row in latest:
        symbol = row['symbol']
        if symbol in ciks and ciks[symbol] != row.get('cik'):
            raise ValueError(f'{symbol}: CIK changed, refresh fundamentals before reusing history')


def snapshot_day(source, seed, target):
    # Keep the original seed close across successive quote refreshes.
    # File age is an independent cache guard, never a filing date.
    days = {date.fromisoformat(row['date']) for row in seed}
    if len(days) != 1 or max(days) > target:
        raise ValueError('Missing, mixed or future seed prices')
    manifest = source / 'snapshot.json'
    if manifest.exists():
        metadata = read(manifest)
        original = date.fromisoformat(metadata.get('seed_price_date') or metadata['financial_snapshot'])
        if original > min(days):
            raise ValueError('Seed date postdates cached prices')
        days.add(original)
    seed_day = min(days).isoformat()
    for name in ('history', 'events', 'spread', 'banks', 'stable'):
        stamp = (source / (name + '.json')).stat().st_mtime
        days.add(datetime.fromtimestamp(stamp, timezone.utc).date())
    if (target - min(days)).days > 14:
        raise ValueError('Financial snapshot too old; run a live refresh')
    return seed_day


def refresh(root, args):
    cached = args.quotes_only or args.cached
    if not cached and not os.getenv('SEC_USER_AGENT', '').strip():
        raise ValueError('Live refresh requires SEC_USER_AGENT')
    cache = DAILY / 'work'
    published = DAILY / 'outputs'
    work, scripts = root / 'work', root / 'outputs'
    for folder in (work, scripts, cache, published):
        folder.mkdir(exist_ok=True)
    for pattern in ('*.py', '*.js', 'template.html', 'damodaran_betas.json', 'notes.json'):
        for path in HERE.glob(pattern):
            if path.name != 'annual.js':
                shutil.copy2(path, scripts)
    shutil.copytree(HERE / 'data', scripts / 'data')
    watch = watchlist.WATCHLIST if watchlist.WATCHLIST.exists() else watchlist.COVERAGE
    if watch.exists():
        shutil.copy2(watch, scripts / 'watchlist.txt')

    # Share only download caches between attempts. Aggregate files and
    # dashboard outputs stay private until run.py and the freshness gate pass.
    for name in ('prices', 'histsec', 'bank', 'dcf', 'asia', 'spread'):
        folder = cache / name
        folder.mkdir(exist_ok=True)
        (work / name).symlink_to(folder, target_is_directory=True)
    hour = datetime.now(timezone.utc).strftime('%Y%m%d-%H')
    for path in cache.glob(f'finviz-{hour}-*.json'):
        shutil.copy2(path, work)
    previous = read(published / 'refresh.json') if (published / 'refresh.json').exists() else {}
    if cached:
        default = cache if (cache / 'prices.json').exists() else HERE.parent / 'work'
        source = (args.cache_dir or default).resolve()
        seed = read(source / 'prices.json')
        seed_day = snapshot_day(source, seed, prices.LAST)
        old_seed = previous.get('seed_price_date') or previous.get('financial_snapshot', '')
        if source == cache and old_seed and not (source / 'snapshot.json').exists():
            seed_day = min(seed_day, old_seed)
            if (prices.LAST - date.fromisoformat(seed_day)).days > 14:
                raise ValueError('Seed date too old; run a live refresh')
        if seed_day < old_seed:
            raise ValueError('Seed date would regress')
        for name in SNAPSHOT:
            shutil.copy2(source / (name + '.json'), work)
        if source != cache and (source / 'dcf').is_dir():
            for path in (source / 'dcf').iterdir():
                dest = cache / 'dcf' / path.name
                if path.is_file() and (not dest.exists() or path.stat().st_mtime > dest.stat().st_mtime):
                    shutil.copy2(path, dest)

    def run(name, *options):
        subprocess.run([sys.executable, str(scripts / name), *options], cwd=root,
                       check=True, stdout=sys.stderr)

    try:
        if args.quotes_only:
            run('quality.py')
            run('prices.py')
            check_identity(seed, read(work / 'prices.json'))
        options = ['--cached'] if cached else []
        if args.quotes_only:
            options.append('--fill-dcf')
        run('run.py', '--markets', args.markets, *options)
    finally:
        for path in work.glob('finviz-*.json'):
            path.replace(cache / path.name)

    with (scripts / 'screen.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f, strict=True))
    dates = check_close(rows, {'US': prices.LAST}, previous.get('dates', {}))
    report = dict(mode='quotes-only' if args.quotes_only else 'cached' if cached else 'live',
                  dates=dates, rows=len(rows), alpha=sum(r['alpha'] == 'True' for r in rows),
                  selected=sum(r['selected'] == 'True' for r in rows),
                  dcf_missing=[r['symbol'] for r in rows if r.get('dcf_error')],
                  missing_watch=sorted(watchlist.symbols('US') - {r['symbol'] for r in rows}),
                  screen_hash=hashlib.sha256((scripts / 'screen.csv').read_bytes()).hexdigest(),
                  seed_price_date=seed_day if cached else dates.get('US'),
                  completed_at=datetime.now(timezone.utc).isoformat())
    (scripts / 'refresh.json').write_text(json.dumps(report, indent=2) + '\n')
    (work / 'snapshot.json').write_text(json.dumps({'seed_price_date': report['seed_price_date']}))
    for path in work.glob('*.json'):
        path.replace(cache / path.name)
    for path in [*scripts.glob('*.csv'), scripts / 'annual.js', scripts / 'index.html', scripts / 'refresh.json']:
        path.replace(published / path.name)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--markets', choices=['US'], default='US')
    parser.add_argument('--cache-dir', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--cached', action='store_true')
    mode.add_argument('--quotes-only', action='store_true')
    args = parser.parse_args()
    DAILY.mkdir(exist_ok=True, parents=True)
    with (DAILY / '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with TemporaryDirectory(dir=DAILY) as tmp:
            print(json.dumps(refresh(Path(tmp), args)))


if __name__ == '__main__':
    main()
