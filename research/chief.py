"""00: local read-only daily briefing over existing production queues."""
import argparse
from contextlib import closing
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import sqlite3

from .validation.inbox import digest
from .validation.workflow import inspect_record, owner_rows

ROOT = Path(__file__).resolve().parents[1]
ERRORS = (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, sqlite3.Error)


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def require(condition):
    if not condition:
        raise ValueError('invalid binding or schema')


def owner_items(work, source, entry):
    # Recompute, never display cached decisions from watchlist or thesis snapshots.
    run = Path(entry['output']).resolve()
    require(run.is_relative_to((work/'validation').resolve()))
    report = read(run/'report.json')
    require(report['environment'] == 'research' and report['decision'] == 'HUMAN REVIEW'
            and report['review_status'] == 'RECEIVED' and report['research_id'] == entry['research_id'])
    record, evidence, review = [read(run/(name+'.json')) for name in ('record','evidence','review')]
    result = inspect_record(record, evidence, False, report['profile'], str(source), review)[0]
    require(result['decision'] == 'HUMAN REVIEW' and result['review_status'] == 'RECEIVED'
            and result['digest'] == report['digest'] == entry['digest']
            and record['research_id'] == entry['research_id'] and digest(source) == entry['stamp'])
    items = owner_rows(record, review, result)
    require(items and items == read(run/'decisions.json'))
    return items


def brief(root, now, hours=72):
    work = root/'work'
    tasks, issues, decisions, dates = {}, [], [], {}
    cutoff = timedelta(hours=hours)

    def timestamp(name, value):
        age = now - datetime.fromisoformat(value.replace('Z', '+00:00'))
        dates[name] = value
        if not timedelta(0) <= age <= cutoff:
            issues.append(name+' 时间异常或过期，需刷新')

    def add(team, key, ticker, priority, status, action):
        require(priority in ('P0','P1','P2','P3') and all(
            isinstance(x, str) and x.strip() for x in (key, ticker, status, action)))
        task = tasks.setdefault(key, dict(id=key, ticker=ticker, priority=priority, steps=[]))
        require(task['ticker'] == ticker)
        task['priority'] = min(task['priority'], priority)
        step = dict(team=team, status=status, action=action)
        if step not in task['steps']:
            task['steps'].append(step)

    def monitor(price):
        name = '价格' if price else '假设'
        data = read(work/('watchlist/state.json' if price else 'thesis/snapshot.json'))
        timestamp(name, data['updated' if price else 'at'])
        if price and data.get('synced'):
            issues.append('价格仅完成索引，需刷新')
        if price:
            for ticker, info in data['companies'].items():
                if info.get('versions') and not info.get('quote'):
                    issues.append(ticker+' 行情未核实')
        for key, row in data['tasks' if price else 'jobs'].items():
            try:
                require(key == row['id'])
                if row['status'] == 'PASS':
                    continue
                if price:
                    action = row['day']+' '+row['action']
                else:
                    if row.get('fundamental_status') == 'PASS':
                        continue
                    causes = [c for c in row['causes'] if c != 'price']
                    if not causes and 'price' in row['causes']:
                        continue  # mirrored price job, watchlist owns its lifecycle
                    action = '核查原件与反证 ' + ' / '.join(
                        str(c.get('label') or c.get('thesis') or c.get('source') or key)
                        for c in causes)
                add('02' if price else '03', 'event/'+key, row['ticker'],
                    row['priority'], row['status'], action)
            except ERRORS:
                issues.append(name+'任务异常 '+key)

    def coverage():
        checks = read(work/'thesis/checks.json')
        require(isinstance(checks, list))
        latest = {}
        for row in checks:
            if row['source'] == 'SEC':
                ticker = row['issuer']
                if ticker not in latest or latest[ticker]['at'] < row['at']:
                    latest[ticker] = row
        lines = (root/'research/coverage/watchlist.txt').read_text().splitlines()
        tickers = {line.partition('#')[0].strip() for line in lines} - {''}
        require(tickers)
        for ticker in sorted(tickers):
            row = latest.get(ticker)
            if not row or row['ok'] != 1:
                issues.append(ticker+' SEC 未核实')
            else:
                timestamp('SEC '+ticker, row['at'])

    def validation():
        packages = read(work/'validation/inbox.json')['packages']
        for name, entry in sorted(packages.items()):
            try:
                require(Path(name).name == name and name not in ('.','..',''))
                source = work/'inbox'/name
                state = entry['decision']
                if state == 'BLOCKED':
                    add('04','validation/'+name,name,'P2',state,'定位验收阻塞并续办')
                    continue
                require(not source.is_symlink() and digest(source) == entry['stamp'])
                if state == 'HUMAN REVIEW':
                    for item in owner_items(work, source, entry):
                        if item not in decisions:
                            decisions.append(item)
                elif state == 'REVIEW_PENDING':
                    add('03','validation/'+name,name,'P1',state,'委派独立复核并复验')
                else:
                    require(state == 'PASS')
            except Exception as exc:
                issues.append('验收需重跑 '+name+' '+type(exc).__name__)
        for folder in sorted((work/'inbox').iterdir()):
            if folder.is_dir() and folder.name not in packages:
                issues.append('新材料待验收 '+folder.name)

    def scan():
        path = work/'research/daily/daily.sqlite'
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)) as db:
            last = db.execute('SELECT status FROM runs ORDER BY id DESC LIMIT 1').fetchone()
            if not last or last[0] != 'ok':
                issues.append('每日扫描未成功，暂不分派新候选')
                return
            created, raw = db.execute('SELECT created, delta FROM snapshots ORDER BY id DESC LIMIT 1').fetchone()
        before = len(issues)
        timestamp('筛选', created)
        if len(issues) != before:
            return
        delta = json.loads(raw)
        for field, team, action in [('entered','01','新增交叉候选，初筛'),
                                    ('review','04','核对证券和机构覆盖变化')]:
            require(isinstance(delta[field], list))
            for symbol in delta[field]:
                add(team, 'scan/'+created+'/'+symbol, symbol, 'P3', field, action)

    for name, fn in [('价格',lambda: monitor(True)), ('假设',lambda: monitor(False)),
                     ('SEC',coverage), ('验收',validation), ('筛选',scan)]:
        try:
            fn()
        except ERRORS as exc:
            issues.append(name+' 数据不可用 '+type(exc).__name__)
    ordered = sorted(tasks.values(), key=lambda t: (t['priority'], t['ticker'], t['id']))
    return dict(as_of=now.isoformat(), coverage='PARTIAL' if issues else 'OK',
                timestamps=dates, technical=issues, decisions=decisions, tasks=ordered)


def summary(data, limit):
    lines = ['00 今日研究 · '+data['coverage']+' · '+data['as_of'],
             '投资者待决 '+str(len(data['decisions']))]
    for item in data['decisions']:
        lines.append(f"- {item['company']} · {item['question']} · {item['urgency']} · {item['research_id']}")
    lines.append('Agent 待办 '+str(len(data['tasks'])))
    for i, task in enumerate(data['tasks']):
        if i >= limit and task['priority'] != 'P0':
            break
        steps = ' + '.join(f"{s['team']} {s['action']} ({s['status']})" for s in task['steps'])
        lines.append(f"- {task['priority']} {task['ticker']} · {steps} · {task['id']}")
    if data['technical']:
        lines.append('04 覆盖缺口 · '+ ' / '.join(data['technical']))
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--limit', type=int, default=3)
    parser.add_argument('--max-age-hours', type=int, default=72)
    args = parser.parse_args()
    if min(args.limit, args.max_age_hours) < 1:
        parser.error('positive values required')
    data = brief(ROOT, datetime.now(timezone.utc), args.max_age_hours)
    print(json.dumps(data, ensure_ascii=False) if args.json else summary(data, args.limit))
    return 2 if data['technical'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
