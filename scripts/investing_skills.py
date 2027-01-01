"""Install symlinks, audit source dependencies and query the Codex app server."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
GLOBAL = {'personal-valuation', 'value-cashflow-assets'}
REQUIRED = GLOBAL | set(('portfolio-review price-triggered-review research-review structured-research '
                         'thesis-extraction thesis-review valuation-watchlist verify-investing').split())
HOME = Path.home()
USER = HOME/'.agents/skills'
LEGACY = Path(os.environ.get('CODEX_HOME', HOME/'.codex'))/'skills'
PROJECT = ROOT/'.agents/skills'


def native(paths):
    """New process per probe. Do not log configuration or credentials."""
    proc = subprocess.Popen(['codex','app-server'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True)
    def rpc(method, params, request_id):
        msg = dict(method=method, params=params)
        if request_id is not None:
            msg['id'] = request_id
        proc.stdin.write(json.dumps(msg)+'\n')
        proc.stdin.flush()
        if request_id is None:
            return
        for line in proc.stdout:
            response = json.loads(line)
            if response.get('id') == request_id:
                if 'error' in response:
                    raise ValueError(response['error']['message'])
                return response['result']
        raise ValueError('Codex stopped before '+method)
    import threading
    timer = threading.Timer(45, proc.kill)
    timer.start()
    try:
        rpc('initialize',dict(clientInfo=dict(name='investing_health',version='1.0')),1)
        rpc('initialized',{},None)
        rows = rpc('skills/list',dict(cwds=list(map(str,paths)),forceReload=True),2)['data']
        return {Path(r['cwd']).resolve():r for r in rows}
    finally:
        timer.cancel()
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        proc.stdin.close()
        proc.stdout.close()


def metadata(path):
    text = path.read_text(encoding='utf8')
    match = re.fullmatch(r'---\n(.*?)\n---\n(.+)',text,re.S)
    if not match or not match[2].strip():
        raise ValueError('missing frontmatter or instructions')
    try:
        import yaml
    except ImportError:
        result = subprocess.run(['ruby','-ryaml','-rjson','-e','puts JSON.generate(YAML.safe_load(STDIN.read))'],
                                input=match[1],capture_output=True,text=True)
        if result.returncode:
            raise ValueError('YAML parse failed, install PyYAML or check Ruby')
        data = json.loads(result.stdout)
    else:
        try:
            data = yaml.safe_load(match[1])
        except yaml.YAMLError as exc:
            raise ValueError('invalid YAML') from exc
    if not isinstance(data,dict) or not all(isinstance(data.get(k),str) and data[k].strip()
                                           for k in ('name','description')):
        raise ValueError('missing name or description')
    if len(data['description'])>1024 or re.search('[<>]',data['description']):
        raise ValueError('invalid description')
    if not re.fullmatch('[a-z0-9]+(?:-[a-z0-9]+)*',data['name']) or len(data['name'])>64:
        raise ValueError('invalid name')
    return data['name'],match[2]


def audit(folder,root=ROOT):
    name,body = metadata(folder/'SKILL.md')
    if name!=folder.name:
        raise ValueError('folder/name mismatch')
    for link in re.findall(r'\]\(([^)]+)\)',body):
        if not link.startswith(('https://','http://','#')) and not (folder/link.split('#')[0]).exists():
            raise ValueError('missing link '+link)
    for ref in re.findall(r'[\w./-]+(?:\.py\b|\.sh\b|/control-investing\b)|examples/[\w./-]+\.json',body):
        if not any((base/ref).is_file() for base in (folder,root,root/'tests')):
            raise ValueError('missing reference '+ref)
    for module in re.findall(r'python3 -m (research[.][a-zA-Z0-9_.]+)',body):
        base=root.joinpath(*module.rstrip('.').split('.'))
        if not (base.with_suffix('.py').is_file() or (base/'__main__.py').is_file()):
            raise ValueError('missing module '+module)
    return name


def boundary(folder):
    if folder.is_symlink() or folder.parent.is_symlink() or folder.resolve()!=folder:
        raise ValueError('refuse redirected directory '+str(folder))


def link(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    if dst.is_symlink() and dst.resolve()==src.resolve():
        return
    if dst.exists() or dst.is_symlink():
        raise ValueError('conflicting entry (preserved) '+str(dst))
    dst.symlink_to(os.path.relpath(src,dst.parent),target_is_directory=True)


def sources():
    return sorted({p for p in (ROOT/'.cursor/skills').iterdir() if p.is_dir() and not p.name.startswith('.')}
                  | {p.parent for p in ROOT.glob('*/SKILL.md') if not p.parent.name.startswith('.')}
                  | {ROOT/'value-cashflow-assets'})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['install','update','check','probe'])
    p.add_argument('--workspace',type=Path,help='Also expose project skills in this dedicated parent workspace')
    p.add_argument('--offline',action='store_true',help='Source and versioned links only, no native claim')
    args=p.parse_args()
    problems=[]
    planned=[]
    created=[]
    folders=sources()
    names={s.name for s in folders}
    projects=[PROJECT]
    if args.workspace:
        if args.workspace.resolve()!=ROOT.parent or (ROOT.parent/'.git').exists():
            p.error('Expected dedicated non-Git parent')
        projects.append(ROOT.parent/'.agents/skills')
    for name in (REQUIRED-names)|{n for n,c in Counter(f.name for f in folders).items() if c>1}:
        problems.append('missing or duplicate '+name)
    for src in folders:
        try:
            if src.resolve()!=src or (src/'SKILL.md').is_symlink():
                raise ValueError('redirected source')
            name=audit(src)
            for dest in ([USER] if name in GLOBAL else projects):
                if args.offline and dest!=PROJECT:
                    continue
                boundary(dest)
                path=dest/name
                if args.action in ('install','update') and not (path.exists() or path.is_symlink()):
                    planned.append((src,path))
                    continue
                if args.action!='probe' and (not path.is_symlink() or not path.is_dir() or path.resolve()!=src.resolve()):
                    problems.append('missing or wrong link '+str(path))
        except (OSError,ValueError,RuntimeError) as exc:
            problems.append(src.name+' '+str(exc))
    for folder in projects+([] if args.offline else [USER,LEGACY,Path('/etc/codex/skills')]):
        if folder.is_dir():
            for path in folder.iterdir():
                if path.is_symlink() and not path.is_dir():
                    problems.append('broken '+str(path))
                if folder in projects and not path.name.startswith('.') and path.is_dir() and path.name not in names:
                    problems.append('unexpected registration '+str(path))
                if (path/'SKILL.md').exists():
                    try:
                        name,_=metadata(path/'SKILL.md')
                        if name in names and (path.name!=name or folder not in ([USER] if name in GLOBAL else projects)):
                            problems.append('duplicate or wrong scope '+str(path))
                    except (ValueError,OSError) as exc:
                        problems.append(str(path)+' '+str(exc))
    if not problems:
        try:
            for src,path in planned:
                boundary(path.parent)
                if not path.is_symlink():
                    link(src,path)
                    created.append((src,path))
        except (OSError,ValueError) as exc:
            problems.append(str(exc))
    def finish():
        if problems:
            for src,path in reversed(created):
                if path.is_symlink() and path.resolve()==src:
                    path.unlink()
        print(json.dumps(report,ensure_ascii=False,indent=2))
        return int(bool(problems))
    report=dict(sources=sorted(names),errors=problems,discovery='not tested')
    if not args.offline:
        with tempfile.TemporaryDirectory() as external:
            scopes={'repo':ROOT,'outside':Path(external).resolve()}
            if args.workspace:
                scopes['workspace']=ROOT.parent
            try:
                results=native(scopes.values())
                report['discovery']={}
                for label,cwd in scopes.items():
                    if cwd not in results:
                        problems.append('missing Codex result '+label)
                        continue
                    row=results[cwd]
                    items=row['skills']
                    report['discovery'][label]=sorted(s['name'] for s in items if s['enabled'])
                    for src in folders:
                        matches=[s for s in items if s['name']==src.name]
                        expected=src.name in GLOBAL or label!='outside'
                        if len(matches)!=int(expected) or any(not s['enabled'] or Path(s['path']).resolve()!=src/'SKILL.md' for s in matches):
                            problems.append(label+' registration '+src.name)
                    if row.get('errors'):
                        problems.append(label+' Codex scan errors '+str(len(row['errors'])))
            except (OSError,ValueError,KeyError,TypeError,RuntimeError) as exc:
                problems.append('native check unavailable: '+str(exc))
    return finish()


if __name__=='__main__':
    raise SystemExit(main())
