"""Non-destructive acceptance runner. Recompute final checks in a fresh interpreter."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from .report import write, markdown
from .schema import PROFILES, VERSION, check, load
from .repair import repair
from .validator import inspect

CODES = {'PASS':0, 'HUMAN REVIEW':2, 'BLOCKED':1}


def recheck(record, profile, evidence, assessment, path):
    code = ('import json,sys; from research.validation.validator import inspect; '
            'print(json.dumps(inspect(*json.load(sys.stdin)),allow_nan=False))')
    proc = subprocess.run([sys.executable,'-c',code], cwd=Path(__file__).resolve().parents[2],
                          input=json.dumps([record,profile,evidence,assessment,str(path)]),
                          text=True, capture_output=True, timeout=90, check=True)
    return json.loads(proc.stdout)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',required=True,type=Path)
    p.add_argument('--profile',choices=PROFILES)
    p.add_argument('--review',type=Path)
    p.add_argument('--evidence',type=Path)
    p.add_argument('--out',type=Path,default=Path('work/validation'))
    p.add_argument('--repair',action='store_true',help='Apply safe edits only to a separate output copy')
    p.add_argument('--test-mode', action='store_true', help='Explicit simulation only')
    args = p.parse_args()
    document = args.input.suffix.lower() in ('.md', '.markdown')
    if not args.profile:
        if document:
            p.error('Markdown requires --profile')
        try:
            args.profile = load(args.input).get('research_type')
        except (ValueError,OSError):
            args.profile = None
        if args.profile not in PROFILES:
            p.error('Provide --profile or a valid research_type')
    if args.test_mode and args.out == Path('work/validation'):
        args.out = Path('work/validation-tests')
    root = args.out
    root.mkdir(parents=True,exist_ok=True)
    # Always create a unique bundle, including when the caller repeats --out.
    folder = Path(tempfile.mkdtemp(prefix='run-',dir=root))
    attempts, repairs = [], []
    path = args.input.resolve()
    try:
        if document:
            from .documents import run
            run(args, folder, attempts, repairs)
        else:
            record = load(path)
            if 'schema_version' in record or 'financial_facts' in record:
                from .workflow import run
                if not args.evidence:
                    candidate = path.with_suffix('.evidence.json')
                    args.evidence = candidate if candidate.exists() else path.parent/'evidence.json'
                args.repair = True
                return run(args,folder,record)
            if args.test_mode:
                raise ValueError('Legacy JSON cannot use test mode')
            evidence = load(args.evidence) if args.evidence else {}
            assessment = load(args.review) if args.review else None
            write(folder/'original.json',record)
            write(folder/'evidence.json',evidence)
            if assessment is not None:
                write(folder/'review.json',assessment)
            for i in range(4):
                result = inspect(record,args.profile,evidence,assessment,path)
                attempts.append(result)
                if not args.repair or i == 3 or result['decision'] == 'PASS':
                    break
                corrected, edits = repair(record,evidence)
                if not edits:
                    break
                record = corrected
                repairs.append(edits)
            write(folder/'record.json',record)
            fresh = recheck(load(folder/'record.json'),args.profile,load(folder/'evidence.json'),
                            load(folder/'review.json') if assessment is not None else None,path)
            if fresh != result:
                fresh['checks'].append(check('reverification',False,'Independent run differed',
                                             'Inspect both results before accepting.', 'Critical'))
                fresh['decision']='BLOCKED'
            else:
                fresh['checks'].append(check('reverification',True,'Fresh Python process reproduced all checks.'))
            attempts.append(fresh)
    except (ValueError, IndexError, OSError, TypeError, AttributeError, KeyError, RecursionError,
            ArithmeticError, subprocess.SubprocessError) as exc:
        unavailable = isinstance(exc,(OSError,subprocess.SubprocessError))
        error = check('input_or_runtime',None if unavailable else False, type(exc).__name__,
                      'Check JSON types, file availability and the validation runtime.', 'Critical')
        attempts.append(dict(decision='BLOCKED',checks=[error],digest='unavailable'))
    final = attempts[-1]
    bundle = dict(version=VERSION,profile=args.profile,created_at=datetime.now(timezone.utc).isoformat(),
                  attempts=attempts,repairs=repairs,digest=final['digest'], decision=final['decision'],
                  exit_code=CODES[final['decision']], output=str(folder),
                  unresolved=[c for c in final['checks'] if c['status'] in ('FAIL','UNKNOWN')])
    if document:
        bundle.update(environment='simulation' if args.test_mode else 'research',
                      machine_decision=final.get('machine_decision','BLOCKED'))
        write(folder/'issues.json', bundle['unresolved'])
    write(folder/'report.json',bundle)
    (folder/'report.md').write_text(markdown(bundle),encoding='utf-8')
    print(json.dumps({k:v for k,v in bundle.items() if k not in ('attempts','repairs')},ensure_ascii=False))
    return bundle['exit_code']


if __name__ == '__main__':
    sys.exit(main())
