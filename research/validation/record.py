"""The versioned production contract. No model or reviewer supplied code is executed."""
import hashlib
from html import escape
import json
import re
from .schema import PROFILES, check, day, number, present
from .documents import FIELDS

VERSION = '0.4.2'
COLLECTIONS = ('sources financial_facts calculated_metrics assumptions claims investment_theses '
               'counter_evidence invalidation_conditions risks catalysts monitoring_requirements '
               'unresolved_questions human_decisions').split()
REQUIRED = COLLECTIONS + ('research_id schema_version author company security_identity research_type '
                          'research_date information_cutoff valuation_reference validation_status').split()
DECISIONS = {'growth','normalization','risk_tolerance','thesis_change','position','trade','method'}
TOKEN = re.compile(r'\{\{([A-Za-z][\w.-]*)\}\}')
DECISION_FIELDS = ('question','why','options','supporting_evidence','contradicting_evidence',
                   'valuation_impact','urgency')


def fingerprint(*args):
    raw = json.dumps(args,ensure_ascii=False,sort_keys=True,allow_nan=False,separators=(',',':'))
    return hashlib.sha256(raw.encode()).hexdigest()


def references(r):
    return {item['id']:item for name in ('financial_facts','calculated_metrics','assumptions')
            for item in r[name]}


def valid_decision(item):
    return (isinstance(item,dict) and item.get('category') in DECISIONS
            and all(present(item.get(k)) for k in ('question','why','valuation_impact','urgency'))
            and all(isinstance(item.get(k),list) and all(map(present,item[k]))
                    for k in ('options','supporting_evidence','contradicting_evidence'))
            and len(set(item['options']))>=2 and bool(item['supporting_evidence']))


def contract(r,profile):
    missing = [k for k in REQUIRED if k not in r]
    ok = (not missing and all(isinstance(r.get(k),list) for k in COLLECTIONS)
          and isinstance(r.get('security_identity'),dict)
          and all(present(r.get(k)) for k in ('company','research_id','author'))
          and r.get('schema_version')==VERSION and r.get('research_type')==profile
          and r.get('validation_status') in ('DRAFT','REVIEW_PENDING','PASS','HUMAN REVIEW','BLOCKED'))
    yield check('schema',ok,missing or profile,'Check required fields, version and types.','Critical')
    if not ok:
        return
    groups = ['sources','financial_facts','calculated_metrics','claims','assumptions']
    ids = [x.get('id') for k in groups for x in r[k]]
    ok = (all(present(i) and re.fullmatch(r'[A-Za-z0-9][\w.-]*',i) for i in ids)
          and len(ids)==len(set(ids)) and bool(r['financial_facts'] and r['sources'] and r['claims']))
    yield check('schema.ids',ok,ids,'Use unique IDs and nonempty sources, facts and claims.','Critical')
    if not ok:
        return
    unambiguous = (not any({'raw_value','source_id','period','location'} & m.keys() for m in r['calculated_metrics']+r['assumptions'])
                   and not any('value' in f for f in r['financial_facts']))
    yield check('schema.numeric_fields',unambiguous,'raw_value for facts, value for outputs',
                'Remove ambiguous duplicate values.','Critical')
    values = references(r)
    links = set(values) | {s['id'] for s in r['sources']}
    for c in r['claims']:
        refs = c.get('refs')
        valid = (c.get('kind') in ('fact','management_guidance','ai_inference','investor_assumption')
                 and isinstance(refs,list) and bool(refs) and set(refs)<=links
                 and present(c.get('statement')) and set(TOKEN.findall(c['statement']))<=set(refs))
        yield check('claim.'+c['id'],valid,refs,'Identify type and cite evidence or formula IDs.')
    for a in r['assumptions']:
        valid = a.get('kind')=='investor_assumption' and number(a.get('value')) and present(a.get('statement'))
        yield check('assumption.'+a['id'],valid,a['id'],'Identify owner assumption and rationale.')
    for k in ('claims','investment_theses'):
        for item in r[k]:
            for key in ('confidence_basis','contradicting_evidence','invalidation_conditions'):
                if key in item:
                    parts = item[key] if isinstance(item[key],list) else [item[key]]
                    yield check('narrative.'+key+'.'+str(item.get('thesis_id')),all(
                        present(x) and not re.search(r'\d',TOKEN.sub('',x)) and set(TOKEN.findall(x))<=set(values)
                        for x in parts),parts,'Use ID links for quantitative evidence.')
    for name in ('risks','catalysts','unresolved_questions','counter_evidence','invalidation_conditions'):
        yield check('schema.'+name,all(map(present,r[name])),name,'Use a list of text entries.')
    required = PROFILES[profile]
    for key in required:
        key = {'hypotheses':'investment_theses','valuation':'valuation_reference'}.get(key,key)
        value = r.get(key)
        yield check('profile.'+key,bool(value) and (not isinstance(value,str) or present(value)),
                    key,'Supply the profile-specific section.')
    if 'earnings_period' in r:
        value = r['earnings_period']
        yield check('period.label',bool(present(value) and re.fullmatch(
            r'(?:FY)?\d{4}(?:[ -]?Q[1-4])?|\d{4}-\d{2}-\d{2}',value)),value,'Use a fiscal period label.')
    for t in r['investment_theses']:
        valid = (all(present(t.get(k)) for k in ('statement','thesis_id','confidence_basis','next_review_trigger'))
                 and all(isinstance(t.get(k),list) and t[k] and all(map(present,t[k]))
                         for k in ('supporting_evidence','contradicting_evidence','invalidation_conditions','key_metrics'))
                 and '{' not in t['next_review_trigger'] and '}' not in t['next_review_trigger']
                 and set(t['supporting_evidence'])<=links and set(t['key_metrics'])<=set(values))
        yield check('thesis.'+str(t.get('thesis_id')),bool(valid),t.get('statement'),'Supply evidence, counterargument, trigger and metrics.')
    if r['investment_theses']:
        yield check('thesis.counter',bool(r['counter_evidence'] and r['invalidation_conditions']),
                    'counter_evidence/invalidation_conditions','Document falsifiable conditions.')
    date = day(r['research_date'])
    valid = bool(date and r['monitoring_requirements'] and all(
        x.get('metric') in values and day(x.get('next_review')) and day(x['next_review'])>date
        for x in r['monitoring_requirements']))
    yield check('monitor',valid,r['monitoring_requirements'],'Supply dated observable checks.')
    text = [c['statement'] for c in r['claims']+r['assumptions']+r['investment_theses']]
    for k in ('risks','catalysts','counter_evidence','invalidation_conditions','unresolved_questions'):
        text.extend(r[k])
    for k in ('changes','comparison','previous_thesis'):
        if k in r:
            text.append(r[k])
    for i,s in enumerate(text):
        bare = TOKEN.sub('',s)
        valid = (set(TOKEN.findall(s))<=set(values) and '{{' not in bare and '}}' not in bare
                 and not re.search(r'\d',bare))
        yield check('text.'+str(i),valid,s,'Use {{id}} references for numbers and separate date fields.')
    for i,item in enumerate(r['human_decisions']):
        valid = valid_decision(item)
        yield check('owner.'+str(i),False,item.get('question') if valid else 'Malformed decision',
                    'Resolve in owner queue.' if valid else 'Route technical work back to agent.',
                    'Judgment' if valid else 'Major')


def render(r,folder,reviewed_at,model=None):
    """All published views use exactly the same canonical snapshot."""
    from .report import write
    from .dependencies import display_units
    units = display_units(r)
    folder.mkdir()
    values = references(r)
    numbers = {x['id']:x['raw_value'] for x in r['financial_facts']}
    numbers.update({x['id']:x['value'] for x in r['calculated_metrics']+r['assumptions']})
    def fill(text):
        return TOKEN.sub(lambda m:str(numbers[m[1]]),text)
    def safe(s):
        return escape(str(s)).replace('|','&#124;').replace('[','&#91;').replace('\n',' ')
    company = safe(r['company'])
    intro = [f'# {company}', '', f"{r['research_id']} · {r['research_type']} · {r['information_cutoff']}",'']
    claims = [f"- **{safe(c['kind'])}** {safe(fill(c['statement']))} ({safe(', '.join(c['refs']))})"
              for c in r['claims']]
    rows = ['','|ID|数值|币种 / 单位|期间及来源或计算|','|---|---:|---|---|']
    fact_ids = {x['id'] for x in r['financial_facts']}
    calculated = {x['id'] for x in r['calculated_metrics']}
    for k,item in values.items():
        ref = (f"{item['period']} · {item['source_id']} · {item['location']}" if k in fact_ids else
               f"{item['op']}({', '.join(item['inputs'])})" if k in calculated else fill(item['statement']))
        rows.append('|'+ '|'.join(map(safe,[k,numbers[k],' '.join(units[k]),ref]))+'|')
    monitor = []
    for t in r['investment_theses']:
        obj = {k:t.get(k) for k in FIELDS}
        for k in ('invalidation_conditions','contradicting_evidence'):
            obj[k] = [fill(x) for x in t[k]]
        obj['confidence_basis'] = fill(t['confidence_basis'])
        obj.update(statement=fill(t['statement']),last_verified_at=reviewed_at,status='REVIEWED',
                   values={k:numbers[k] for k in t['key_metrics']})
        monitor.append(obj)
    summary = intro+claims+rows
    full = summary+['','## 核心假设']+['- '+safe(t['statement']) for t in monitor]
    for k in ('risks','catalysts','counter_evidence','invalidation_conditions','unresolved_questions'):
        full += ['', '## '+k]+['- '+safe(fill(x)) for x in r[k]]
    for k in ('changes','comparison','previous_thesis','earnings_period'):
        if k in r:
            full += ['', '## '+k, safe(fill(r[k]))]
    full += ['', '## 监测']+[f"- {safe(m['metric'])} · {safe(m['next_review'])}" for m in r['monitoring_requirements']]
    full += ['', '## 来源']+[f"- {safe(s['id'])} · {safe(s['locator'])} · {safe(s['published_at'])}" for s in r['sources']]
    val = intro+['## 估值',safe(r['valuation_reference'] or '未提供独立估值模型')]+rows
    if model:
        scenarios = ['','## 每股情景估值 · '+safe(r['security_identity']['currency'])]
        for case in model['saved_output']['scenario_results']:
            value = case.get('equity_bridge',case)['value_per_share']
            scenarios.append(f"- {safe(case['name'])} · {safe(value)}")
        val += scenarios
        full += scenarios
        summary += scenarios
        write(folder/'valuation.json',model['saved_output'])
    for name,lines in [('research',full),('executive',summary),('valuation',val)]:
        (folder/(name+'.md')).write_text('\n'.join(lines)+'\n',encoding='utf-8')
    write(folder/'research.json',dict(r,validation_status='PASS'))
    write(folder/'theses.json',dict(research_id=r['research_id'],theses=monitor,values=numbers,
                                    monitoring_requirements=r['monitoring_requirements']))
