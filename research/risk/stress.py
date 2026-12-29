from math import isclose,isfinite


def stress(rows, local, fx):
    """One combined local shock per instrument, one FX shock per currency."""
    if not isclose(sum(r['weight'] for r in rows),1):
        raise ValueError('incomplete')
    result={}
    for r in rows:
        key=(r['market'],r['symbol'])
        a=local[key]
        b=fx[r['currency']]
        if (not isfinite(a+b) or min(a,b)<-1 or r['weight']<0
                or (r['currency']==r['base'] and b!=0)
                or (r['kind']=='cash' and a!=0)):
            raise ValueError('shock')
        result[key]=result.get(key,0)+r['weight']*((1+a)*(1+b)-1)
    return result


def runway(capital,reserve,annual):
    """Cash needs at year start. Reserve earns zero in this scenario."""
    for spending,income,net_return in annual:
        if min(capital,reserve,spending)<0 or net_return < -1:
            raise ValueError('long-only')
        need=spending-income
        draw=min(capital,max(0,need-reserve))
        gap=max(0,need-reserve-draw)
        reserve=max(0,reserve-need)
        capital=(capital-draw)*(1+net_return)
        yield dict(capital=capital,reserve=reserve,forced_sale=draw,shortfall=gap)


def reconcile(open_qty, actions, close_qty):
    qty=open_qty
    for kind,value in actions:
        if kind=='split' and value>0:
            qty*=value
        elif kind=='trade':
            qty+=value
        else:
            raise ValueError('unknown action')
    return isclose(qty,close_qty,abs_tol=1e-9)
