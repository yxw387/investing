"""Recurring infrastructure cash-flow screen and two-stage dividend discount model."""
import json, statistics, math, sys, datetime as dt
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import asia,dcf
W=Path(__file__).resolve().parents[1]/'work'
def load(key):
    return json.loads((W/(key+'.json')).read_text())
def coverage(row):
    s,i=row['symbol'],row.get('industry','')
    if s=='000301.SZ':return None # Shenghong's core business is chemicals
    if row['sector']=='Utilities' or i in ('Electric Utilities','Alternative Power Generation','Gas Distributors'):return '公用事业'
    if i in ('Telecom Services','Wireless Telecommunications','Major Telecommunications','Specialty Telecommunications'):return '电信运营'
    if i in ('Waste Management','Oil & Gas Midstream','Railroads','Other Transportation') and s!='WAB' or s=='601018.SS':return '基础设施'
def requested_markets():
    if '--markets' in sys.argv:
        raw=sys.argv[sys.argv.index('--markets')+1]
        return [item.strip().upper() for item in raw.split(',') if item.strip()]
    return ['US','CN','HK']
def universe():
    markets=requested_markets()
    a,h=([],{})
    if {'CN','HK'} & set(markets):
        a,asia_hist,_=asia.load(True)
        a=[x for x in a if x['market'] in markets]
        h.update(asia_hist)
    if 'US' in markets:
        h.update(load('history'))
        q={r['symbol']:r for r in load('quality')}
        us=[{**q.get(r['symbol'],{}),**r,'market':'US','currency':'USD'} for r in load('prices')]
    else:
        us=[]
    return [r for r in us+a if coverage(r)],h
def prepare(rows):
    def get(r):
        for k in dcf.pages:
            try:dcf.report(r,k,False)
            except ValueError as exc:print(r['symbol'],exc,flush=True)
    with ThreadPoolExecutor(2) as pool:list(pool.map(get,{dcf.root(r):r for r in rows}.values()))
    for cc in ['CNYHKD','USDHKD']:
        try:dcf.fetch('https://query1.finance.yahoo.com/v8/finance/chart/'+cc+'=X?range=1mo&interval=1d',dcf.W/cc,'fx',False)
        except Exception as exc:print(exc)
if __name__=='__main__' and '--download' in sys.argv:
    rows,hist=universe()
    print(len(rows),flush=True)
    prepare(rows)
    sys.exit()

def at(arr,key,j):
    v=arr.get(key,[])
    return v[j] if j<len(v) else None

def statements(row):
    import re
    raw=[dcf.report(row,k,True) for k in dcf.pages]
    i,b,c=[dcf.parse(txt) for txt in raw]
    if len({(x['ccy'],tuple(x['periods'])) for x in (i,b,c)})!=1:
        raise ValueError('三张财务报表的财年或币种未对齐')
    if len(i['periods'])<6:raise ValueError('五份可比年报不足')
    prior=raw[1].split('financialData:{',1)[1].split('prior:{',1)[-1].split('}',1)[0]
    year=re.search(r'fiscalYear:\["(\d{4})"\]',prior)
    # Fiscal years can close in early January of the following calendar year.
    fiscal=re.search(r'fiscalYear:\[([^\]]+)\]',raw[1].split('financialData:{',1)[1].split('}',1)[0])
    years=re.findall(r'"(\d{4})"',fiscal[1]) if fiscal else []
    if year and len(years)==len(i['periods']) and int(year[1])==int(years[-1])-1:
        for k in ['debt','equity','cashneq']:
            v=re.search(r'\b'+k+r':\[([-+.0-9eE]+)\]',prior)
            if v and k in b:b[k].append(float(v[1]))
    return i,b,c

def repair(row,history,i,b,c):
    h=[dict(v) for v in history]
    def invested(j):
        eq,debt,cash=(at(b,k,j) for k in ('equity','debt','cashneq'))
        if None not in (eq,debt,cash) and eq+debt>cash:return eq+debt-cash
    fixes={}
    for v in h:
        if v['end'] not in i['periods'][1:]:continue
        j=i['periods'].index(v['end'])
        op=at(i,'opinc',j)
        if op is None:op=at(i,'ebit',j)
        cap,cf=at(c,'capex',j),at(c,'ncfo',j)
        def put(key,val):
            if v.get(key) is None and val is not None:
                v[key]=val
                fixes[key]=fixes.get(key,0)+1
        put('op',op)
        put('revenue',at(i,'revenue',j))
        if cap is not None:
            put('capex',abs(cap))
            if cf is not None:put('fcf',cf-abs(cap))
        tax=at(i,'taxrate',j)
        if tax is None or not 0<=tax<=.50:tax=.21 if row['market']=='US' else .25
        begin,end=invested(j+1),invested(j)
        if begin and end and v.get('op') is not None:
            put('roic',v['op']*(1-tax)/((begin+end)/2))
    return h,fixes

def price(dps,ke,g,t,s):
    # s: -1 bearish, 0 central, 1 bullish.
    k=ke-.01*s
    growth=g+.02*s
    terminal=t+.005*s
    if k<=terminal:raise ValueError('折现率未高于永续增速')
    ratio=(1+growth)/(1+k)
    interim=dps*sum(ratio**y for y in range(1,6))
    tail=dps*ratio**5*(1+terminal)/(k-terminal)
    return interim+tail,tail

def stable(row,history,rates):
    sym=row['symbol']
    industry=coverage(row)
    rec=dict(qualified=False,method='两阶段股息折现',base=None,bull=None,bear=None,roic=rates.get('roic_used'),
             wacc=rates.get('wacc'),ke=rates.get('ke'),category=industry,details={},sources=[dcf.root(row)+k+'/' for k in dcf.pages])
    if sym=='600900.SS':rec['sources'].append('https://static.cninfo.com.cn/finalpage/2026-07-10/1225416894.PDF')
    info=rec['details']
    try:
        i,b,c=statements(row)
        h,fixes=repair(row,history,i,b,c)
        if fixes:
            rec['history']=h
            keys={'op':'营业利润或 EBIT','fcf':'自由现金流','capex':'资本开支','roic':'估算 ROIC','revenue':'营收'}
            info['补充年报']='、'.join(f'{keys[k]} {n} 年' for k,n in fixes.items())
            if 'roic' in fixes:info['回报口径']='税后营业利润或 EBIT ÷ 期初期末平均投入资本（权益＋债务－现金）。有效税率超出 0–50% 或缺失时美股取 21%，其余取 25%。'
        if rec['roic'] is None:
            vals=[x['roic'] for x in h[-5:] if x.get('roic') is not None]
            if vals:
                rec['roic']=statistics.median(vals)
                info['回报估计']=f'最近五个年度内 {len(vals)} 个有效 ROIC 的中位数'
        if at(i,'revenue',0) and at(i,'ebit',0) is not None:
            rec['op_margin']=at(i,'ebit',0)/at(i,'revenue',0)
        annual=i['periods'][1:6]
        if not 0<=(dt.date.fromisoformat(row['date'])-dt.date.fromisoformat(annual[0])).days<=550:
            raise ValueError('年报已过期或尚未到报告期')
        if any(not 330<=(dt.date.fromisoformat(x)-dt.date.fromisoformat(y)).days<=395 for x,y in zip(annual,annual[1:])):
            raise ValueError('年度间隔不可比')
        info['财报年度']=annual[-1]+' 至 '+annual[0]+' · '+i['ccy']
        def values(a,k):return [at(a,k,j) for j in range(1,6)]
        ds=values(i,'dps')
        opcf=values(c,'ncfo')
        revenue=values(i,'revenue')
        earnings=values(i,'epsdil')
        fcf=values(c,'fcf')
        problems=[]
        divcount=sum(bool(x and x>0) for x in ds)
        if divcount!=5:problems.append(f'近五年仅 {divcount} 年有可核实正股息')
        if any(x is None or x<=0 for x in opcf+revenue):
            problems.append('近五年经营现金流或营收缺失或未连续为正')
        else:
            margins=[x/y for x,y in zip(opcf,revenue)]
            cv=statistics.pstdev(margins)/statistics.mean(margins)
            info['经营现金流率']='近五年均值 {:.1%}，变异系数 {:.1%}'.format(statistics.mean(margins),cv)
            if cv>.35:problems.append('经营现金流率变异系数高于 35%')
        if None not in fcf:
            positive=sum(v>0 for v in fcf)
            info['资本开支后现金流']=f'近五年有 {positive} 年为正'+('，需复核再融资及稀释' if positive<3 else '')
        leverage_limit=7 if industry=='公用事业' else 5
        net,ebitda=at(b,'netcash',0),at(i,'ebitda',0)
        if net is None or not ebitda or ebitda<=0:problems.append('净债务或正 EBITDA 不可核实')
        else:
            leverage=-net/ebitda
            info['净债务 / EBITDA']=f'{leverage:.2f} 倍（上限 {leverage_limit} 倍）'
            if leverage>leverage_limit:problems.append(f'净债务 / EBITDA 高于 {leverage_limit} 倍')
        if not all(x and x>0 for x in earnings[:3]):problems.append('近三年摊薄每股盈利未连续为正')
        if divcount==5:
            info['每股股息（新至旧）']=' / '.join(f'{x:.4f}' for x in ds)
            if min(x/y for x,y in zip(ds,ds[1:]))<.8:problems.append('五年内年度股息下调超过 20%')
            if all(x and x>0 for x in earnings[:3]):
                payout=sum(ds[:3])/sum(earnings[:3])
                info['三年累计派息率']=f'{payout:.1%}'
                if payout>.9:problems.append('三年累计派息率高于 90%')
                if not at(i,'epsdil',0) or at(i,'epsdil',0)<ds[0]:problems.append('滚动每股收益无法覆盖上年股息')
            if all(v and v>0 for v in opcf[:3]):
                dividends=[at(c,'totalDividendPaidCF',j) or at(c,'commonDividendCF',j) for j in (1,2,3)]
                if None not in dividends and sum(map(abs,dividends)):
                    cover=sum(opcf[:3])/sum(map(abs,dividends))
                    info['经营现金流覆盖股息']=f'近三年累计 {cover:.2f} 倍，未扣资本开支'
                    if cover<1.2:problems.append('经营现金流覆盖股息不足 1.2 倍')
                else:problems.append('三年现金股息支付数据不足')
        info['通过条件']='五年经营现金流与股息均为正，现金流率变异系数 ≤35%，单年减息 ≤20%。三年每年盈利，累计派息率 ≤90%，经营现金流覆盖股息 ≥1.2 倍，滚动每股盈利覆盖上年股息。净债务 / EBITDA 公用事业 ≤7 倍，其他 ≤5 倍。'
        if problems:raise ValueError('、'.join(problems))
        rec['qualified']=True
        rec['reason']=industry+'，五年经营现金流及分红连续为正，波动、杠杆和派息覆盖通过初筛'
        ke=rates.get('ke')
        if not ke or ke<=0 or ke>=.3:raise ValueError('股权成本待核验，暂缓估值')
        ke=max(ke,.05,(rates.get('rf') or 0)+.03)
        rec['discount_rate']=ke
        info['折现率下限']=f"CAPM 股权成本 {rates['ke']:.2%}。股息折现基准取股权成本、5%、当地无风险利率加 3 个百分点三者最高值，避免低 β 放大终值。"
        rec['sources']+=[rates[k] for k in ('rf_url','erp_url') if rates.get(k)]
        fx,day=dcf.fxrate(i['ccy'],row['currency'],row['date'])
        if i['ccy']!=row['currency']:
            info['换汇']=f"{day} · 1 {i['ccy']} = {fx:.5f} {row['currency']}"
            rec['sources'].append('https://finance.yahoo.com/quote/'+i['ccy']+row['currency']+'=X/history/')
        historical=(ds[0]/ds[-1])**.25-1
        d0=min(ds[0],statistics.median(ds[:3])*1.15)*fx
        g=min(.05,max(-.02,historical))
        t=min(.015,max(0,g),ke-.025)
        vals=[price(d0,ke,g,t,n) for n in [-1,0,1]]
        bear,base,bull=[v[0] for v in vals]
        assert 0<bear<base<bull
        rec.update(base=base,bear=bear,bull=bull,dps=d0,growth=g,terminal_growth=t,terminal_weight=vals[1][1]/base)
        info['股息基数']=f"{d0:.4f} {row['currency']}，取上年与近三年中位数的 115% 中较小值"
        info['前五年股息增长']=f'{g:.2%}（五年数据复合增速 {historical:.2%}，限于 −2% 至 5%）'
        info['折现率与永续增速']=f'{ke:.2%} / {t:.2%}，终值占比 {vals[1][1]/base:.1%}'
        info['永续假设']='增速最低 0%，最高 1.5%，不超过正向首段增速或基准折现率减 2.5 个百分点。'
        info['情景变动']='悲观与乐观分别将基准折现率调高、调低 1 个百分点，同时将前期与永续增长反向调整 2 和 0.5 个百分点。'
    except (KeyError,TypeError,ValueError,IndexError,OSError) as e:
        rec['reason']=('符合初筛，' if rec['qualified'] else industry+'，')+str(e)
    return rec

def main():
    rows,hist=universe()
    if '--cached' not in sys.argv:prepare(rows)
    rates=load('spread')
    records={r['symbol']:stable(r,hist[r['symbol']],rates.get(r['symbol'],{})) for r in rows}
    tmp=W/'stable.tmp'
    tmp.write_text(json.dumps(records,ensure_ascii=False,allow_nan=False,indent=2))
    tmp.replace(W/'stable.json')
    print('Stable universe',len(records),'qualified',sum(v['qualified'] for v in records.values()),'valued',sum(v['base'] is not None for v in records.values()))
if __name__=='__main__':main()
