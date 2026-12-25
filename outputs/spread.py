"""Indicative listing-currency CAPM and WACC. Numeric rates are fractions.
Run after prices.py and asia.py. No daily history is backfilled or forward-filled.
A local sovereign yield is a proxy and can carry sovereign credit risk. ERP
and tax follow listing geography, not the issuer's revenue or actual domicile.
"""
import re, csv, datetime as dt, json, math, statistics as st, subprocess, sys
from collections import Counter
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import quote
O=Path(__file__).resolve().parent
W=O.parent/'work'
CACHE=W/'spread'
TV='https://scanner.tradingview.com/global/scan'
CHART='https://query1.finance.yahoo.com/v8/finance/chart/{}?range=2y&interval=1d'
ERP_URL='https://pages.stern.nyu.edu/~adamodar/pdfiles/blog/countryrisk2026.pdf#page=18'
# Damodaran July 2026 total country ERP, not the incremental country premium.
PARAMS={'US':('^GSPC','SP:SPX',.0442,.21,'united-states'),
        'HK':('^HSI','HSI:HSI',.0494,.165,'hong-kong-sar'),
        'CN':('510300.SS','SSE:000300',.0507,.25,'peoples-republic-of-china')}
FIELDS=['name','total_debt','market_cap_basic','close','currency','return_on_invested_capital','ebitda','time']
EXTRA=[]

def numeric(v):
    try:
        n=float(v)
        return n if math.isfinite(n) else None
    except (ValueError,TypeError):return None

def read(url,p,offline,symbols=None):
    if p.exists():return json.loads(p.read_text())
    if offline:raise ValueError('Missing cache '+str(p))
    cmd=['curl','-fsSL','--max-time','20','--retry','1','-A','Mozilla/5.0']
    if symbols:cmd+=['-H','Content-Type: application/json','-d',json.dumps({'symbols':symbols,'columns':FIELDS})]
    a=json.loads(subprocess.check_output(cmd+[url]))
    if symbols:
        if not a.get('data'):raise ValueError('Empty market scan')
        a['retrieved']=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    elif len(a['chart']['result'][0]['timestamp'])<200:raise ValueError('Short benchmark history')
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(a));tmp.replace(p)
    return a

def weekly(j,sym,day):
    data=j['chart']['result'][0]
    if data['meta']['symbol']!=sym:raise ValueError('symbol mismatch')
    tz=ZoneInfo(data['meta']['exchangeTimezoneName'])
    points={}
    for t,v in zip(data['timestamp'],data['indicators']['adjclose'][0]['adjclose'],strict=True):
        d=dt.datetime.fromtimestamp(t,tz).date()
        if v and v>0 and d<=day and math.isfinite(v): points[d]=v
    return points

def fit(xs,ys,day):
    # Exact shared dates, last traded day in completed ISO weeks. Skip gapped weeks.
    w={}
    start=day-dt.timedelta(days=day.weekday())
    for d in sorted(xs.keys() & ys.keys()):
        i=(start-d).days
        if 1<=i<=735:w[(i-1)//7]=d
    pairs=[(xs[d]/xs[w[i+1]]-1,ys[d]/ys[w[i+1]]-1) for i,d in w.items()
           if i+1 in w and 3<=(d-w[i+1]).days<=11]
    n=len(pairs)
    if n<26:return n,None
    x,y=zip(*pairs)
    var=st.variance(y)
    return n,st.covariance(x,y)/var if var>0 else None

def credit(debt,ebitda):
    # Scenario ladder for a pre-tax spread; not a bond quote or a rating.
    if debt==0:return 0
    if ebitda is None:return .025
    if ebitda<=0:return .06
    x=debt/ebitda
    return .01 if x<1.5 else .02 if x<3 else .035 if x<5 else .06

def ratio_from_reports(r):
    # Local, original listing only. Cross-listed share classes may have other leverage.
    path=W/'asia'/'funds'/(r['symbol']+'.ratios')
    if not path.is_file():return None
    text=path.read_text()
    code,ex=r['symbol'].split('.')
    tag={'HK':'HKG','SS':'SHA','SZ':'SHE'}.get(ex)
    if f'({tag}:{code})' not in text[:12000]:return None
    body=text.partition('financialData:{')[2].partition('}')[0]
    if not body.startswith('datekey:["TTM"'):return None
    m=re.search(r'\bdebtebitda:\[([^,\]]+)',body)
    return numeric(m[1]) if m else None

def key(tv,m):
    ex,s=tv.split(':')
    if m=='US':return s.replace('.','-')
    if m=='HK':return s.zfill(4)+'.HK'
    return s.zfill(6)+('.SS' if ex=='SSE' else '.SZ')

def build(rows,offline=False):
    out={}
    for m,(index,group,erp,tax,iso) in PARAMS.items():
        items=[r for r in rows if r.get('market')==m]
        if not items:continue
        date=max(str(r['date']) for r in items)
        folder=CACHE/date
        folder.mkdir(exist_ok=True,parents=True)
        yields=read(TV,folder/'rates.json',offline,{'tickers':['TVC:'+a+'10Y' for a in PARAMS]})
        risk=next(r['d'] for r in yields['data'] if r['s']=='TVC:'+m+'10Y')
        rf=risk[3]/100
        if not -.01<rf<.20:raise ValueError('yield outside expected range')
        snap=read(TV,folder/(m+'.json'),offline,{'groups':[{'type':'index','values':[group]}]})
        quotes=snap['data'][:]
        if m=="US" and EXTRA:quotes+=read(TV,folder/'watch.json',offline,{'tickers':EXTRA})['data']
        by={key(x['s'],m):x for x in quotes}
        url=CHART.format(quote(index))
        series=weekly(read(url,folder/(m+'-index.json'),offline),index,dt.date.fromisoformat(date))
        if (dt.date.fromisoformat(date)-max(series)).days>6:raise ValueError('benchmark stale')
        for r in items:
            s=r['symbol']
            day=dt.date.fromisoformat(str(r['date']))
            tv=by.get(s,{'s':None,'d':[None]*len(FIELDS)})
            _,debt,cap,px,ccy,roi,ebitda,_=tv['d']
            notes=[]
            if ccy and ccy!=r.get('currency',ccy):
                debt=cap=roi=ebitda=None
                notes.append('报价币种不匹配')
            p=(W/'prices'/str(day)/(s+'.json')) if m=='US' else (W/'asia'/str(day)/(s+'.chart'))
            try:n,b=fit(weekly(json.loads(p.read_text()),s,day),series,day)
            except (ValueError,IndexError,KeyError,TypeError,OSError):n,b=0,None
            if b is None:
                beta=1.
                notes.append('有效周数不足或行情缺失，β 用市场代理 1')
            else:
                beta=(2*b+1)/3
                notes.append(f'{n} 周回归 β 向 1 收缩三分之一')
                if n<52:notes.append('短样本')
            if beta<0:notes.append('β 为负，股权成本可能低于国债收益率')
            if m=='CN':notes.append('沪深300用 510300 ETF 代理')
            ke=rf+beta*erp
            beta_reg=beta
            financial=r.get('sector') in ('Financials','Financial Services','Finance')
            z=dict(ke=ke,beta=beta,beta_raw=b,beta_reg=beta_reg,benchmark=index,n=n,rf=rf,erp=erp,wd=None,we=None,kd=None,tax=None,
                   wacc=None,spread=None,roic_used=None,source=url,erp_url=ERP_URL,erp_period='2026-07',
                   rf_url='https://www.tradingview.com/symbols/TVC-'+m+'10Y/',
                   rf_date=str(dt.datetime.fromtimestamp(risk[7],dt.timezone.utc).date()),
                   retrieved=yields['retrieved'],tv_symbol=tv['s'],capital_url=TV,
                   tax_url='https://taxsummaries.pwc.com/'+iso+'/corporate/taxes-on-corporate-income',
                   debt=debt,cap=cap,ebitda=ebitda,capital_retrieved=snap['retrieved'])
            if financial:notes.append('金融业仅估股权成本')
            else:
                if debt is not None and debt>=0 and cap and cap>0:
                    wd=debt/(cap+debt)
                    cs=credit(debt,ebitda)
                    notes.append('账面债务与市值加权，信用利差为杠杆情景估计')
                    z['debt_ebitda']=debt/ebitda if ebitda else None
                    if debt and ebitda is None:
                        ratio=ratio_from_reports(r) if m!='US' else None
                        if ratio is not None and ratio!=0:
                            cs=credit(ratio,1) if ratio>0 else .06
                            z['debt_ebitda']=ratio
                            z['ratio_url']=(r.get('financial_url') or '')+'ratios/'
                            notes.append('杠杆取 StockAnalysis 滚动债务/EBITDA')
                        else:notes.append('缺 EBITDA，信用利差假设 2.5%')
                else:
                    de=numeric(r.get('debt_equity'))
                    wd=de/(1+de) if de is not None and de>=0 else None
                    cs=.025
                    notes.append('使用账面 D/E 权重，信用利差假设 2.5%' if wd is not None else '资本结构缺失')
                if wd is not None:
                    kd=rf+cs
                    wacc=ke*(1-wd)+wd*kd*(1-tax)
                    if wacc<=.03:notes.append('资本成本较低，需复核永续增长率与折现率间距')
                    z.update(wd=wd,we=1-wd,kd=kd,tax=tax,wacc=wacc)
                roic=numeric(r.get('roic'))
                if roic is None and roi is not None:
                    roic=roi/100
                    notes.append('ROIC 使用 TradingView 口径')
                if roic is None:notes.append('未取得当前 ROIC')
                if r.get('sector')=='Real Estate':notes.append('房地产需另核资产计量与折旧')
                z['roic_used']=roic
                if roic is not None and z['wacc'] is not None:z['spread']=roic-z['wacc']
            z['basis']='，'.join(notes)
            import betas
            betas.apply(r,z)
            out[s]=z
    tmp=W/'spread.tmp'
    tmp.write_text(json.dumps(out,ensure_ascii=False,allow_nan=False,indent=2));tmp.replace(W/'spread.json')
    print('CAPM/WACC',len(out),{k:sum(x[k] is not None for x in out.values()) for k in ('beta_raw','ke','wacc','spread')})
    return out

def refresh(rows):
    import betas
    path=W/'spread.json'
    out=json.loads(path.read_text())
    by={r['symbol']:r for r in rows}
    for symbol,capital in out.items():
        row=by.get(symbol)
        if row: betas.apply(row,capital)
    tmp=W/'spread.tmp'
    tmp.write_text(json.dumps(out,ensure_ascii=False,allow_nan=False,indent=2));tmp.replace(path)
    print('Bottom-up beta',len(out))
    return out

if __name__=='__main__':
    path=Path(sys.argv[1]) if len(sys.argv)>1 and sys.argv[1] not in ('--offline','--refresh') else O/'screen.csv'
    with path.open(encoding='utf-8-sig') as f:rows=list(csv.DictReader(f))
    if '--refresh' in sys.argv: refresh(rows)
    else: build(rows,'--offline' in sys.argv)
