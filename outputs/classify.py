"""Rule-based research triage. Each threshold is a modelling choice, not a forecast."""
from statistics import median, pstdev
from math import isfinite
from cycles import exposure,asian_exposure

def valid(v):
    return isinstance(v,(int,float)) and isfinite(v)

def stability(values, floor):
    return max(0,1-pstdev(values)/max(abs(median(values)),floor))

def analyse(r,history):
    # Compare fiscal years only. Missing cash flow or operating return is never zero.
    a=sorted((x for x in history if x.get('end') and x['end']<=r['date']),key=lambda x:x['end'])[-10:]
    a=[x for x in a if valid(x.get('revenue')) and x['revenue']>0 and valid(x.get('op'))]
    n=len(a)
    m=[x['op']/x['revenue'] for x in a]
    f=[x['fcf']/x['revenue'] for x in a if valid(x.get('fcf'))]
    c=[x['capex']/x['revenue'] for x in a if valid(x.get('capex'))]
    roi=[x['roic'] for x in a if valid(x.get('roic'))]
    growth=[y['revenue']/x['revenue']-1 for x,y in zip(a,a[1:]) if y['year']==x['year']+1]
    cycle,why=asian_exposure(r['industry']) if r.get('market') in ('CN','HK') else exposure(r['symbol'],r.get('industry') or '')
    excluded=r['sector'] in ('Financials','Financial Services','Real Estate')
    recent=n>=5 and int(r['date'][:4])-int(a[-1]['end'][:4])<=2
    mm=median(m) if recent else None
    rr=median(roi) if recent and len(roi)>=5 and not excluded else None
    om=r.get('op_margin')
    ratio=om/mm if mm and mm>0 and valid(om) else None
    parts={}
    if recent and not excluded and min(len(roi),len(c),len(f))>=5 and len(growth)>=4:
        parts=dict(资本回报=25*stability(roi,.10),营业利润率=20*stability(m,.05),
                   自由现金流=20*stability(f,.05),营收增速=15*max(0,1-pstdev(growth)/.30),
                   逆境韧性=10*max(0,min(1,min(m)/mm)) if mm>0 else 0,
                   资本开支=10*stability(c,.02))
    score=round(sum(parts.values()),1) if parts else None
    group='待核验'
    leverage=r.get('debt_equity')
    sound=valid(leverage) and 0<=leverage<=1.5
    proven=rr is not None and rr>=.15 and mm>=.08 and len(f)>=5 and sum(x>0 for x in f)/len(f)>=.8
    if excluded: reason='金融及房地产需单独定义资本和现金流'
    elif cycle=='high':
        group='周期股'
        reason='行业周期暴露高，需按中周期利润估值'
    elif cycle=='unknown': reason='行业暴露待确认'
    elif not recent or not valid(om): reason='近期财务快照或有效经营历史不足'
    elif proven and (ratio<=.70 or (ratio<=.85 and mm-om>=.03)):
        group='困境反转'
        reason=f'历史经营质量达标，营业利润率低于中位数 {(mm-om)*100:.1f} 个百分点（相对下降 {1-ratio:.1%}）'
        if not sound: reason+='，需额外核查偿债压力'
    elif proven and score is not None and score>=70 and sound and .70<ratio<=1.5 and min(m)>0 and om>=.08:
        group='优质复利'
        reason='持续盈利、历史回报及现金流达标，经营可预测性至少 70 分'
    elif score is None: reason='估算 ROIC 或其他年度数据不足，未计总分'
    elif not proven: reason='历史回报、利润率或正现金流年数未达标'
    elif ratio>1.5: reason='当前利润率高于历史中位数 1.5 倍，先排查异常高盈利'
    elif score<70: reason='经营可预测性不足 70 分，未见足够的反转证据'
    else: reason='杠杆、当前利润率或历史亏损未通过复利筛选'
    quality_pool=group=='优质复利'
    original=r['drop'] or r['deep']
    dd=r.get('dd52')
    signal=original or (quality_pool and valid(dd) and dd<=-.10)
    tier=''
    if quality_pool:
        tier=('原深跌信号' if original else '数据不足' if not valid(dd) else
              '回撤20%至不足30%' if dd<=-.20 else '回撤10%至不足20%' if dd<=-.10 else
              '回撤5%至不足10%' if dd<=-.05 else '回撤不足5%')
    return dict(group=group,quality_pool=quality_pool,tier=tier,selected=signal and group!='待核验',score=score,years=n,
       cycle=cycle,cycle_reason=why,reason=reason,median_margin=mm,median_roic=rr,
       margin_ratio=ratio,roic_years=len(roi),fcf_years=len(f),positive_fcf=sum(x>0 for x in f),
       parts={k:round(v,1) for k,v in parts.items()},annual=[{k:x.get(k) for k in ('year','end','revenue','op','fcf','capex','roic')} for x in a],
       compound=signal and group=='优质复利',cyclical=signal and group=='周期股',
       recovery=signal and group=='困境反转',pending=signal and group=='待核验')
