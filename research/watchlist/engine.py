"""Deterministic close-of-session transitions. No orders and no valuation writes."""
from datetime import date
from research.validation.record import fingerprint
from .catalog import POLICY, UNKNOWN, listing, share_class
from .quotes import positive

DEFAULT=[(1,'P3','初步复核'),(.9,'P2','提高研究优先级'),(.8,'P1','深度复核'),(.7,'P0','检查错误定价及价值陷阱')]
TRAPS='周期高点 永久盈利下降 资产负债恶化 不可持续现金流 资本开支跃升 稀释加快 资本配置恶化 技术替代 模型失效 监管临床法律事件'.split()
LEVELS={'P3':1,'P2':2,'P1':2,'P0':3}


def days(a,b):
    return (date.fromisoformat(a)-date.fromisoformat(b)).days


def equivalent(price,shares_per_old=1,fx=1):
    """New units per old security, target currency per source currency."""
    if not all(map(positive,(price,shares_per_old,fx))):
        raise ValueError('Missing conversion')
    return price*fx/shares_per_old


def normalize(v,q,day,opt):
    """Convert only an explicitly bound secondary quote, never infer ADR parity."""
    action=opt.get('conversion')
    if not action:
        return q
    if (not action.get('source') or action.get('day')!=day or action.get('model')!=v.get('id')
            or action.get('target')!=v['symbol'] or action.get('currency')!=q.get('currency')
            or action.get('symbol')!=q.get('symbol') or action.get('market')!=q.get('market')
            or action.get('exchange')!=q.get('exchange') or q.get('date')!=day
            or not all(map(positive,[q.get('price'),action.get('shares_per_old'),action.get('fx')]))):
        return {}
    return dict(q,raw=q['price'],conversion=action,symbol=v['symbol'],market=v['market'],
                currency=v['currency'],exchange=v['venues'][0],history={},
                price=equivalent(q['price'],action['shares_per_old'],action['fx']))


def levels(v,override):
    if override.get('record',v['path'])!=v['path']:
        override={}
    if 'levels' in override:
        return override['levels'],override['source']
    if v.get('levels') is not None:
        return v['levels'],v['path']
    if v['kind'] not in ('operating','holding'):
        return [],'需专属规则'
    return [[v['values'][1]*ratio,k,label] for ratio,k,label in DEFAULT],'系统默认研究规则'


def drawdown(series):
    peak=0
    worst=0
    if len(series)<2:
        return None
    for _,p in sorted(series.items()):
        peak=max(peak,p)
        worst=min(worst,p/peak-1)
    return worst


def transition(memory,day,p,lines,key,policy=POLICY):
    if memory.get('day','')>day:
        return [],'STALE'
    reset=memory.get('key')!=key
    reason=('首次纳入' if not memory else '模型或规则更新') if reset else '向下穿越'
    if reset:
        old=memory.get('lines',{})
        memory.update(key=key,lines={str(x[0]):old[str(x[0])] for x in lines if str(x[0]) in old})
    elif memory.get('day')==day:
        return [],'DUPLICATE'
    hit=[]
    for limit,priority,action in lines:
        if not positive(limit) or priority not in LEVELS:
            raise ValueError('Invalid trigger')
        line=memory['lines'].setdefault(str(limit),dict(armed=True))
        if p>limit*(1+policy['rearm']):
            line['armed']=True
        if p<=limit and line['armed']:
            line['armed']=False
            if not line.get('last') or days(day,line['last'])>=policy['cooldown_days']:
                line['last']=day
                hit.append([limit,priority,action])
    memory.update(day=day,price=p)
    return hit,reason


def usable(v):
    b,m,h=v['values']
    return not v['failures'] and all(map(positive,(b,m,h))) and b<=m<=h


def update(c,q,day,state,policy=POLICY,as_of=None):
    t=c['ticker']
    v=listing(c)
    opt=policy['overrides'].get(t,{})
    q=normalize(v,q,day,opt)
    c.update(quote=None,lines=[],metrics={},series={},rule=UNKNOWN,zone=UNKNOWN,trigger='未触发',
             listing={k:v[k] for k in ('market','currency','symbol')})
    memory=state.setdefault('memory',{}).setdefault(t,{})
    valid=(q.get('symbol')==v['symbol'] and q.get('currency')==v['currency'] and
           q.get('market')==v['market'] and q.get('date')==day and positive(q.get('price')) and
           (not v['venues'] or q.get('exchange') in v['venues']) and
           q.get('status','ACTIVE')=='ACTIVE' and opt.get('status','ACTIVE')=='ACTIVE' and
           day>=memory.get('day',''))
    if valid:
        c['quote']={k:q.get(k) for k in ('price','date','currency','source','symbol','raw','conversion')}
    else:
        c['trigger']='行情不可用'
    if not c['versions']:
        return
    age=days(as_of or day,v['date'])
    c['metrics']['age']=age
    previous=None
    for item in c['versions']:
        same=(previous and item['security']!=UNKNOWN and item['cik'] not in (None,UNKNOWN,'') and
              share_class(item['security'])==share_class(previous['security']) and
              all(item[k]==previous[k] for k in ('currency','symbol','exchange','cik')) and
              not opt.get('corporate_action_pending') and not opt.get('conversion') and
              not any((previous['price_date'] or previous['date'])<d<=day for d in q.get('splits',[])))
        item.pop('value_change',None)
        if same and usable(previous) and usable(item):
            item['value_change']=item['values'][1]/previous['values'][1]-1
        previous=item
    conflicts=[s for s in q.get('splits',[]) if (v['price_date'] or v['date'])<s<=day]
    if (c.get('open_reviews') or not usable(v) or age<0 or age>opt.get('max_age_days',policy['max_age_days'])
            or opt.get('invalidated') or conflicts or opt.get('corporate_action_pending')):
        c.update(status='REVALUATION REQUIRED',trigger='禁用',reason=c.get('open_reviews') or v['failures'] or conflicts or opt.get('invalidated') or '日期、证券或情景待复核')
        return
    lines,source=levels(v,opt)
    c.update(lines=lines,rule=source)
    if not valid:
        return
    p=q['price']
    low,base,high=v['values']
    start=v.get('price_date') or v['date']
    series={d:x for d,x in q.get('history',{}).items() if start<=d<=day and positive(x)}
    series[day]=p
    c['series']=series
    prior=c['versions'][-2] if len(c['versions'])>1 else None
    if prior and 'value_change' in v and positive(prior['price']):
        c['metrics'].update(price_since_prior=p/prior['price']-1,
                            gap_change=(base-prior['values'][1])-(p-prior['price']))
    change=p/v['price']-1 if positive(v.get('price')) else None
    target=max((x for x,_,_ in lines if x<p),default=None)
    c['metrics'].update(discount=1-p/base,upside=base/p-1,bear=low/p-1,bull=high/p-1,
        target=target,distance=target/p-1 if target else None,price_change=change,
        drawdown=drawdown(series) if start in series else None,value_change=v.get('value_change'),
        position='低于 Bear' if p<low else 'Bear – Base' if p<base else 'Base – Bull' if p<=high else '高于 Bull')
    inside=[x for x in lines if p<=x[0]]
    c['zone']=min(inside,key=lambda x:x[0])[2] if inside else ('接近估值' if p<=base*1.2 else '正常观察')
    if inside:
        c['trigger']='区间内'
    if day<v['date']:
        # Display today's valuation against the last close without replaying a prior session.
        c['trigger']='等待估值后收盘'
        return
    key=fingerprint(v['id'],lines,v['symbol'],v['currency'])
    prior_lines=memory.get('lines',{})
    prior_depth=sum(not x['armed'] for x in prior_lines.values())
    hit,why=transition(memory,day,p,lines,key,policy)
    if why=='模型或规则更新' and prior_depth:
        # A repricing within the same default band is not another drop.
        if source=='系统默认研究规则' and len(inside)<=prior_depth:
            return
    if not hit:
        return
    limit,priority,action=min(hit,key=lambda x:(x[1],x[0]))
    uid=fingerprint(t,day,key)
    tasks=state.setdefault('tasks',{})
    if uid in tasks:
        return
    c['trigger']='新触发'
    tasks[uid]=dict(id=uid,ticker=t,day=day,reason=why,hits=hit,priority=priority,action=action,
        issuer={k:v[k] for k in ('cik','security','exchange')},
        level=LEVELS[priority],status='RESEARCH_PENDING',model=v['id'],path=v['path'],line=limit,
        quote=c['quote'],metrics=c['metrics'],research_price=v['price'],valuation_date=v['date'],
        base=base,rule=source,checks=['身份、收盘、模型检查及区间计算'],evidence=[q.get('source'),v['path']],
        unresolved=['股价变化是否伴随内在价值变化？','公告与最新原件、模型适用性、反证及独立复核',*TRAPS],
        decisions=[])


def notification(task):
    q=task['quote']
    change=task['metrics']['price_change']
    delta=f'{change:.1%}' if change is not None else UNKNOWN
    return (f"{task['ticker']} {task['reason']} · 触及 {q['currency']} {task['line']:.2f} 研究线\n"
            f"- 最新价格 {q['price']:.2f}（{q['date']}） · 上次研究价格 {task['research_price']} · 变化 {delta}\n"
            f"- 原基准估值 {task['base']:.2f} · 折价 {task['metrics']['discount']:.1%} · 估值日 {task['valuation_date']}\n"
            f"- {task['priority']} · {task['action']} · 复核进度 {task['status']}\n"
            f"- 已完成 {task['checks']} · 证据 {task['evidence']}\n"
            f"- 待核实 {task['unresolved']} · 待判断 {task['decisions']} · {task['id']}")
