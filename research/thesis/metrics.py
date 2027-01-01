"""Inputs are same-basis single fiscal quarters. Rates are decimal."""
from math import isfinite
from statistics import mean

def calc(x):
    def ratio(a,b):
        return a/b if b>0 else None
    formulas={
        'operating_margin':lambda:ratio(x['ebit'],x['revenue']),
        'gross_margin':lambda:ratio(x['gross_profit'],x['revenue']),
        'fcf':lambda:x['cfo']-x['capex'],
        'fcff':lambda:x['nopat']-x['reinvestment'],
        'roic':lambda:ratio(x['nopat'],x['avg_capital']),
        'incremental_roic':lambda:ratio(x['delta_nopat'],x['lag_investment']),
        'reinvestment_rate':lambda:ratio(x['reinvestment'],x['nopat']),
        'net_debt':lambda:x['debt']-x['unrestricted_cash'],
        'interest_coverage':lambda:ratio(x['ebit'],x['interest']),
        'runway_quarters':lambda:ratio(x['unrestricted_cash'],x['quarterly_burn'])}
    out={}
    for k,f in formulas.items():
        try:
            out[k]=f()
        except (TypeError,KeyError):
            out[k]=None
    return out


def compare(rows,metric,baseline=None,limit=None):
    """quarter is fiscal year * 4 + fiscal quarter. Refuse gaps and scope changes."""
    if not rows:
        return None
    seq=sorted(rows,key=lambda x:x['quarter'])[-5:]
    for i,r in enumerate(seq):
        if any(not r.get(k) or r[k]!=seq[-1][k] for k in ('issuer','unit','currency','basis','scope')):
            return None
        if r.get('kind')!='actual' or r.get('period')!='quarter' or (i and r['quarter']!=seq[i-1]['quarter']+1):
            return None
    xs=[calc(r['values']).get(metric,r['values'].get(metric)) for r in seq]
    if not all(type(x) in (int,float) and isfinite(x) for x in xs):
        return None
    def change(old):
        return xs[-1]/old-1 if old is not None and old>0 else None
    flows=('revenue','cfo','fcf','fcff','buybacks','sbc','capex','ebit','nopat')
    return dict(value=xs[-1],qoq=change(xs[-2]) if len(xs)>1 else None,
                yoy=change(xs[-5]) if len(xs)==5 else None,
                ttm=sum(xs[-4:]) if len(xs)>=4 and metric in flows else None,
                mean=mean(xs[-4:]),two_declines=len(xs)>=3 and xs[-3]>xs[-2]>xs[-1],
                deviation=change(baseline),warning=limit is not None and xs[-1]<limit)
