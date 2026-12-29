"""Single-currency series with external flows after each closing mark."""
from datetime import date
from math import isfinite, exp, log


def xirr(flows):
    # Conventional cash flows only. Do not select an arbitrary root.
    flows=sorted((d,v) for d,v in flows if v)
    if len(flows)<2 or flows[0][1]>=0 or flows[-1][1]<=0 or any(
            v>0 for d,v in flows[:-1]):
        return None
    days=(flows[-1][0]-flows[0][0]).days
    if days<=0:
        return None
    def gap(rate):
        return sum(v*exp(rate*((flows[-1][0]-d).days/days)) for d,v in flows)
    lo,hi=-50,50
    if gap(lo)<0 or gap(hi)>0:
        return None
    for _ in range(110):
        m=(lo+hi)/2
        if gap(m)>0:
            lo=m
        else:
            hi=m
    annual=m*365/days
    return exp(annual)-1 if abs(annual)<35 else None


def performance(rows):
    # rows from nav ordered by day, first mark includes initial funding
    if len(rows)<2 or len({(r['series'],r['currency']) for r in rows})!=1:
        raise ValueError('need one comparable series')
    first=rows[0]
    start=date.fromisoformat(first['day'])
    last=start
    prev=first['closing']
    if prev<=0 or first['external_eod']!=0:
        raise ValueError('opening mark')
    index=peak=1
    dd=0
    flows=[(start,-prev)]
    for r in rows[1:]:
        day=date.fromisoformat(r['day'])
        v,f=r['closing'],r['external_eod']
        if day<=last or prev<=0 or not isfinite(v-f) or v<f or v<0:
            raise ValueError('invalid NAV or date')
        index*=(v-f)/prev
        peak=max(index,peak)
        dd=min(dd,index/peak-1)
        flows.append((day,-f))
        prev,last=v,day
    flows[-1]=(last,prev-f)
    a,b=first['benchmark_total_index'],rows[-1]['benchmark_total_index']
    years=(last-start).days/365
    return dict(twr=index-1,cagr=index**(1/years)-1 if years>=1 else None,
                mdd=dd,xirr=xirr(flows),excess=index-b/a if a and b else None)


def contribution(open_value, local_return, fx_return, net_income, costs, opening_nav):
    # No intraperiod trades. Income and costs in reporting currency.
    return dict(price=open_value*local_return/opening_nav,
                fx=open_value*(1+local_return)*fx_return/opening_nav,
                income=net_income/opening_nav, costs=-costs/opening_nav)


def scenario(entry, exit_per_share, distributions, costs, years):
    if years not in (3,5) or entry<=0 or len(distributions)!=years:
        raise ValueError('explicit annual distributions required')
    net=exit_per_share+sum(distributions)-costs
    return dict(total=net/entry-1, annual=(net/entry)**(1/years)-1 if net>=0 else None,
                break_even_exit=entry+costs-sum(distributions))
