"""Structured gate. Review is an external Codex subagent handoff, never a default approval."""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import time

from . import review
from .dependencies import evaluate
from .record import VERSION, contract, fingerprint, render, valid_decision
from .report import write, markdown
from .schema import check, load
from .validator import model_checks, outcome

ROOT = Path(__file__).resolve().parents[2]
CODES = {'PASS':0,'BLOCKED':1,'HUMAN REVIEW':2,'REVIEW_PENDING':3}


def originals(evidence, base, test):
    files, checks = {}, []
    for key, doc in evidence.get('documents',{}).items():
        locator = str(doc.get('locator',''))
        if not locator.startswith(('attachment:','simulated:')):
            continue
        name = locator.split(':',1)[1]
        ok = None
        if re.fullmatch(r'[\w-][\w.-]*',name):
            path = base/name
            if not path.is_symlink() and path.is_file():
                files[key] = sha256(path.read_bytes()).hexdigest()
                ok = not doc.get('sha256') or doc['sha256']==files[key]
        checks.append(check('original.'+key,ok,files.get(key,'Unavailable'),
                            'Recover and verify the exact original next to the ledger.','Critical'))
    if not test and (evidence.get('simulated') or any(
            d.get('simulated') for d in evidence.get('documents',{}).values())):
        checks.append(check('environment',False,'Simulation marked in production','Isolate test data.','Critical'))
    return files,checks


def inspect_record(record,evidence,test,profile,base,assessment=None,repair=False):
    files,checks = originals(evidence,Path(base),test)
    if not test and (record.get('simulated') or any(
            x.get('simulated') or str(x.get('document_id','')).upper().startswith('SIM-')
            for x in record.get('sources',[]))):
        checks.append(check('environment',False,'Simulated record','Use test mode only.','Critical'))
    checks.extend(contract(record,profile))
    unsafe = any(c['status']!='PASS' and c['id'].startswith(('schema','original.','environment')) for c in checks)
    updated,calc,edits = evaluate(record,evidence,test,repair and not unsafe)
    checks.extend(calc)
    model = evidence.get('valuation')
    reference = record.get('valuation_reference')
    if reference is not None or model is not None or profile in ('valuation','deep-research'):
        bound = (isinstance(model,dict) and reference==fingerprint(model))
        checks.append(check('valuation.binding',bound,reference,'Bind the exact personal-valuation model.','Critical'))
        if bound:
            projection = dict(identity=record['security_identity'],as_of=record['information_cutoff'],valuation=model)
            checks.extend(model_checks(projection,profile,Path('record.json'),evidence))
            # A historical balance must not acquire a second value in the native model.
            from .dependencies import SCALE
            history = model.get('history',{})
            scale = SCALE.get(str(model.get('model_input',{}).get('units','')).lower().removesuffix('s'))
            for fact in updated['financial_facts']:
                key = {'total_debt':'debt','cash_and_equivalents':'cash','diluted_shares':'shares'}.get(
                    fact['metric'],fact['metric'])
                if key in history and key in ('revenue','cash','debt','shares','ebit'):
                    unit = SCALE.get(str(fact['unit']).lower().removesuffix('s'))
                    ok = bool(unit and scale and fact['raw_value']*unit == history[key]*scale)
                    checks.append(check('model.tie.'+key,ok,fact['id'],'Reconcile model with source ledger.','Critical'))
    digest = fingerprint(VERSION,updated,evidence,test,profile,files)
    machine = outcome(checks)
    projection = dict(updated,as_of=updated.get('research_date'),valuation=model)
    audit = review.validate(projection,assessment,digest)
    if assessment and assessment.get('digest')==digest:
        for s in updated.get('sources',[]):
            entry = assessment.get('sources',{}).get(s['id'],{})
            audit.append(check('review.binding.'+s['id'],entry.get('locator')==s['locator'],
                               s['id'],'Use the exact locator from the source ledger.','Critical'))
    for i,issue in enumerate((assessment or {}).get('issues',[])):
        if issue.get('severity')=='Judgment' and not valid_decision(issue.get('decision')):
            audit.append(check('review.decision.'+str(i),False,'Incomplete decision','Return to Reviewer.'))
    checks.extend(audit)
    decision = outcome(checks)
    # Invalid attestations are retryable. Actual findings remain substantive blocks.
    pending = assessment is None or any(
        c['status']=='FAIL' and not c['id'].startswith(('review.issue.','review.claim.'))
        for c in audit)
    if pending and machine!='BLOCKED' and (not assessment or assessment.get('digest')!=digest):
        decision='REVIEW_PENDING'
    return dict(decision=decision,machine_decision=machine,checks=checks,digest=digest,
                originals=files,review_status='REVIEW_PENDING' if pending else 'RECEIVED'),updated,edits


def task(folder,args,record,final,base):
    cmd = [sys.executable,'-m','research.validation','--input',str(args.input.resolve()),
           '--profile',args.profile,'--evidence',str(args.evidence.resolve()),'--out',str(args.out.resolve()),
           '--review',str(folder.resolve()/'independent.json'),'--repair']
    if args.test_mode:
        cmd.append('--test-mode')
    model=load(args.evidence).get('valuation') if args.evidence else None
    source_ids=[s['id'] for s in record['sources']]
    if isinstance(model,dict):
        source_ids.extend('valuation.'+s.get('id',f's{i}') for i,s in
                          enumerate(model.get('sources',[]),1) if isinstance(s,dict))
    return dict(status='REVIEW_PENDING',skill='.cursor/skills/research-review/SKILL.md',
                digest=final['digest'],profile=args.profile,simulation=args.test_mode,
                input='record.json',ledger='evidence.json',source_directory=str(base),
                originals=final['originals'],author=record['author'],topics=list(review.TOPICS),
                source_ids=source_ids,claim_ids=[c['id'] for c in record['claims']],
                output='independent.json',resume_argv=cmd)


def owner_rows(record,assessment,final):
    if final['decision']!='HUMAN REVIEW':
        return []
    items = list(record['human_decisions'])
    for issue in (assessment or {}).get('issues',[]):
        if issue.get('severity')=='Judgment' and valid_decision(issue.get('decision')):
            items.append(issue['decision'])
    return [dict(x,company=record['company'],research_id=record['research_id'],digest=final['digest'])
            for x in items if valid_decision(x)]


def run(args,folder,original):
    started = time.perf_counter()
    record = deepcopy(original)
    if record.get('validation_status') in CODES:
        record['validation_status'] = 'DRAFT'
    evidence = load(args.evidence) if args.evidence else {}
    base = (args.evidence or args.input).resolve().parent
    assessment = load(args.review) if args.review else None
    write(folder/'original.json',original)
    write(folder/'evidence.json',evidence)
    if assessment is not None:
        write(folder/'review.json',assessment)
    attempts,repairs = [],[]
    for i in range(4):
        args0 = [record,evidence,args.test_mode,args.profile,str(base)]
        result,_,_ = inspect_record(*args0)
        attempts.append(result)
        if i==3 or not args.repair:
            break
        updated,edits = inspect_record(*args0,repair=True)[1:]
        if not edits:
            break
        repairs.append(edits)
        record = updated
    write(folder/'record.json',record)
    result = inspect_record(*args0,assessment)[0]
    attempts.append(result)
    script = ('from research.validation.workflow import inspect_record; import json,sys; '
              'print(json.dumps(inspect_record(*json.load(sys.stdin))[0],allow_nan=False))')
    inputs = [load(folder/'record.json'),load(folder/'evidence.json'),args.test_mode,args.profile,str(base),
              load(folder/'review.json') if assessment is not None else None]
    fresh = json.loads(subprocess.run([sys.executable,'-c',script],cwd=ROOT,input=json.dumps(inputs),
                       text=True,capture_output=True,check=True,timeout=90).stdout)
    same = (fresh==result and load(args.input)==original and
            (not args.evidence or load(args.evidence)==evidence))
    fresh['checks'].append(check('reverification',same,'Fresh interpreter and unchanged inputs.',
                                 'Rerun against stable sources.','Critical'))
    if not same:
        fresh.update(decision='BLOCKED',machine_decision='BLOCKED')
    attempts.append(fresh)
    decisions = owner_rows(record,assessment,fresh)
    if fresh['decision']=='HUMAN REVIEW' and not decisions:
        fresh['checks'].append(check('review.decision',False,'Incomplete owner question',
                                     'Reviewer must provide a structured decision.'))
        fresh['decision']='BLOCKED'
    write(folder/'decisions.json',decisions)
    if fresh['review_status']=='REVIEW_PENDING' and args.evidence and all(
            c['status']=='PASS' for c in fresh['checks'] if c['id'].startswith('schema')):
        write(folder/'review-task.json',task(folder,args,record,fresh,base))
    unresolved = [c for c in fresh['checks'] if c['status'] in ('FAIL','UNKNOWN')]
    env = 'simulation' if args.test_mode else 'research'
    decision = fresh['decision']
    bundle = dict(version=VERSION,profile=args.profile,research_id=record.get('research_id'),
                  company=record.get('company'),environment=env,created_at=datetime.now(timezone.utc).isoformat(),
                  attempts=attempts,repairs=repairs,digest=fresh['digest'],decision=decision,
                  machine_decision=fresh['machine_decision'],review_status=fresh['review_status'],
                  output=str(folder),exit_code=CODES[decision],unresolved=unresolved,
                  human_questions=len(decisions),cost=None)
    if decision=='PASS':
        draft = folder/'.staging'
        render(record,draft,assessment['checked_at'],evidence.get('valuation'))
        (draft/'manifest.json').write_text(json.dumps({
            'digest':fresh['digest'],'environment':env,'reviewer':assessment['reviewer'],
            'files':{p.name:sha256(p.read_bytes()).hexdigest() for p in draft.iterdir()}
        },indent=2)+'\n')
        draft.rename(folder/'archive')
    bundle['runtime_seconds'] = round(time.perf_counter()-started,6)
    write(folder/'issues.json',unresolved)
    (folder/'report.md').write_text(markdown(bundle),encoding='utf-8')
    write(folder/'report.json',bundle)
    print(json.dumps({k:v for k,v in bundle.items() if k not in ('attempts','repairs','unresolved')},ensure_ascii=False))
    return bundle['exit_code']
