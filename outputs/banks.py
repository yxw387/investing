"""Bank excess-return scenarios. Nonbank financials receive a separate screen."""
import csv, json, sys, statistics, math, datetime as dt, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from dcf import root, fetch, parse, fxrate
DATA=Path(__file__).with_name('data')
MARKET_PARAMS=json.loads((DATA/'market_params.json').read_text())
BANK_REPORTS=json.loads((DATA/'bank_reports.json').read_text())
CCY_MARKET={'USD':'US','HKD':'HK','CNY':'CN'}

W=Path(__file__).resolve().parents[1]/'work'
C=W/'bank'
C.mkdir(exist_ok=True,parents=True)
def kind(r):
    i=r['industry']
    if r['symbol'] in ('000617.SZ','0267.HK'):return None
    if i in ('Major Banks','Regional Banks','Banks - Diversified','Banks - Regional'):return '银行'
    if i.startswith('Insurance - ') or i=='Multi-Line Insurance':return '保险'
    if i in ('Investment Banks/Brokers','Capital Markets','Asset Management','Investment Managers'):return '证券与资管'

def paths(r):
    name=r.get('issuer') or r['symbol']
    for k,ext in [('balance','balance-sheet/'),('ratios','ratios/')]:
        yield root(r)+ext,C/(name+'-'+k)

def prepare(rows):
    tasks=dict((p,url) for r in rows for url,p in paths(r))
    def save(p):
        try:
            if p.name.endswith('-ratios'):
                other=W/'asia'/'funds'/(p.name[:-7]+'.ratios')
                if other.exists() and time.time()-other.stat().st_mtime<86400 and 'financialData:{datekey:' in other.read_text():
                    p.write_text(other.read_text())
                    return
            fetch(tasks[p],p,'financial',False)
        except Exception as e:print(p.name,e,flush=True)
    with ThreadPoolExecutor(2) as pool:list(pool.map(save,tasks))

def getrows():
    return [r for r in csv.DictReader((W/'current.csv').open(encoding='utf-8-sig')) if kind(r)]

def official_report(symbol, period):
    item=(BANK_REPORTS.get('reports') or {}).get(symbol)
    if not item or not period:return None
    snap=BANK_REPORTS.get('period')
    if period==snap:return item, False
    try:
        age=(dt.date.fromisoformat(period)-dt.date.fromisoformat(snap)).days
    except (TypeError, ValueError):
        return None
    if 0<=age<=int(BANK_REPORTS.get('max_age_days') or 180):
        return item, True
    return None

def reporting_ke(row, listing_ke, report_ccy, spread):
    listing_ccy=row.get('currency')
    if not report_ccy or report_ccy==listing_ccy:
        return listing_ke, '上市币种股权成本'
    market=CCY_MARKET.get(report_ccy)
    params=MARKET_PARAMS.get(market) if market else None
    if not params:
        return listing_ke, '报表币种参数缺失，暂用上市币种股权成本'
    spread_row=spread.get(row['symbol'],{}) if isinstance(spread, dict) else {}
    beta=spread_row.get('beta')
    if not isinstance(beta,(int,float)):
        beta=1.0
    rf=params.get('rf_default')
    needle='TVC-'+market+'10Y'
    for item in (spread or {}).values():
        if needle in str(item.get('rf_url','')) and isinstance(item.get('rf'),(int,float)):
            rf=item['rf']
            break
    ke=rf+beta*params['erp']
    return ke, f'报表币种股权成本，{report_ccy} 无风险利率与 ERP'

def pct(x):return f'{x:.2%}' if x is not None else '缺失'
def val(a,k,i=0):
    seq=a.get(k,[])
    return seq[i] if i<len(seq) else None

def model(bv,roe,ke,g):
    # 5 years of excess returns, linearly fading to zero over years 6-10.
    result=bv
    for t in range(1,11):
        weight=min(1,(10-t)/5)
        result+=bv*(roe-ke)*weight/(1+ke)**t
        bv*=1+g
    return result

def evaluate(r,sp):
    s=r['symbol']; typ=kind(r)
    k=sp.get(s,{}).get('ke')
    backup=not isinstance(k,(float,int)) or not .01<k<.35
    if backup:k={'CN':.09,'US':.10,'HK':.10}[r['market']]
    raw=None if backup else k
    if typ=='银行': k=max(.08,k)
    sources=[url for url,p in paths(r)]
    d={'金融子类':typ,'股权成本':pct(k)+('（假设值，缺有效市场估计）' if backup else '（市场模型）')}
    a=dict(qualified=False,reason='',method='银行剩余收益' if typ=='银行' else typ+'观察',bear=None,base=None,bull=None,roe=None,ke=k,pb=None,bvps=None,details=d,sources=sources,subtype=typ,ke_fallback=backup)
    a['market_ke']=raw
    if typ=='银行' and raw is not None:
        d['股权成本']=pct(k)+'（市场模型 '+pct(raw)+'，基准折现率下限假设 8%）'
    try:
        b,q=[parse(p.read_text()) for _,p in paths(r)]
        if not b['period'] or not 0<=(dt.date.fromisoformat(r['date'])-dt.date.fromisoformat(b['period'])).days<=365:
            raise ValueError('报表期末日期需核验')
        if b['periods']!=q['periods'] or b['ccy']!=q['ccy']:raise ValueError('报表年份或币种不一致')
        fx,day=fxrate(b['ccy'],r['currency'],r['date'])
        if b['ccy']!=r['currency']:
            sources.append('https://finance.yahoo.com/quote/'+b['ccy']+r['currency']+'=X/history/')
            aligned, note=reporting_ke(r,k,b['ccy'],sp)
            k=aligned
            if typ=='银行': k=max(.08,k)
            a['ke']=k
            d['股权成本']=pct(k)+'（'+note+'）'
        bv=val(b,'bvps')
        if not bv or bv<=0:raise ValueError('普通股每股净资产非正或缺失')
        bv*=fx
        a.update(bvps=bv,pb=float(r['price'])/bv,period=b['period'],fx=fx,fx_date=day)
        d.update({'报告期末':b['period'],'每股净资产':f"{bv:.3f} {r['currency']}",'市净率':f"{a['pb']:.2f} 倍"})
        if fx!=1:d['报表折算']=f"{day} 每 {b['ccy']} 兑 {fx:.5f} {r['currency']}"
        annual=[]
        for i,t in enumerate(b['periods'][1:],1):
            annual.append(dict(date=t,roe=val(q,'roe',i),bvps=val(b,'bvps',i),equity=val(b,'totalCommonEquity',i)))
        a['annual']=annual
        rr=[x['roe'] for x in annual if x['roe'] is not None]
        trailing=val(q,'roe')
        a['roe']=trailing
        d['滚动 ROE（供应商口径）']=pct(trailing)
        d['年度 ROE']= ' · '.join(x['date'][:4]+' '+pct(x['roe']) for x in annual)
        if len(rr)<4:raise ValueError('有效年度 ROE 少于四期')
        med=statistics.median(rr)
        d['年度 ROE 中位数']=pct(med)
        for key,label in [('bvps','每股净资产'),('equity','普通股权益')]:
            series=[x for x in annual if x[key] and x[key]>0]
            if len(series)<3:continue
            end,start=series[0],series[-1]
            years=(dt.date.fromisoformat(end['date'])-dt.date.fromisoformat(start['date'])).days/365.25
            rate=(end[key]/start[key])**(1/years)-1
            a[key+'_growth']=rate
            d[label+'年化增速']=f"{start['date'][:4]}–{end['date'][:4]}  {pct(rate)}"
        if typ!='银行':
            a['reason']='需核验偿付能力与准备金，暂列观察' if typ=='保险' else '需另核验净资本、受托资产和费率，暂列观察'
            return a
        proxy=next((i for i in range(len(b['periods'])) if val(b,'grossLoans',i) and val(b,'allowanceForLoanLosses',i) is not None),None)
        if proxy is not None:
            obs=b['periods'][proxy] if proxy else b['period']
            d['损失准备 / 贷款总额']=obs+'  '+pct(abs(b['allowanceForLoanLosses'][proxy])/b['grossLoans'][proxy])+'（非不良率）'
        packed=official_report(s,b['period'])
        official=packed[0] if packed else None
        stale=packed[1] if packed else False
        if official:
            u,cet,npl,coverage,reported=official['url'],official.get('cet1'),official.get('npl'),official.get('coverage'),official.get('roe')
            sources.append(u)
            a.update(cet1=cet,npl=npl,coverage=coverage)
            d['核心一级资本充足率']=pct(cet)+('（标准法）' if s=='JPM' else '（集团）')
            if stale:d['监管快照']='报表期末晚于快照日期，沿用最近已核验监管数据'
            if npl is not None:
                d['不良贷款率']=pct(npl)
                d['拨备覆盖率']=pct(coverage)
                d['前三季度年化加权 ROE']=pct(reported)
            else:
                d['贷款损失准备 / 留存贷款']='1.75%（季报口径）'
        else:d['监管指标']='本次未核验核心一级资本与不良率'
        norm=(med+(trailing if trailing is not None else rr[0]))/2
        growth=min(.05,max(0,a.get('bvps_growth',0)),max(0,norm/2))
        d['常态 ROE']=pct(norm)+'（年度中位数与'+('滚动值' if trailing is not None else '最近有效年度值')+'均值）'
        d['超额回报']=pct(norm-k)
        d['模型假设']='前五年维持超额回报，之后等额收窄，第十年归零。净资产年增 '+pct(growth)
        d['增长假设']='每股净资产年化增速、常态 ROE 的一半与 5% 中取最小值，下限 0%'
        d['悲观 / 乐观']='ROE 下调 / 上调 2 个百分点，股权成本反向变动 1 个百分点'
        a.update(normal_roe=norm,spread=norm-k,g=growth,median_roe=med)
        for key,shift in [('bear',-1),('base',0),('bull',1)]:
            a[key]=model(bv,norm+shift*.02,k-shift*.01,growth)
        fails=[]
        if len(rr)<5 or min(rr)<.06:fails.append('五年 ROE 不齐或低于 6%')
        if trailing is None or trailing<k:fails.append('滚动 ROE 未覆盖股权成本或缺失')
        if norm-k<.015:fails.append('常态超额回报低于 1.5 个百分点')
        if a.get('bvps_growth',0)<=0:fails.append('每股净资产增长未证实')
        if not official:fails.append('资本与贷款质量待核验')
        elif cet<.10 or (npl is not None and (npl>.02 or coverage<1.5)):fails.append('资本或信贷指标未过筛')
        a['qualified']=not fails
        a['reason']='，'.join(fails) if fails else '五年 ROE 均达 6%，常态回报超股权成本至少 1.5 个百分点，每股净资产增长且核心一级资本率达 10%'
    except (ValueError,KeyError,IndexError,TypeError,OSError,ZeroDivisionError) as exc:
        a['reason']='数据待核验，'+str(exc)[:70]
    return a

def main():
    rows=getrows()
    if '--cached' not in sys.argv:
        prepare(rows)
        for pair in ('CNYHKD','USDHKD'):
            fetch('https://query1.finance.yahoo.com/v8/finance/chart/'+pair+'=X?range=1mo&interval=1d',W/'dcf'/pair,'fx',False)
    path=W/'spread.json'
    sp=json.loads(path.read_text()) if path.exists() else {}
    out={r['symbol']:evaluate(r,sp) for r in rows}
    tmp=W/'banks.tmp'
    tmp.write_text(json.dumps(out,ensure_ascii=False,allow_nan=False))
    tmp.replace(W/'banks.json')
    print('Financials',len(out),'valued',sum(x['base'] is not None for x in out.values()),'qualified',[s for s,x in out.items() if x['qualified']])
    print([(s,x['reason']) for s,x in out.items() if x['reason'].startswith('数据')])

if __name__=='__main__':main()
