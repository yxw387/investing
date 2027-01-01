"""Daily S&P 500 adjusted drawdowns. Python 3.10+, requires curl."""
import datetime as dt, html, json, math, re, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from collections import Counter
import subprocess, threading
import watchlist
blocked=threading.Event()
from zoneinfo import ZoneInfo
DATA=Path(__file__).with_name('data')

WORK=Path(__file__).resolve().parents[1]/'work'
CACHE=WORK/'prices'
NY=ZoneInfo('America/New_York')
NOW=dt.datetime.now(NY)
LAST=NOW.date()-dt.timedelta(days=int(NOW.hour<16 or NOW.hour==16 and NOW.minute<15))
while LAST.weekday()>=5:
    LAST-=dt.timedelta(days=1)
UNIVERSE='https://en.wikipedia.org/wiki/List_of_S%26P_500_companies'
URL='https://query1.finance.yahoo.com/v8/finance/chart/{}?range=2y&interval=1d&events=splits'

def save(path,body):
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(body,encoding='utf-8')
    tmp.replace(path)

def get(url,path,parse):
    if path.exists() and '--refresh' not in sys.argv:
        try: return parse(path.read_text(encoding='utf-8'))
        except Exception: pass
    error=None
    for i in range(3):
        try:
            if blocked.is_set(): raise RuntimeError('Requests paused')
            response=subprocess.run(['curl','-sSL','--max-time','15','-A','Mozilla/5.0','-w','%{http_code}',url],capture_output=True,check=True)
            status=response.stdout[-3:]
            if status==b'429':
                blocked.set()
                raise RuntimeError('Rate limit')
            if status!=b'200':raise ValueError(status)
            body=response.stdout[:-3].decode()
            result=parse(body)
            save(path,body)
            return result
        except Exception as e:
            error=e
            if blocked.is_set(): break
            if i<2: time.sleep(1.5**i)
    raise error

def parse_list(data):
    table=data.split('id="constituents"',1)[1].split('</table>',1)[0]
    out=[]
    for row in re.findall(r'<tr\b.*?>(.*?)</tr>',table,re.S):
        cells=[html.unescape(re.sub('<[^>]+>','',x)).strip() for x in re.findall(r'<td\b[^>]*>(.*?)</td>',row,re.S)]
        if not cells:continue
        sym=cells[0].replace('.','-')
        if not re.fullmatch('[A-Z-]+',sym) or not cells[6].isdigit():raise ValueError(cells)
        out.append(dict(symbol=sym,name=cells[1],sector=cells[2],cik=cells[6].zfill(10)))
    if not 495<=len(out)<=510 or len(out)!=len({x['symbol'] for x in out}): raise ValueError('Check constituent table')
    return out

def prices(stock,data):
    a=json.loads(data)['chart']['result'][0]
    symbol=stock['symbol']
    if a['meta']['symbol']!=symbol or a['meta']['currency']!='USD':raise ValueError('Ticker or currency mismatch')
    rows=[]
    for t,c,adj in zip(a['timestamp'],a['indicators']['quote'][0]['close'],a['indicators']['adjclose'][0]['adjclose'],strict=True):
        day=dt.datetime.fromtimestamp(t,NY).date()
        if day<=LAST and c and adj and c>0 and adj>0 and math.isfinite(adj+c):rows.append((day,c,adj))
    # A completed session may have a timestamp but no daily bar yet.
    # Use only a matching, time-verified regular close as the adjustment anchor.
    meta=a['meta']
    last=dt.datetime.fromtimestamp(meta.get('regularMarketTime',0),NY)
    end=meta.get('currentTradingPeriod',{}).get('regular',{}).get('end',0)
    px=meta.get('regularMarketPrice')
    if (rows and rows[-1][0]<LAST==day==last.date() and end
        and end<=last.timestamp()<=end+900 and NOW.timestamp()>=end+900
        and px and px>0 and math.isfinite(px) and c is None and adj is None):
        rows.append((LAST,px,px))
        stock=dict(stock,close_source='Yahoo regularMarketPrice')
    day,close,current=rows[-1]
    def ret(days):
        for d,_,x in reversed(rows):
            if (day-d).days>=days:
                return current/x-1 if (day-d).days<=days+6 else None
        return None
    peak=max(x for d,_,x in rows if (day-d).days<364)
    return dict(**stock,date=str(day),price=round(close,4),dd52=current/peak-1 if (day-rows[0][0]).days>=363 else None,
                r30=ret(30),r90=ret(90),source=URL.format(symbol))

def main():
    folder=CACHE/str(LAST)
    folder.mkdir(parents=True,exist_ok=True)
    stocks=get(UNIVERSE,folder/'universe.html',parse_list)
    # S&P DJI 20261204-1485929, effective Dec 21. Apply only if the two
    # lists differ by exactly this rebalance and the quote universe confirms it.
    quality_path=WORK/'quality.json'
    rebalance=json.loads((DATA/'sp500_rebalance.json').read_text())
    effective=dt.date.fromisoformat(rebalance['effective'])
    added={row['symbol'] for row in rebalance['added']}
    removed=set(rebalance['removed'])
    if LAST>=effective and quality_path.exists():
        quoted={r['symbol'] for r in json.loads(quality_path.read_text())}
        members={r['symbol'] for r in stocks}
        if members-quoted==removed and quoted-members==added:
            stocks=[r for r in stocks if r['symbol'] in quoted]+rebalance['added']
    for item in watchlist.load():
        if item['market']=='US' and not any(x['symbol']==item['symbol'] for x in stocks):
            stocks.append(dict(symbol=item['symbol'],name=item['symbol'],sector='自选',cik=None))
    save(WORK/'universe.json',json.dumps(stocks,ensure_ascii=False,indent=2))
    print('Universe:',len(stocks),flush=True)
    def fetch(stock):
        s=stock['symbol']
        try:
            path=folder/(s+'.json')
            marker=path.with_suffix('.splits')
            fresh=not path.exists() or '--refresh' in sys.argv
            result=get(URL.format(s),path,lambda body:prices(stock,body))
            if fresh:
                import hashlib
                save(marker,hashlib.sha256(path.read_bytes()).hexdigest())
            return result
        except Exception as e:
            return dict(symbol=s,error=str(e))
    with ThreadPoolExecutor(6) as pool: results=list(pool.map(fetch,stocks))
    dates=Counter(x['date'] for x in results if 'date' in x)
    print('Sessions:',dates)
    latest=dates.most_common(1)[0][0] if dates else None
    good=[x for x in results if latest and x.get('date')==latest]
    bad=[x for x in results if 'error' in x or x.get('date')!=latest]
    save(WORK/'prices-audit.json',json.dumps(dict(universe=UNIVERSE,asof=NOW.isoformat(),target=str(LAST),dates=dates,excluded=bad),ensure_ascii=False,indent=2))
    if len(good)<.95*len(stocks) or (LAST-dt.date.fromisoformat(latest)).days>4:
        raise RuntimeError(f'Insufficient fresh data ({len(good)}/{len(stocks)}); see work/prices-audit.json')
    save(WORK/'prices.json',json.dumps(good,ensure_ascii=False,indent=2))
    print('Complete',len(good),'excluded',len(bad),'short histories',sum(x['dd52'] is None for x in good))

if __name__=='__main__': main()
