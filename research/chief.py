"""00: local read-only daily briefing over existing production queues."""
import argparse
from contextlib import closing
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import sqlite3
import fcntl
import os
import tempfile

from .validation.inbox import digest
from .validation.record import fingerprint
from .validation.schema import load
from .validation.workflow import CODES, inspect_record, owner_rows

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
    record, evidence, review = [load(run/(name+'.json')) for name in ('record','evidence','review')]
    original = load(source/'record.json')
    require(original == load(run/'original.json') and evidence == load(source/'evidence.json'))
    require(report['profile'] == original['research_type'] and entry['review_hash'] == fingerprint(review))
    if original.get('validation_status') in CODES:
        original['validation_status'] = 'DRAFT'
    for _ in range(3):
        if original == record:
            break
        _, original, edits = inspect_record(original, evidence, False, report['profile'], str(source), repair=True)
        if not edits:
            break
    require(original == record)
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
    models, screen = [], {}
    price_keys = set()
    cutoff = timedelta(hours=hours)

    def timestamp(name, value):
        try:
            age = now - datetime.fromisoformat(value.replace('Z', '+00:00'))
        except ERRORS:
            issues.append(name+' 时间缺失或无效')
            return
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
        try:
            data = load(work/('watchlist/state.json' if price else 'thesis/snapshot.json'))
        except ERRORS:
            if price:
                raise
            data = {}
        rows = data.get('tasks' if price else 'jobs')
        if not isinstance(rows,dict):
            issues.append(name+' 任务索引缺失')
            rows = {}
        path = work/'thesis/monitor.sqlite'
        if not price and path.is_file():
            try:
                with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)) as db:
                    for key, raw in db.execute('SELECT id,data FROM jobs'):
                        try:
                            job=json.loads(raw)
                            require(job['id']==key)
                            cached=rows.get(key,{})
                            if cached.get('fundamental_status',cached.get('status'))!=job['status'] or cached.get('causes')!=job['causes']:
                                issues.append('假设快照需刷新 '+key)
                            rows[key]=job
                        except ERRORS:
                            issues.append('假设台账异常 '+str(key))
            except ERRORS:
                issues.append('假设台账不可用')

        timestamp(name, data.get('updated' if price else 'at'))
        if price and data.get('synced'):
            issues.append('价格仅完成索引，需刷新')
        if price:
            companies = data.get('companies')
            if not isinstance(companies, dict):
                issues.append('价格公司索引损坏')
                companies = {}
            for ticker, info in companies.items():
                try:
                    if info.get('versions') and not info.get('quote'):
                        issues.append(ticker+' 行情未核实')
                    if info.get('status') == 'REVALUATION REQUIRED':
                        models.append(dict(ticker=ticker, id=info['versions'][-1]['id'],
                                           reason=info.get('reason') or '待核实',team='04'))
                except ERRORS:
                    issues.append(ticker+' 模型索引异常')
        for key, row in rows.items():
            try:
                require(key == row['id'])
                if price and row.get('status') == 'PASS':
                    price_keys.add(key)
                if row['status'] == 'PASS':
                    continue
                if price:
                    action = row['day']+' '+row['action']
                else:
                    if 'price' in row['causes'] and key not in price_keys:
                        issues.append('价格镜像待核 '+key)
                        add('02','event/'+key,row['ticker'],row['priority'],'UNKNOWN','恢复价格原始任务后复核')
                    if row.get('fundamental_status') == 'PASS':
                        continue
                    causes = [c for c in row['causes'] if c != 'price']
                    if not causes and 'price' in row['causes']:
                        continue  # mirrored price job, watchlist owns its lifecycle
                    require(causes)
                    action = '核查原件与反证 ' + ' / '.join(dict.fromkeys(
                        str(c.get('label') or c.get('thesis') or c.get('source') or key)
                        for c in causes))
                add('02' if price else '03', 'event/'+key, row['ticker'],
                    row['priority'], row['status'], action)
                if price:
                    price_keys.add(key)
            except ERRORS:
                issues.append(name+'任务异常 '+key)

    def coverage():
        checks = read(work/'thesis/checks.json')
        require(isinstance(checks, list))
        latest = {}
        for row in checks:
            if row['source'] == 'SEC':
                ticker = row['issuer']
                when=datetime.fromisoformat(row['at'].replace('Z','+00:00'))
                require(when.utcoffset() is not None)
                if ticker not in latest or datetime.fromisoformat(latest[ticker]['at'].replace('Z','+00:00')) < when:
                    latest[ticker] = row
        lines = (root/'research/coverage/watchlist.txt').read_text().splitlines()
        tickers = {line.partition('#')[0].strip() for line in lines} - {''}
        require(tickers)
        for ticker in sorted(tickers | latest.keys()):
            row = latest.get(ticker)
            if not row or row['ok'] != 1:
                issues.append(ticker+' SEC 未核实')
            else:
                timestamp('SEC '+ticker, row['at'])

    def validation():
        packages = load(work/'validation/inbox.json')['packages']
        def route(name,team,priority,state,action):
            prefix, _, key = name.partition('-')
            linked = tasks.get('event/'+key)
            if linked and prefix in ('watch','thesis'):
                add(team,linked['id'],linked['ticker'],priority,state,name+' '+action)
            else:
                add(team,'validation/'+name,name,priority,state,action)
        for name, entry in sorted(packages.items()):
            try:
                require(Path(name).name == name and name not in ('.','..',''))
                source = work/'inbox'/name
                state = entry['decision']
                if state == 'BLOCKED':
                    route(name,'04','P2',state,'定位验收阻塞并续办')
                    continue
                require(not source.is_symlink() and digest(source) == entry['stamp'])
                if state == 'HUMAN REVIEW':
                    for item in owner_items(work, source, entry):
                        if item not in decisions:
                            decisions.append(item)
                elif state == 'REVIEW_PENDING':
                    route(name,'03','P1',state,'委派独立复核并复验')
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
            db.execute('BEGIN')
            last = db.execute('SELECT status,ended,details FROM runs ORDER BY id DESC LIMIT 1').fetchone()
            if not last or last[0] != 'ok':
                issues.append('每日扫描未成功，暂不分派新候选')
                return
            created, raw, payload = db.execute('SELECT created,delta,payload FROM snapshots ORDER BY id DESC LIMIT 1').fetchone()
        before = len(issues)
        timestamp('筛选',last[1])
        timestamp('筛选快照',created)
        if len(issues) != before:
            return
        report = json.loads(payload)
        details = json.loads(last[2])
        delta = json.loads(raw)
        changes = details['changes']
        require(details['date']==report['date'] and datetime.fromisoformat(created)<=datetime.fromisoformat(last[1])<=now)
        require(0 <= (now.date()-datetime.fromisoformat(report['date']).date()).days <= 5)
        require(isinstance(delta['current'],list) and all(isinstance(t,str) for t in delta['current']))
        screen.update(date=report['date'],current=delta['current'],duplicate=bool(changes.get('duplicate')))
        if changes.get('duplicate'):
            require(changes['current']==delta['current'])
            return
        require(changes == delta)
        if delta['baseline']:
            return
        for field, team, action in [('entered','01','新增交叉候选，初筛'),
                                    ('review','04','核对证券和机构覆盖变化'),
                                    ('exited','01','复查退出交叉范围原因')]:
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
                timestamps=dates, technical=issues, decisions=decisions, tasks=ordered,
                models=sorted(models,key=lambda m:m['ticker']),screen=screen)


def summary(data, limit):
    lines = ['00 今日研究 · '+data['coverage']+' · '+data['as_of'],
             '投资者待决 '+str(len(data['decisions']))]
    for item in data['decisions']:
        lines.append(f"- {item['company']} · {item['question']} · {item['urgency']} · {item['research_id']}")
    lines.append('Agent 待办 '+str(len(data['tasks'])))
    shown = 0
    for task in data['tasks']:
        if task['priority'] != 'P0':
            if shown >= limit:
                break
            shown += 1
        steps = ' + '.join(f"{s['team']} {s['action']} ({s['status']})" for s in task['steps'])
        lines.append(f"- {task['priority']} {task['ticker']} · {steps} · {task['id']}")
    if data['models']:
        lines.append('04 待修复模型 '+str(len(data['models']))+' · '+', '.join(m['ticker'] for m in data['models']))
    if data['screen']:
        lines.append('01 交叉筛选 '+data['screen']['date']+' · 当前 '+', '.join(data['screen']['current']))
    if data['technical']:
        lines.append('04 覆盖缺口 · '+ ' / '.join(data['technical']))
    return '\n'.join(lines)


def save_brief(folder,data,limit):
    """Archive locally. Only material queue changes are eligible for dispatch."""
    folder.mkdir(parents=True,exist_ok=True)
    def write(path,body):
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',dir=folder,delete=False) as tmp:
            tmp.write(body)
        os.replace(tmp.name,path)
    day=data['as_of'][:10]
    state=folder/'latest.json'
    with (folder/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        previous=read(state) if state.exists() else {}
        if previous and previous['at']>data['as_of']:
            raise ValueError('Refuse stale briefing')
        key=fingerprint(data['tasks'],data['decisions'],data['models'],sorted(data['technical']))
        changed=key!=previous.get('key')
        write(folder/(day+'.json'),json.dumps(data,ensure_ascii=False,indent=2))
        write(folder/(day+'.md'),summary(data,limit)+'\n')
        write(state,json.dumps(dict(at=data['as_of'],key=key)))
        return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--save',action='store_true',help='Save private daily files and update deduplication state')
    parser.add_argument('--changes-only',action='store_true',help='Save and suppress unchanged output')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--limit', type=int, default=3)
    parser.add_argument('--max-age-hours', type=int, default=72)
    args = parser.parse_args()
    if min(args.limit, args.max_age_hours) < 1:
        parser.error('positive values required')
    data = brief(ROOT, datetime.now(timezone.utc), args.max_age_hours)
    changed = save_brief(ROOT/'work/chief',data,args.limit) if args.save or args.changes_only else True
    if changed or not args.changes_only:
        print(json.dumps(data, ensure_ascii=False) if args.json else summary(data, args.limit))
    return 2 if data['technical'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
