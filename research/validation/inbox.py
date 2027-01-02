"""Run one inbox pass or watch local packages. The contents of a package are data only."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from .record import VERSION, fingerprint
from .schema import load
from .report import write


def digest(folder):
    rows = []
    for p in sorted(folder.iterdir()):
        if p.is_symlink() or not p.is_file():
            raise ValueError('No links or subdirectories in a package')
        rows.append((p.name,hashlib.sha256(p.read_bytes()).hexdigest()))
    return fingerprint(VERSION,rows)


def scan(root,out,test=False):
    root,out = Path(root).resolve(),Path(out).resolve()
    if out.is_relative_to(root):
        raise ValueError('Keep output outside inbox')
    out.mkdir(parents=True,exist_ok=True)
    dest = out/('simulation.json' if test else 'inbox.json')
    old = load(dest)['packages'] if dest.exists() else {}
    packages,questions = {},[]
    for folder in sorted(root.iterdir()):
        if not folder.is_dir() or folder.is_symlink():
            continue
        try:
            stamp = digest(folder)
            entry = old.get(folder.name,{})
            same = entry.get('stamp')==stamp
            response = Path(entry['output'])/'independent.json' if same else None
            resume = bool(response and entry.get('task') and not response.is_symlink() and response.is_file())
            if same and not resume and (Path(entry['output'])/'report.json').is_file():
                run = Path(entry['output'])
                review_hash = entry.get('review_hash')
            else:
                record = load(folder/'record.json')
                if not record.get('schema_version'):
                    raise ValueError('Expected structured record')
                cmd = [sys.executable,'-m','research.validation','--input',str(folder/'record.json'),
                       '--evidence',str(folder/'evidence.json'),'--profile',record['research_type'],
                       '--out',str(out),'--repair']
                if test:
                    cmd.append('--test-mode')
                if resume:
                    cmd.extend(['--review',str(response)])
                elif (folder/'review.json').exists():
                    cmd.extend(['--review',str(folder/'review.json')])
                review_hash = fingerprint(load(Path(cmd[-1]))) if '--review' in cmd else None
                p = subprocess.run(cmd,text=True,capture_output=True,timeout=180)
                run = Path(json.loads(p.stdout)['output'])
                if digest(folder)!=stamp:
                    raise ValueError('Inputs changed during validation')
            result = load(run/'report.json')
            if result.get('environment')!=('simulation' if test else 'research'):
                raise ValueError('Invalid or incomplete package')
            packages[folder.name] = dict(stamp=stamp,output=str(run),decision=result['decision'],
                                         research_id=result.get('research_id'),digest=result['digest'],
                                         task=str(run/'review-task.json') if (run/'review-task.json').exists() else None,
                                         archive=str(run/'archive') if result['decision']=='PASS' else None)
            if result['decision']=='HUMAN REVIEW':
                if not review_hash or fingerprint(load(run/'review.json'))!=review_hash:
                    raise ValueError('Review changed or unbound')
                packages[folder.name]['review_hash']=review_hash
                questions.extend(json.loads((run/'decisions.json').read_text()))
        except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as exc:
            packages[folder.name] = dict(decision='BLOCKED',error=type(exc).__name__)
    result = dict(packages=packages,decisions=questions)
    with tempfile.NamedTemporaryFile(dir=out,delete=False) as tmp:
        temp = Path(tmp.name)
    write(temp,result)
    temp.replace(dest)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path('work/inbox'))
    parser.add_argument('--out',type=Path)
    parser.add_argument('--test-mode',action='store_true')
    parser.add_argument('--watch',action='store_true')
    args=parser.parse_args()
    args.root.mkdir(parents=True,exist_ok=True)
    out = args.out or Path('work/validation-tests' if args.test_mode else 'work/validation')
    previous = None
    while True:
        result = scan(args.root,out,args.test_mode)
        if previous!=result:
            print(json.dumps(result,ensure_ascii=False),flush=True)
        if not args.watch:
            return int(any(p['decision']!='PASS' for p in result['packages'].values()))
        previous = result
        time.sleep(5)


if __name__=='__main__':
    sys.exit(main())
