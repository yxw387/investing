import json
from html import escape
from pathlib import Path


def write(path, data):
    Path(path).write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')


def markdown(result):
    def clean(s):
        return escape(str(s)).replace('|','&#124;').replace('\n',' ').replace('[','&#91;')
    lines = ['# Research Validator · '+result['decision'], '',
             f"{result['profile']} · {result['created_at']} · v{result['version']}", '',
             '指纹 `'+result['digest']+'`', '', '## 待处理', '']
    if 'environment' in result:
        lines.insert(2, f"**{result['environment']}** · 程序检查 {result['machine_decision']} · 总验收另含独立审查")
    for c in result['unresolved']:
        lines.append(f"- **{c['severity']}** {clean(c['id'])} ({c['status']}) {clean(c['evidence'])} → {clean(c['fix'])}")
    if not result['unresolved']:
        lines.append('无未解决项。')
    lines += ['', '## 自动修复', '']
    for n, batch in enumerate(result['repairs'],1):
        for edit in batch:
            lines.append(f"- {n}. {clean(edit['path'])} · {clean(edit['before'])} → {clean(edit['after'])} ({clean(edit['reason'])})")
    if not result['repairs']:
        lines.append('未改动输入。')
    for i, attempt in enumerate(result['attempts']):
        lines += ['', f"## 第 {i+1} 次检查 · {attempt['decision']}", '',
                  '|检查|结果|级别|证据|建议|','|---|---|---|---|---|']
        for c in attempt['checks']:
            lines.append('|'+'|'.join(clean(c[k]) for k in ('id','status','severity','evidence','fix'))+'|')
    return '\n'.join(lines)+'\n'
