"""Enterprise FCFF scenarios, expressed per share in listing currency."""
import csv,datetime as dt,math,statistics as st,json,re,subprocess,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
O=Path(__file__).resolve().parent
W=O.parent/'work'/'dcf'
W.mkdir(parents=True,exist_ok=True)
pages=('income-statement','balance-sheet','cash-flow-statement')
def root(row):
    if row['market']=='US':
        return 'https://stockanalysis.com/stocks/'+row['symbol'].lower().replace('-','.')+'/financials/'
    return row['financial_url']
def fetch(url,p,kind,offline):
    if p.exists() and (offline or time.time()-p.stat().st_mtime<18*3600):
        return p.read_text()
    if offline:raise ValueError('缺少报表缓存')
    args=['curl','-fsSL','--max-time','18','--retry','1']
    if kind=='fx':args+=['-A','Mozilla/5.0']
    b=subprocess.run(args+[url],capture_output=True)
    if b.returncode:raise ValueError(url+' 读取失败')
    text=b.stdout.decode()
    if kind=='fx':json.loads(text)
    elif 'financialData:{datekey:' not in text: raise ValueError('报表格式变化')
    t=p.with_suffix(p.suffix+'.tmp');t.write_text(text);t.replace(p)
    return text
def report(row,kind,offline):
    url=root(row)+kind+'/'
    text=fetch(url,W/((row.get('issuer') or row['symbol'])+'-'+kind),kind,offline)
    return text
def prepare(data,offline=False):
    items={root(r):r for r in data if r['quality_pool'] in (True,'True') or r.get('independent') is True}
    def get(row):
        try:
            for k in pages:report(row,k,offline)
        except Exception as exc: print(row['symbol'],str(exc),flush=True)
    with ThreadPoolExecutor(4) as pool:list(pool.map(get,items.values()))
    for cc in ['CNYHKD','USDHKD']:
        try:fetch('https://query1.finance.yahoo.com/v8/finance/chart/'+cc+'=X?range=1mo&interval=1d',W/cc,'fx',offline)
        except Exception as exc:print(exc)
if __name__=='__main__':prepare(list(csv.DictReader((O/'screen.csv').open(encoding='utf-8-sig'))))

def parse(txt):
    s=txt.split('financialData:{',1)[1].split('}',1)[0]
    data={}
    for k,v in re.findall(r'(\w+):\[([^\]]+)\]',s):
        if k=='datekey':
            if not v.startswith('"TTM"'):raise ValueError('无滚动报表')
            data['periods']=v.replace('"','').split(',')
        elif '"' not in v:
            data[k]=[float(a) if re.fullmatch(r'[-+.0-9eE]+',a) else None for a in v.split(',')]
    stamp=re.search('period ending (.{3} [0-9]+, [0-9]{4})',txt)
    data['period']=dt.datetime.strptime(stamp[1],'%b %d, %Y').date().isoformat() if stamp else data['periods'][1] if 'fiscalQuarter:["Q4"' in s else None
    data['ccy']=re.search('financial:"([A-Z]{3})"',txt)[1]
    return data
def fxrate(ccy,listing,date):
    if ccy==listing:return 1,date
    chart=json.loads((W/(ccy+listing)).read_text())['chart']['result'][0]
    sequence=[(dt.datetime.fromtimestamp(t,dt.timezone.utc).date().isoformat(),v) for t,v in zip(chart['timestamp'],chart['indicators']['quote'][0]['close']) if v]
    day,fx=max((day,v) for day,v in sequence if day<=date)
    if (dt.date.fromisoformat(date)-dt.date.fromisoformat(day)).days>5:raise ValueError('汇率过期')
    return fx,day
def inputs(row):
    i,b,c=[parse(report(row,k,True)) for k in pages]
    if c['period'] is None and c['capex'][0] is None:c['period']=i['period']
    if len({(x['period'],x['ccy']) for x in [i,b,c]})!=1 or i['periods']!=c['periods']:raise ValueError('报表期间或币种不一致')
    if not 0<=(dt.date.fromisoformat(row['date'])-dt.date.fromisoformat(i['period'])).days<=365:raise ValueError('财务期间需核实')
    fx,fxdate=fxrate(i['ccy'],row['currency'],row['date'])
    def first(d,key,default=None):
        val=d.get(key,[None])[0]
        return val if val is not None else default
    rev=i['revenue'];op=i['opinc']
    shares=first(i,'sharesDiluted') or first(i,'sharesBasic')
    if shares<=0 or min(rev[:4])<=0:raise ValueError('股本或营收无效')
    net=first(b,'netcash')
    if net is None:net=b['totalcash'][0]-b['debt'][0]
    minority=first(b,'minorityInterestBS',0)
    pref=first(b,'preferredStock',0)
    margins=[e/r for e,r in zip(op[1:4],rev[1:4])]
    margin=(op[0]/rev[0]+st.median(margins))/2
    taxes=[x for x in i.get('taxrate',[])[:4] if x is not None and 0<=x<=.5]
    tax=max(.12,min(.30,st.median(taxes))) if taxes else .21
    reinv=[];actual=None;raw=None;periods=[]
    for j in range(len(rev)):
        if j==1 and i['period']==i['periods'][1] and raw is not None:continue
        dep=c['totalDepAmorCF'][j]
        cap=c['capex'][j]
        wc=c['changeWorkingCapital'][j]
        if None in (dep,cap,wc,op[j]) or op[j]<=0:continue
        invested=abs(cap)-dep-wc
        rate=invested/(op[j]*(1-tax))
        if j==0:
            raw=rate;actual=(op[0]*(1-tax)-invested)/1e6
        else:
            reinv.append(rate);periods.append(i['periods'][j])
        if len(reinv)==3:break
    if len(reinv)<2:raise ValueError('再投资数据不足')
    historic=st.median(reinv)
    if i['periods'][4][:4]==i['periods'][1][:4]:raise ValueError('年度间隔异常')
    growth=(rev[1]/rev[4])**(1/3)-1
    roic=max(.10,min(.40,row['median_roic'])) if row.get('median_roic') else .15
    return dict(period=i['period'],ccy=i['ccy'],fx=fx,fxdate=fxdate,rev=rev[0]/1e6,op=op[0]/1e6,
      shares=shares/1e6,net=net/1e6,minority=(minority+pref)/1e6,margin=margin,tax=tax,
      g=max(-.03,min(.12,.5*growth+.015)),w=.09 if row['market']=='US' else .10,t=.025,
      historical=growth,roc=roic,invest=max(0,min(.85,historic if raw is None else (raw+historic)/2)),
      raw_reinvest=raw,actual=actual,inv_periods=periods,inv_med=historic,
      url=root(row))

def calculate(z,shift=0):
    g=z['g']+.03*shift
    w=z['w']-.01*shift
    t=z['t']+.005*shift
    rate=max(z['invest'],max(g,0)/z['roc'])
    nopat=z['rev']*z['margin']*(1-z['tax'])
    pv=0
    for yr in range(1,11):
        f=max(0,(yr-5)/5)
        nopat*=1+g+(t-g)*f
        fcff=nopat*(1-rate-(t/.12-rate)*f)
        pv+=fcff/(1+w)**yr
    tv=nopat*(1+t)*(1-t/.12)/(w-t)/(1+w)**10
    per=(pv+tv+z['net']-z['minority'])/z['shares']*z['fx']
    return max(0,per),pv,tv

def enrich(data,offline):
    if not offline:prepare(data)
    results=[]
    for r in data:
        if not r['quality_pool'] and not r.get('independent'):continue
        try:
            z=inputs(r)
            # Nominal model assumes constant spot FX on translated foreign operations.
            if r.get('wacc') is not None:
                z['w']=max(.05,r['wacc'])
            z['rate_note']='公司估算 WACC，估值下限 5%' if r.get('wacc') is not None else '资本成本缺失，使用市场默认值'
            base,pv,tv=calculate(z)
            bear=calculate(z,-1)[0]
            bull=calculate(z,1)[0]
            if not 0<=bear<=base<=bull or base<=0:raise ValueError('须检查情景顺序及估值')
            r.update(model=z,dcf=base,dcf_bear=bear,dcf_bull=bull,mos=1-r['price']/base,upside=base/r['price']-1,
                     pv_fcff=pv,pv_terminal=tv,terminal_weight=tv/(pv+tv))
        except Exception as exc:
            r['dcf_error']=str(exc)
            print('DCF missing',r['symbol'],exc)
        results.append(r)
    print('DCF',sum('dcf' in r for r in results),'/',len(results))
    if not results or all('dcf' not in r for r in results):raise ValueError('No DCF inputs available')
    with (W.parent/'dcf.csv').open('w',encoding='utf-8-sig',newline='') as out:
        w=csv.writer(out)
        w.writerow('行情日 市场 代码 名称 上市币种 收盘价 保守每股 基准每股 乐观每股 安全边际 相对现价空间 终值占企业价值 报表期末 报表币种 每报表货币兑上市货币 汇率日 营收百万 营业利润百万 实际期估算FCFF百万 净现金百万 少数股权及优先股百万 股数百万 标准化营业利润率 税率 营收历史增速 前五年增速 资本成本 永续增速 增量ROIC 历史再投资基准 前五年再投资率 十年现金流现值百万 终值现值百万 说明 财务来源 研究范围 折现口径'.split())
        for r in sorted(results,key=lambda r:r.get('mos',-999),reverse=True):
            z=r.get('model',{})
            pct=lambda x:format(x,'.2%') if x is not None else ''
            w.writerow([r['date'],r['market'],r['symbol'],r['name'],r['currency'],r['price'],
                *[round(r[k],3) if k in r else '' for k in ('dcf_bear','dcf','dcf_bull')],
                *[pct(r.get(k)) for k in ('mos','upside','terminal_weight')],
                *[z.get(k) for k in ('period','ccy','fx','fxdate','rev','op','actual','net','minority','shares')],
                *[pct(z.get(k)) for k in ('margin','tax','historical','g','w','t','roc','invest')],
                pct(max(z['invest'],z['g']/z['roc'])) if z else '',r.get('pv_fcff'),r.get('pv_terminal'),
                r.get('dcf_error','滚动现金流缺项，按历史再投资率' if z.get('actual') is None else ''),z.get('url'),'复利池' if r['quality_pool'] else '独立复核',z.get('rate_note')])
