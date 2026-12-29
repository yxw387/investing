"""Run from repo root with python3 -m research.daily [--status]."""
import argparse
import fcntl
import gzip
import hashlib
from contextlib import closing
import json
import os
import sqlite3
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from research import overlap, refresh13f

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / 'work/research/daily'
SCREEN = ROOT / 'work/daily-screen/outputs'


def now():
    return datetime.now(timezone.utc).isoformat()


def latest(db):
    row = db.execute("SELECT payload FROM snapshots ORDER BY id DESC LIMIT 1").fetchone()
    return json.loads(row[0]) if row else None


def transition(old, new):
    """Only compare candidates with stable manager coverage and security identity."""
    def pairs(report):
        return {r['symbol']: r['cusip'] for r in report['results']}
    def selected(report):
        return {r['symbol'] for r in report['results'] if r['both']}
    result = dict(baseline=not old, current=sorted(selected(new)), entered=[], exited=[], review=[])
    if not old:
        return result
    if new['date'] < old['date'] or new['period'] < old['period']:
        raise ValueError('Regressed date or quarter')
    if any(new[k] < old[k] * .95 for k in ('universe', 'matched')):
        raise ValueError('Coverage fell by more than 5%')
    before, after = pairs(old), pairs(new)
    for symbol in sorted(selected(old) | selected(new)):
        if symbol in selected(old) & selected(new) and before[symbol] == after[symbol]:
            continue
        if old['managers'] != new['managers'] or before.get(symbol) != after.get(symbol):
            result['review'].append(symbol)
        else:
            result['entered' if symbol in selected(new) else 'exited'].append(symbol)
    return result


def publish(db, report):
    old = latest(db)
    if not report['results'] or report['universe'] < 470 or len(report['managers']) < 30:
        raise ValueError('Insufficient US or 13F coverage')
    report['matched'] = len(report['results'])
    if report['matched'] < report['universe'] * .6:
        raise ValueError('Less than 60% of US screen matched')
    if old == report:
        return dict(duplicate=True, current=transition(None, report)['current'])
    delta = transition(old, report)
    db.execute('INSERT INTO snapshots(created,payload,delta) VALUES(?,?,?)',
               (now(), json.dumps(report, ensure_ascii=False), json.dumps(delta)))
    return delta


def mapping():
    from research.identifiers import SPY_URL, load_spy
    with TemporaryDirectory(dir=STATE) as tmp:
        path = Path(tmp) / 'spy.xlsx'
        subprocess.run(['curl', '-fsSL', '--proto', '=https', '--max-time', '45',
                        '--retry', '2', '--max-filesize', '10000000', '-o', str(path), SPY_URL],
                       check=True)
        ids = load_spy(path)
        if not 0 <= (date.today() - date.fromisoformat(ids['as_of'])).days <= 10:
            raise ValueError('Stale or future SPY identifiers')
        path.replace(STATE / (ids['as_of'] + '-' + hashlib.sha256(path.read_bytes()).hexdigest() + '.xlsx'))
        return ids


def update_screen(args, info):
    if not args.reuse_screen:
        cmd = [sys.executable, 'outputs/refresh.py']
        if args.cache_dir:
            cmd.extend(['--cached', '--cache-dir', str(args.cache_dir.resolve())])
        elif not os.getenv('SEC_USER_AGENT', '').strip():
            cmd.append('--quotes-only')
        for attempt in range(2):
            info['attempts'] = attempt + 1
            try:
                subprocess.run(cmd, check=True, cwd=ROOT, stdout=sys.stderr)
                break
            except subprocess.CalledProcessError:
                if attempt:
                    raise
                time.sleep(30)


def run(args, info):
    source = args.source
    if not source:
        raise ValueError('Set WHALE_DATA or --source')
    update_screen(args, info)
    if os.getenv('SEC_USER_AGENT', '').strip() and not args.local:
        sync = refresh13f.refresh(source)
        source = Path(sync.pop('folder'))
        info['sec'] = sync
        period = sync['period']
    else:
        manifest = overlap.read(source / 'manifest.json')
        period = max(f['current']['period'] for f in manifest['funds'])
        info['sec'] = dict(mode='local only', as_of=manifest.get('asOf'))
    if period < refresh13f.previous(date.today() - timedelta(days=44)).isoformat():
        raise ValueError('13F quarter overdue')
    ids = mapping()
    data = overlap.collect(source, period, identifiers=ids)
    with (SCREEN.parent / '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_SH)
        info['screen'] = overlap.read(SCREEN / 'refresh.json')
        screen = SCREEN / 'screen.csv'
        with screen.open(encoding='utf-8-sig', newline='') as f:
            report = overlap.cross(data, f)
        raw = screen.read_bytes()
        report['screen_hash'] = hashlib.sha256(raw).hexdigest()
        if report['screen_hash'] != info['screen']['screen_hash']:
            raise ValueError('Screen checksum mismatch')
        archive = STATE / (report['screen_hash'] + '.csv.gz')
        if not archive.exists():
            with TemporaryDirectory(dir=STATE) as tmp:
                path = Path(tmp) / archive.name
                path.write_bytes(gzip.compress(raw))
                path.replace(archive)
    when = date.fromisoformat(report['date'])
    if not 0 <= (date.today() - when).days <= 5 or report['date'] != info['screen']['dates']['US']:
        raise ValueError('Screen stale, inconsistent or future dated')
    report.update(managers=sorted(int(cik) for cik in data['manager_ciks']),
                  filings=data['funds'], sec_excluded=info['sec'].get('excluded', []))
    if (date.today() - when).days > 3:
        info['warning'] = 'Check market holidays and last close'
    info.update(date=report['date'], period=period, universe=report['universe'],
                matched=len(report['results']), managers=len(data['funds']),
                excluded=data['skipped'], missing=report['missing_positions'], mapping_date=ids['as_of'])
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=os.getenv('WHALE_DATA'))
    p.add_argument('--local', action='store_true', help='Read existing 13F only')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--cache-dir', type=Path, help='Recalculate from another scan')
    mode.add_argument('--reuse-screen', action='store_true')
    mode.add_argument('--history', action='store_true')
    mode.add_argument('--status', action='store_true')
    mode.add_argument('--report', action='store_true')
    args = p.parse_args()
    STATE.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(STATE / 'daily.sqlite')) as db:
        return execute(args, db)


def execute(args, db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY, created TEXT, payload TEXT, delta TEXT);
    CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, started TEXT, ended TEXT, status TEXT, details TEXT);
    """)
    if args.history:
        rows = db.execute('SELECT id,created,delta FROM snapshots ORDER BY id DESC LIMIT 30')
        print(json.dumps([dict(id=i, created=t, changes=json.loads(d)) for i,t,d in rows]))
        return 0
    if args.status:
        week = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        counts = dict(db.execute('SELECT status,count(*) FROM runs WHERE started>=? GROUP BY status', (week,)))
        row = db.execute('SELECT started,ended,status,details FROM runs ORDER BY id DESC LIMIT 1').fetchone()
        success = db.execute("SELECT max(ended) FROM runs WHERE status='ok'").fetchone()[0]
        print(json.dumps(dict(last_success=success, last_7_days=counts, latest=dict(started=row[0], ended=row[1],
              status=row[2], details=json.loads(row[3])) if row else None), ensure_ascii=False))
        return 0
    if args.report:
        print(json.dumps(latest(db), ensure_ascii=False, indent=2))
        return 0
    with (STATE / '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with db:
            db.execute("UPDATE runs SET status='interrupted' WHERE status='running'")
            key = db.execute("INSERT INTO runs(started,status,details) VALUES(?,'running','{}')", (now(),)).lastrowid
        info = {}
        try:
            report = run(args, info)
            with db:
                info['changes'] = publish(db, report)
                db.execute("UPDATE runs SET ended=?,status='ok',details=? WHERE id=?", (now(), json.dumps(info), key))
        except Exception as exc:
            info['error'] = type(exc).__name__ + ': ' + str(exc)
            agent = os.getenv('SEC_USER_AGENT')
            if agent:
                info['error'] = info['error'].replace(agent, '[redacted]')
            info['error'] = info['error'][:350]
            with db:
                db.execute("UPDATE runs SET ended=?,status='failed',details=? WHERE id=?", (now(), json.dumps(info), key))
            print(json.dumps(info), file=sys.stderr)
            return 1
        print(json.dumps(info, ensure_ascii=False))
        return 0


if __name__ == '__main__':
    sys.exit(main())
