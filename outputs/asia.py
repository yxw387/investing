"""HSI and CSI 300 snapshots. Quotes use latest completed sessions only."""
import datetime as dt,sys,subprocess,json,math,re,time,collections,threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo
from fetch import FetchError, fetch_text
import watchlist
W=Path(__file__).resolve().parents[1]/'work'/'asia'
W.mkdir(exist_ok=True,parents=True)
DATA=Path(__file__).with_name('data')
OVERRIDES=json.loads((DATA/'asia_overrides.json').read_text())
now=dt.datetime.now(ZoneInfo('Asia/Shanghai'))
REPAIRS=OVERRIDES.get('quote_repairs') or {}
def retry_missing():
    return '--retry-missing' in sys.argv
def requested_markets():
    if '--markets' in sys.argv:
        raw=sys.argv[sys.argv.index('--markets')+1]
        markets=[item.strip().upper() for item in raw.split(',') if item.strip()]
        return [m for m in markets if m in ('CN','HK')]
    return ['CN','HK']
def session(m):
    d=now.date()-dt.timedelta(days=int(now.hour < (17 if m=='HK' else 16)))
    while d.weekday()>4:d-=dt.timedelta(days=1)
    return d
def fetch(url,path,payload=None):
    def validator(text):
        if url.startswith('https://stockanalysis') and ('datekey:[' not in text or 'Financial' not in text):
            raise ValueError('no financials')
        if 'yahoo' in url:json.loads(text)
        if len(text)<=150:raise ValueError('short response')
    try:
        return fetch_text(url,path,offline=False,retry_missing=retry_missing(),timeout=19 if 'stockanalysis' not in url else 15,user_agent=None if 'stockanalysis' in url else 'Mozilla/5.0',payload=json.dumps(payload) if payload else None,validator=validator)
    except (FetchError,ValueError) as exc:
        raise ValueError(str(exc)[:90]) from exc
def universe():
    rows=[]
    wanted=set(requested_markets())
    for m,index in [('CN','SSE:000300'),('HK','HSI:HSI')]:
        if m not in wanted:continue
        fields='name description industry sector close operating_margin_ttm debt_to_equity price_earnings_ttm free_cash_flow_yield currency update_mode time'.split()
        p={'symbols':{'groups':[{'type':'index','values':[index]}]},'columns':fields,'options':{'lang':'zh'}}
        a=json.loads(fetch('https://scanner.tradingview.com/global/scan',W/f'{m}-{session(m)}.json',p))['data']
        if not (len(a)==300 if m=='CN' else 75<=len(a)<=150):raise ValueError(index)
        for item in a:
            ex,code=item['s'].split(':')
            if not code.isdigit():raise ValueError(code)
            code=code.zfill(4 if ex=='HKEX' else 6)
            suffix,sa={'SSE':('SS','sha'),'SZSE':('SZ','she'),'HKEX':('HK','hkg')}[ex]
            s=code+'.'+suffix
            rows.append((s,m,'https://stockanalysis.com/quote/'+sa+'/'+code+'/financials/',item['d']))
    known={s for s,_,_,_ in rows}
    for item in watchlist.load():
        if item['market'] not in wanted or item['symbol'] in known:continue
        code,suffix=item['symbol'].split('.')
        sa={'SS':'sha','SZ':'she','HK':'hkg'}[suffix]
        rows.append((item['symbol'],item['market'],'https://stockanalysis.com/quote/'+sa+'/'+code+'/financials/',
                     [item['symbol'],item['symbol'],'','','',None,None,None,None,item['currency'],None,None]))
        known.add(item['symbol'])
    return rows
def cn302132_url(day):
    return 'https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=sz302132,day,'+str((day-dt.timedelta(days=730)).replace(day=1))+','+str(day)+',600,'

def repair302132():
    # The old Yahoo ticker history is frozen after the 2025 change of issuer.
    today=session('CN')
    base=cn302132_url(today)
    folder=W/str(today)
    def bars(kind):
        data=json.loads(fetch(base+kind,folder/('302132.SZ.'+(kind or 'raw'))))['data']['sz302132']
        rows=data.get(kind+'day') or data['day']
        return {x[0]:float(x[2]) for x in rows if x[0]<=str(today) and float(x[5])>0}
    raw,adj=bars(''),bars('qfq')
    days=sorted(raw.keys() & adj.keys())
    if len(days)<300 or (today-dt.date.fromisoformat(days[-1])).days>12:raise ValueError('stale 302132')
    j=dict(meta=dict(symbol='302132.SZ',currency='CNY',exchangeTimezoneName='Asia/Shanghai',source=base),
        timestamp=[int(dt.datetime.fromisoformat(d+'T15:00:00+08:00').timestamp()) for d in days],
        indicators=dict(quote=[dict(close=[raw[d] for d in days])],adjclose=[dict(adjclose=[adj[d] for d in days])]))
    path=folder/'302132.SZ.chart'
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(dict(chart=dict(result=[j]))));temp.replace(path)

def grab(row):
    s,m,url,d=row
    errors=[]
    for key,base,folder in [('chart','https://query1.finance.yahoo.com/v8/finance/chart/'+s+'?range=2y&interval=1d',str(session(m))),('income',url,'funds'),('ratios',url+'ratios/','funds')]:
        path=W/folder/(s+'.'+key)
        if folder=='funds' and s in OTHER and not path.exists() and (W/'funds'/(OTHER[s]+'.'+key)).exists():continue
        path.parent.mkdir(exist_ok=True)
        if path.exists() and folder=='funds' and time.time()-path.stat().st_mtime>86400*7:
            path.replace(path.with_suffix(path.suffix+'.old'))
        try:
            if s in REPAIRS and key=='chart':repair302132()
            else:fetch(base,path)
        except Exception as e:errors.append((key,str(e)))
    return (s,errors)
def download():
    rows=universe()
    with ThreadPoolExecutor(2) as pool:
        failures={s:e for s,e in pool.map(grab,rows) if e}
    (W/'failed.json').write_text(json.dumps(failures))
    counterparts()
    print('Asian markets',len(rows),'partial or missing',len(failures),flush=True)

def names(rows,offline):
    path=W/('names-'+str(session('HK'))+'.json')
    if path.exists():return json.loads(path.read_text())
    if offline:return {}
    codes=['hk'+s.split('.')[0].zfill(5) for s,m,_,_ in rows if m=='HK']
    out={}
    for i in range(0,len(codes),40):
        p=subprocess.run(['curl','-fsSL','--max-time','10','https://qt.gtimg.cn/q='+','.join(codes[i:i+40])],capture_output=True)
        for code,n in re.findall(r'v_hk(\d+)="\d+~([^~]+)~',p.stdout.decode('gb18030','replace')):
            out[str(int(code)).zfill(4)+'.HK']=n
    if out:path.write_text(json.dumps(out))
    return out

def chart(s,m,ccy):
    j=json.loads((W/str(session(m))/(s+'.chart')).read_text())['chart']['result'][0]
    if j['meta']['symbol']!=s or j['meta']['currency']!=ccy:raise ValueError('currency/ticker')
    rows=[]
    for t,raw,adj in zip(j['timestamp'],j['indicators']['quote'][0]['close'],j['indicators']['adjclose'][0]['adjclose'],strict=True):
        day=dt.datetime.fromtimestamp(t,ZoneInfo('Asia/Shanghai')).date()
        if day<=session(m) and raw and adj and min(raw,adj)>0:rows.append((day,raw,adj))
    day,price,close=rows[-1]
    def ret(n):
        for d,_,v in reversed(rows):
            if n<=(day-d).days<=n+12:return close/v-1
    peak=max(v for d,_,v in rows if (day-d).days<364)
    return dict(date=str(day),price=round(price,4),r30=ret(30),r90=ret(90),dd52=close/peak-1 if (day-rows[0][0]).days>=363 else None)
def table(s,key):
    path=W/'funds'/(s+'.'+key)
    if not path.exists():return {}
    body=path.read_text()
    if not re.search(r'\(' + {'HK':'HKG','SZ':'SHE','SS':'SHA','L':'LON'}[s.split('.')[1]]+':'+s.split('.')[0]+r'\)',body[:12000]):return {}
    arr={}
    for k,v in re.findall(r'\b(datekey|fiscalYear|opinc|opincIns|ebit|revenue|revenueIns|revenueAsReported|capex|fcf|roic|fcfyield|debtequity|pe|peForward):\[([^\]]{1,300})\]',body):
        vals=v.split(',')
        if len(vals)>len(arr.get(k,[])):arr[k]=vals
    out={}
    for i,t in enumerate(arr.get('datekey',[])):
        t=t.strip('"')
        if not re.fullmatch(r'\d{4}-\d\d-\d\d|TTM',t):continue
        out[t]={}
        for k,v in arr.items():
            if k=='datekey' or len(v)!=len(arr['datekey']):continue
            try:a=float(v[i].strip(chr(34)))
            except ValueError:continue
            if math.isfinite(a):out[t][k]=a
    return out
def load(offline=False):
    rows=universe()
    zh=names(rows,offline)
    hist={};prices=[];bad={};summary=[]
    for s,m,url,d in rows:
        try:c=chart(s,m,d[9])
        except Exception as e:
            bad[s]=str(e);continue
        inc=table(s,'income');rat=table(s,'ratios')
        issuer=s
        if not inc and s in OTHER:
            issuer=OTHER[s]
            inc=table(issuer,'income')
            rat=table(issuer,'ratios')
        h=[]
        for t,v in sorted(inc.items()):
            if t=='TTM' or t>c['date']:continue
            cap=v.get('capex')
            revenue=v.get('revenue') or v.get('revenueAsReported') or v.get('revenueIns')
            op=v.get('opinc') if v.get('opinc') is not None else v.get('opincIns') if v.get('opincIns') is not None else v.get('ebit')
            h.append(dict(year=int(v.get("fiscalYear",t[:4])),end=t,revenue=revenue,op=op,fcf=v.get('fcf'),capex=abs(cap) if cap!=None else None,roic=rat.get(t,{}).get('roic')))
        hist[s]=h
        tt=rat.get('TTM',{})
        sector='Real Estate' if 'Real Estate' in d[2] else ('Financials' if d[3]=='Finance' else d[3])
        prices.append(dict(**c,symbol=s,name=zh.get(s,d[1]),industry=d[2],sector=sector,market=m,currency=d[9],
          op_margin=d[5]/100 if d[5]!=None else None,debt_equity=tt.get('debtequity',d[6]),roic=tt.get('roic'),
          fcf_yield=tt.get('fcfyield') if issuer==s else None,pe=round(d[7]*c['price']/d[4],4) if d[7] and d[4] else None,forward_pe=None,
          source=cn302132_url(session(m)) if s in REPAIRS else 'https://finance.yahoo.com/quote/'+s+'/history/',financial_url=baseurl(issuer),issuer=issuer,
          fetched_at=dt.datetime.fromtimestamp((W/f'{m}-{session(m)}.json').stat().st_mtime,dt.timezone.utc).isoformat()))
    keep=[]
    for m in requested_markets():
        a=[x for x in prices if x['market']==m]
        expected=sum(r[1]==m for r in rows)
        date=collections.Counter(x['date'] for x in a).most_common(1)[0][0] if a else None
        filtered=[x for x in a if x['date']==date]
        bad.update({x['symbol']:'stale '+x['date'] for x in a if x['date']!=date})
        if len(filtered)<expected*.90 or (session(m)-dt.date.fromisoformat(date)).days>12:raise ValueError(f'{m} stale or missing data {len(filtered)}/{expected}')
        keep+=filtered
        summary.append(f'{m} {date} · {len(filtered)}/{expected}')
    print(' / '.join(summary),'Excluded',list(bad),'annual',sum(bool(h) for h in hist.values()),flush=True)
    (W/'audit.json').write_text(json.dumps(bad))
    return keep,hist,summary
# Same legal issuer only. Never substitute the other listing's price or valuation.
PAIRS=dict(pair.split(':') for pair in """601869.SS:6869 688347.SS:1347 601988.SS:3988 601898.SS:1898 601727.SS:2727 601288.SS:1288 601916.SS:2016 600941.SS:0941 688981.SS:0981 601398.SS:1398 688009.SS:3969 600026.SS:1138 601077.SS:3618 601939.SS:0939 600938.SS:0883 601088.SS:1088 601618.SS:1618 601328.SS:3328 601881.SS:6881 600875.SS:1072 601857.SS:0857 600188.SS:1171 601111.SS:0753 601728.SS:0728 003816.SZ:1816 601658.SS:1658 601628.SS:2628 600028.SS:0386 601066.SS:6066 601633.SS:2333 601868.SS:3996 600011.SS:0902 601456.SS:1456 601919.SS:1919 601995.SS:3908 601319.SS:1339 600362.SS:0358 601800.SS:1800 601600.SS:2600 002594.SZ:1211 000338.SZ:2338 603259.SS:2359 600036.SS:3968 601899.SS:2899 000333.SZ:0300 603993.SS:3993 300750.SZ:3750 601318.SS:2318 600690.SS:6690""".split())
OTHER={a:b+'.HK' for a,b in PAIRS.items()}
OTHER.update({v:k for k,v in OTHER.items()})
OTHER['0005.HK']='HSBA.L'
def counterparts():
    def fill(s):
        if (W/'funds'/(s+'.income')).exists():return
        other=OTHER[s]
        url=baseurl(other)
        for k,u in [('income',url),('ratios',url+'ratios/')]:
            path=W/'funds'/(other+'.'+k)
            if path.exists() and time.time()-path.stat().st_mtime>86400*7:path.replace(path.with_suffix(path.suffix+'.old'))
            try:fetch(u,path)
            except ValueError:pass
    with ThreadPoolExecutor(2) as pool:list(pool.map(fill,[s for s,*_ in universe() if s in OTHER]))
def baseurl(s):
    code,suffix=s.split('.')
    return 'https://stockanalysis.com/quote/'+{'SS':'sha','SZ':'she','HK':'hkg','L':'lon'}[suffix]+'/'+code+'/financials/'

if __name__=='__main__':
    if '--cached' not in sys.argv: download()
    load('--cached' in sys.argv)

