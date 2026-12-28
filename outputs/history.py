"""EDGAR CompanyFacts fundamentals, latest filing per fiscal year. No API key.
Use SEC_USER_AGENT for project contact. Values in USD; estimates use a
constant 21% normalized tax rate and average positive invested capital
(equity plus disclosed borrowings less cash), not official reported ROIC.
Use end to identify the fiscal period. year disambiguates adjacent 52-week
periods ending in the same calendar year. This snapshot includes restatements
and cannot be used as point-in-time data for historical backtesting."""
import os,json,time,datetime as dt,threading,concurrent.futures,gzip,sys
from pathlib import Path
from urllib.request import Request,urlopen
WORK=Path(__file__).resolve().parents[1]/'work'
CACHE=WORK/'histsec'
DATA=Path(__file__).resolve().parents[1]/'outputs'/'data'
OVERRIDES=json.loads((DATA/'sec_overrides.json').read_text())
EXTRA={k:int(v) for k,v in (OVERRIDES.get('extra_cik') or {}).items()}
UA=os.getenv('SEC_USER_AGENT','Contrarian screening research (investor research tool)')
lock=threading.Lock()
next_time=0
def fetch(cik):
    global next_time
    if not cik: return
    path=CACHE/f'{cik}.json.gz'
    if path.exists() and time.time()-path.stat().st_mtime < 86400: return
    req=Request(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010}.json',headers={'User-Agent':UA,'Accept-Encoding':'gzip'})
    for attempt in range(3):
        try:
            with lock:
                time.sleep(max(0,next_time-time.monotonic()))
                next_time=time.monotonic()+.26
            with urlopen(req, timeout=20) as r: data=r.read()
            if data.startswith(b'\x1f\x8b'): data=gzip.decompress(data)
            if int(json.loads(data)['cik'])!=cik: raise ValueError('CIK mismatch')
            tmp=path.with_suffix('.tmp')
            tmp.write_bytes(gzip.compress(data,compresslevel=1))
            tmp.replace(path)
            return
        except Exception as err:
            if attempt==2:
                print(cik,err,flush=True)
                return
            time.sleep(4*(attempt+1))
def main():
    CACHE.mkdir(parents=True,exist_ok=True)
    rows=json.loads((WORK/'prices.json').read_text())
    orders={r['symbol']:int(r.get('cik') or EXTRA.get(r['symbol'],0)) for r in sorted(rows,key=lambda r:r.get('dd52') or 0)}
    if '--cache-only' not in sys.argv:
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            list(pool.map(fetch,dict.fromkeys(orders.values())))
    from_file(orders)
FLOW={
'revenue':'Revenues RevenueFromContractWithCustomerExcludingAssessedTax SalesRevenueNet RevenueFromContractWithCustomerIncludingAssessedTax Revenue',
'op':'OperatingIncomeLoss ProfitLossFromOperatingActivities',
'cfo':'NetCashProvidedByUsedInOperatingActivities NetCashProvidedByUsedInOperatingActivitiesContinuingOperations CashFlowsFromUsedInOperatingActivities',
'capex':'PaymentsToAcquirePropertyPlantAndEquipment PaymentsToAcquireProductiveAssets PurchaseOfPropertyPlantAndEquipment PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities',
}
STOCK={
'equity':'StockholdersEquity StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest Equity',
'cash':'CashAndCashEquivalentsAtCarryingValue CashAndCashEquivalents',
'total':'DebtAndFinanceLeaseObligations DebtAndCapitalLeaseObligations Borrowings',
'long':'LongTermDebtNoncurrent LongTermDebtAndFinanceLeaseObligationsNoncurrent LongTermDebtAndCapitalLeaseObligations NoncurrentBorrowings',
'current':'DebtCurrent LongTermDebtAndFinanceLeaseObligationsCurrent CurrentBorrowings',
'dues':'LongTermDebtCurrent LongTermDebtAndCapitalLeaseObligationsCurrent',
'short':'ShortTermBorrowings CommercialPaper',
'longall':'LongTermDebt',
}
def capital(d):
    if d.get('equity') is None or d.get('cash') is None:return
    if 'total' in d: debt=d['total']
    elif 'longall' in d and 'long' not in d: debt=d['longall']+d.get('short',0)
    else:
        cur=[d['current']] if 'current' in d else [d[k] for k in ('dues','short') if k in d]
        debt_parts=cur+([d['long']] if 'long' in d else [])
        if not debt_parts:return
        debt=sum(debt_parts)
    value=d['equity']+debt-d['cash']
    if value>0:return value
def series(facts,symbol=''):
    # NKE reports gross profit and total SG&A without tagging operating income.
    flow=FLOW.copy()
    stock=STOCK.copy()
    override=(OVERRIDES.get('symbols') or {}).get(symbol) or {}
    flow.update(override.get('flow') or {})
    stock.update(override.get('stock') or {})
    for key, extra in (override.get('stock_append') or {}).items():
        stock[key]=stock.get(key,'')+' '+extra
    tags={**facts.get('ifrs-full',{}),**facts.get('us-gaap',{})}
    groups={}
    for key,options in {**flow,**stock}.items():
        for order,tag in enumerate(options.split()):
            for row in tags.get(tag,{}).get('units',{}).get('USD',[]):
                if row.get('form','').split('/')[0] not in ('10-K','20-F','40-F'):continue
                end=row['end']
                if key in flow:
                    if 'start' not in row:continue
                    days=(dt.date.fromisoformat(end)-dt.date.fromisoformat(row['start'])).days
                    if not 348<=days<=378:continue
                elif 'start' in row:continue
                bucket=groups.setdefault(end,{})
                priority=(row['filed'],-order)
                if key not in bucket or priority>bucket[key][0]:
                    bucket[key]=(priority,row['val'])
    annual={k:{n:v[1] for n,v in row.items()} for k,row in groups.items()}
    ends=sorted(k for k,row in annual.items() if any(n in row for n in FLOW))
    result=[]
    for end in ends[::-1]:
        if result and (dt.date.fromisoformat(result[-1]['end'])-dt.date.fromisoformat(end)).days<335:continue
        d=annual[end]
        op=d.get('op')
        if override.get('derive_op_from_gross_sga') and op is None and 'gross' in d and 'sga' in d:
            op=d['gross']-d['sga']
        cfo=d.get('cfo')
        capex=abs(d['capex']) if 'capex' in d else None
        fcf=cfo-capex if capex is not None and cfo is not None else None
        close=capital(d)
        prior=next((capital(annual[k]) for k in sorted(annual,reverse=True) if 348<=(dt.date.fromisoformat(end)-dt.date.fromisoformat(k)).days<=379),None)
        roic=op*.79/((close+prior)/2) if op is not None and prior and close else None
        year=int(end[:4])
        if result:year=min(year,result[-1]['year']-1)
        result.append(dict(year=year,end=end,revenue=d.get('revenue'),op=op,fcf=fcf,capex=capex,roic=roic))
        if len(result)==10:break
    return result[::-1]
def from_file(orders):
    history={}
    def process(cik,symbol):
        path=CACHE/f'{cik}.json.gz'
        if not path.exists() or time.time()-path.stat().st_mtime>172800:return []
        with gzip.open(path) as h: return series(json.load(h)['facts'],symbol)
    for symbol,cik in orders.items():
        history[symbol]=process(cik,symbol)
    print('history',len(history),'with reports',sum(map(bool,history.values())),flush=True)
    if sum(map(bool,history.values())) < .8*len(history):
        raise RuntimeError('Too few SEC filings fetched. Check network and retry.')
    tmp=WORK/f'history.{os.getpid()}.tmp'
    tmp.write_text(json.dumps(history,allow_nan=False))
    tmp.replace(WORK/'history.json')
if __name__=='__main__':main()
