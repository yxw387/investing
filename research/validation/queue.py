"""Validate public submission packages or summarize the local acceptance queue."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from .schema import PROFILES, load


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, default=Path('work/validation'))
    p.add_argument('--check',type=Path,help='Root of public submissions, one directory per record')
    p.add_argument('--decisions',action='store_true',help='Owner-only decisions from latest structured runs')
    args = p.parse_args()
    if args.decisions:
        latest = {}
        for path in args.out.glob('run-*/report.json'):
            r = load(path)
            if r.get('environment')!='research' or not r.get('research_id'):
                continue
            key = r['research_id']
            if key not in latest or latest[key][0]<r['created_at']:
                latest[key] = (r['created_at'],path.parent,r['decision'])
        rows = [item for _,folder,status in latest.values() if status=='HUMAN REVIEW'
                for item in json.loads((folder/'decisions.json').read_text())]
        print(json.dumps(rows,ensure_ascii=False))
        return 0
    if not args.check:
        latest = {}
        for path in args.out.glob('run-*/report.json'):
            r = load(path)
            if r.get('environment') == 'simulation':
                continue
            row = dict(decision=r['decision'],profile=r['profile'],created_at=r['created_at'],
                       report=str(path),open=[dict(id=x['id'],severity=x['severity'],fix=x['fix'])
                                             for x in r['unresolved']])
            key = (r['digest'],r['profile']) if r['digest']!='unavailable' else (str(path),r['profile'])
            if key not in latest or row['created_at'] > latest[key]['created_at']:
                latest[key] = row
        print(json.dumps(sorted(latest.values(),key=lambda r:r['created_at'],reverse=True),ensure_ascii=False))
        return 0
    blocked = False
    for folder in sorted(args.check.iterdir()):
        if not folder.is_dir() or folder.is_symlink():
            print('Expected a submission directory:',folder,file=sys.stderr)
            blocked = True
            continue
        try:
            profile = (folder/'profile.txt').read_text().strip()
            if profile not in PROFILES or any(x.is_symlink() for x in folder.iterdir()):
                raise ValueError('Unknown profile or symbolic link')
        except (ValueError,OSError) as error:
            print(folder,error,file=sys.stderr)
            blocked = True
            continue
        cmd = [sys.executable,'-m','research.validation','--profile',profile,'--out',str(args.out)]
        if (folder/'record.md').is_file():
            if (folder/'record.json').exists():
                blocked = True
                continue
            cmd.extend(['--input',str(folder/'record.md')])
        for option, filename in [('input','record'),('evidence','evidence'),('review','review')]:
            if option == 'input' and '--input' in cmd:
                continue
            cmd.extend(['--'+option,str(folder/(filename+'.json'))])
        if subprocess.run(cmd).returncode:
            blocked = True
    return int(blocked)


if __name__=='__main__':
    sys.exit(main())
