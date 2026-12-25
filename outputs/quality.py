"""Fetch the current S&P 500 valuation and financial screens. Python 3.9+, no keys."""
import concurrent.futures, datetime, json, math, time, urllib.request
from pathlib import Path

WORK = Path(__file__).resolve().parent.parent / "work"
BASE = "https://finviz.com/screener.ashx?v={}&f=idx_sp500&r={}"
UTC = datetime.timezone.utc
def get(view, first):
    now = datetime.datetime.now(UTC)
    path = WORK / f"finviz-{now:%Y%m%d-%H}-{view}-{first}.json"
    if path.exists():
        return json.loads(path.read_text())
    for attempt in range(3):
        try:
            req = urllib.request.Request(BASE.format(view, first), headers={"User-Agent": "Mozilla/5.0 (compatible; InvestmentResearch/1.0)"})
            with urllib.request.urlopen(req, timeout=18) as r:
                body = r.read().decode("utf8")
            tag = '"data":{"rows":['
            content, _ = json.JSONDecoder().raw_decode(body[body.index(tag)+7:])
            if content['firstRow'] != first-1 or not content['rows']:
                raise ValueError("unexpected page")
            content['fetched_at'] = now.isoformat(timespec="seconds")
            path.write_text(json.dumps(content))
            return content
        except Exception as err:
            if attempt == 2:
                raise RuntimeError(f"Finviz {view} row {first}: {err}") from err
            time.sleep(4*(attempt+1))
def normalize(symbol, item):
    n = item['numbers']
    def metric(key, scale=1):
        value = n.get(key)
        return value * scale if isinstance(value,(float,int)) and math.isfinite(value) else None
    pfcf = metric('PFCF')
    return dict(symbol=symbol,pe=metric('PE'),forward_pe=metric('forwardPE'),
                pfcf=pfcf,fcf_yield=1/pfcf if pfcf and pfcf>0 else None,
                debt_equity=metric('debtEq'),roic=metric('roi',.01),roe=metric('roe',.01),
                roa=metric('roa',.01),op_margin=metric('operMargin',.01),
                div_yield=metric('dividendYield',.01),sales_growth_5y=metric('sales5Years',.01),
                market_cap=metric('marketCap',1e6),finviz_price=metric('price'),
                industry=item['text']['industry'],source='https://finviz.com/quote.ashx?t='+item['text']['ticker'],
                fetched_at=item['fetched_at'])
def main():
    WORK.mkdir(exist_ok=True,parents=True)
    allrows = {}
    for view in [121,161]:
        first = get(view,1)
        count, size = first['totalCount'], first['pageSize']
        if not 480<=count<=530:
            raise ValueError(f"Unexpected universe size: {count}")
        seen = set()
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            for data in pool.map(lambda i:get(view,i),range(1,count+1,size)):
                for row in data['rows']:
                    symbol=row['text']['ticker'].replace('.','-')
                    if symbol in seen: raise ValueError(f'Duplicate ticker {symbol}')
                    seen.add(symbol)
                    item = allrows.setdefault(symbol,dict(text=row['text'],numbers={},fetched_at=data['fetched_at']))
                    item['numbers'].update(row['numbers'])
        if len(seen)!=count or set(allrows)!=seen:
            raise ValueError('Finviz universe mismatch, refresh later')
        print(f'Finviz {view}: {count}',flush=True)
    out = [normalize(k,v) for k,v in sorted(allrows.items())]
    tmp = WORK/'quality.tmp'
    tmp.write_text(json.dumps(out,allow_nan=False,indent=2))
    tmp.replace(WORK/'quality.json')
    print({k:sum(x[k] is not None for x in out) for k in out[0]})
if __name__ == '__main__':
    main()
