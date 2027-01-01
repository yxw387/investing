"""Reuse the screener's Yahoo chart cache. Never consume an unfinished bar."""
import json
import math
from hashlib import sha256
import re
import sys
from datetime import datetime,timedelta,date
from pathlib import Path
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'outputs'))
try:
    import prices
finally:
    sys.path.pop(0)

def positive(x):
    return type(x) in (int,float) and math.isfinite(x) and x>0

def session(market='US',now=None):
    tz,cut={'AU':('Australia/Sydney',1620),'JP':('Asia/Tokyo',1545),'US':('America/New_York',1615),'HK':('Asia/Hong_Kong',1620),'CN':('Asia/Shanghai',1515)}[market]
    t=(now or datetime.now(ZoneInfo(tz))).astimezone(ZoneInfo(tz))
    d=t.date()-timedelta(days=int(t.hour*100+t.minute<cut))
    while d.weekday()>4 or (d.month,d.day)==(1,1) or (market=='JP' and (d.month,d.day) in [(12,31),(1,2),(1,3)]):
        d-=timedelta(days=1)
    return d.isoformat()

def chart(symbol,market,currency,day,body):
    a=json.loads(body)['chart']['result'][0]
    m=a['meta']
    if (m['symbol'],m['currency'],m['instrumentType'])!=(symbol,currency,'EQUITY'):
        raise ValueError('security/currency mismatch')
    zone=ZoneInfo({'AU':'Australia/Sydney','JP':'Asia/Tokyo','US':'America/New_York','CN':'Asia/Shanghai','HK':'Asia/Hong_Kong'}[market])
    rows={}
    for t,c in zip(a['timestamp'],a['indicators']['quote'][0]['close'],strict=True):
        d=datetime.fromtimestamp(t,zone).date().isoformat()
        if d<=day and positive(c):
            rows[d]=round(c,5)
    stamp=datetime.fromtimestamp(m['regularMarketTime'],zone)
    cut={'JP':1530,'CN':1500}.get(market,1600)
    if market in ('AU','HK') and day[5:] in ('12-31','12-24'):
        cut=1200 if market=='HK' else 1400
    if stamp.date().isoformat()!=day or stamp.hour*100+stamp.minute<cut or day not in [
            datetime.fromtimestamp(t,zone).date().isoformat() for t in a['timestamp'][-1:]]:
        raise ValueError('Stale or unfinished session')
    if positive(m.get('regularMarketPrice')):
        rows[day]=m['regularMarketPrice']
    if day not in rows:
        raise ValueError('No close '+day)
    return dict(symbol=symbol,market=market,currency=currency,date=day,price=rows[day],
                splits=[datetime.fromtimestamp(v['date'],zone).date().isoformat()
                        for v in a.get('events',{}).get('splits',{}).values()],
                history=rows,exchange=m['exchangeName'],source=prices.URL.format(symbol))

def fetch(symbols,root,cache,offline=False):
    def one(key):
        symbol,market,currency=key
        day=session(market)
        try:
            if not re.fullmatch(r'[A-Z0-9.-]{1,20}',symbol):
                raise ValueError('invalid symbol')
            for folder in (root/'work/daily-screen/work/prices',root/'work/prices',cache):
                path=folder/day/(symbol+'.json')
                if folder!=cache:
                    marker=path.with_suffix('.splits')
                    if not (path.is_file() and marker.is_file() and marker.read_text()==sha256(path.read_bytes()).hexdigest()):
                        continue
                if path.is_file():
                    try:
                        return chart(*key,day,path.read_text())
                    except (ValueError,KeyError,TypeError,IndexError):
                        continue
            if offline:
                raise ValueError('No cached close')
            path.parent.mkdir(parents=True,exist_ok=True)
            return prices.get(prices.URL.format(symbol),path,lambda body:chart(*key,day,body))
        except Exception as e:
            return dict(symbol=symbol,error=type(e).__name__+' '+day)
    with ThreadPoolExecutor(max_workers=4) as pool:
        return {r['symbol']:r for r in pool.map(one,symbols)}
