"""Orchestrate additional screens using the same dated universe as the core scan."""
import csv,json,subprocess,sys,math
from pathlib import Path
from classify import analyse
O=Path(__file__).resolve().parent
W=O.parent/'work'
FIELDS='beta rf erp market_ke ke wacc kd wd roic_used spread cost_basis blue_group blue_qualified blue_discount blue_method blue_bear blue_base blue_bull blue_upside blue_mos roe equity_spread pb bvps blue_reason'.split()
def num(v):return type(v) in (int,float) and math.isfinite(v)
def write_rows(path,data,fields):
    with path.open('w',encoding='utf-8-sig',newline='') as out:
        w=csv.DictWriter(out,fields,extrasaction='ignore');w.writeheader();w.writerows(data)

def reprice_bank(bank, price):
    # banks.py stores BVPS in listing currency. P/B and its display string
    # must use the new close even when all statements are cached.
    bvps = bank.get('bvps')
    pb = price / bvps if num(bvps) and bvps > 0 else None
    details = dict(bank.get('details', {}))
    if pb is None:
        details.pop('市净率', None)
    else:
        details['市净率'] = f'{pb:.2f} 倍'
    return dict(bank, pb=pb, details=details)

def integrate(data,hist,cached,extra=()):
    current=W/'current.csv'
    write_rows(current,data,sorted(set().union(*(r.keys() for r in data))-{'events','note','annual','parts'}))
    if not cached:
        import spread
        spread.build(data,offline=False)
        for name in ('stable','banks'):
            subprocess.run([sys.executable,str(O/(name+'.py')),*extra],check=True)
    costs,stable,banks=[json.loads((W/(k+'.json')).read_text()) for k in ['spread','stable','banks']]
    symbols={x['symbol'] for x in data}
    stable={s:v for s,v in stable.items() if s in symbols}
    banks={s:v for s,v in banks.items() if s in symbols}
    costs={s:v for s,v in costs.items() if s in symbols}
    if not stable or not banks or set(stable)&set(banks):raise ValueError('Check industry universe')
    if not set(stable).union(banks)<=symbols:raise ValueError('Stale blue-chip universe')
    for x in data:
        s=x['symbol'];k=costs.get(s,{})
        bank=s in banks;utility=s in stable
        b=reprice_bank(banks[s], x['price']) if bank else stable.get(s,{})
        if b.get('history'):
            hist[s]=b['history']
        if utility and x.get('op_margin') is None and num(b.get('op_margin')):x['op_margin']=b['op_margin']
        x.update(analyse(x,hist.get(s,[])))
        x.update({f:k.get(f) for f in ['beta','rf','erp','ke','wacc','wd','kd','roic_used']})
        x['market_ke']=k.get('ke')
        x['capital']=k
        x['cost_basis']=k.get('basis','')
        x.update(bank=bank,stable=utility,blue_group='金融蓝筹' if bank else '稳定现金流蓝筹' if utility else '',
                 blue_qualified=b.get('qualified') is True,blue_reason=b.get('reason',''),blue_method=b.get('method',''),
                 blue_info={a:v for a,v in b.items() if a!='history'},roe=b.get('roe'),pb=b.get('pb'),bvps=b.get('bvps'))
        if bank or x['sector'] in ('Financials','Financial Services'):
            x['wacc']=x['roic_used']=None
        elif utility and num(b.get('roic')):
            x['roic_used']=b['roic']
            if not num(x.get('roic')):x['roic']=b['roic']
        if num(b.get('ke')):x['ke']=b['ke']
        if utility and num(b.get('wacc')):x['wacc']=b['wacc']
        x['spread']=x['roic_used']-x['wacc'] if num(x['roic_used']) and num(x['wacc']) else None
        x['equity_spread']=x['roe']-x['ke'] if num(x['roe']) and num(x['ke']) else None
        x['has_spread']=x['spread'] is not None or x['equity_spread'] is not None
        for f in ('bear','base','bull'):x['blue_'+f]=b.get(f)
        v=x['blue_base']
        if num(v) and v>0:
            x.update(blue_upside=v/x['price']-1,blue_mos=1-x['price']/v)
        x['blue_discount']=x['blue_qualified'] and num(v) and v>x['price']
        x['independent']=s in ('0700.HK','9988.HK') and not x['quality_pool']
    if sum(x['has_spread'] for x in data)<.45*len(data):raise ValueError('Insufficient cost of capital coverage')
    (W/'combined.json').write_text(json.dumps(hist,allow_nan=False))
    write_rows(W/'capital.csv',data,'date market symbol name currency price industry beta rf erp market_ke ke kd wd wacc roic_used spread roe equity_spread cost_basis'.split())
    with (W/'bluechips.csv').open('w',encoding='utf-8-sig',newline='') as out:
        w=csv.writer(out)
        w.writerow('收盘日 市场 代码 名称 币种 收盘价 研究组 通过筛选 低于基准且通过 方法 保守每股 基准每股 乐观每股 相对空间 安全边际 ROIC WACC ROIC减WACC ROE 股权成本 ROE减股权成本 PB 每股净资产 年度样本 依据 模型参数 资料来源'.split())
        for x in sorted((r for r in data if r['blue_group']),key=lambda r:(r['blue_group'],not r['blue_qualified'],-(r.get('blue_upside',-999)))):
            b=x['blue_info']
            def val(key):
                v=x.get(key)
                return round(v,4) if num(v) else ''
            def pct(key):return format(x[key],'.2%') if num(x.get(key)) else ''
            w.writerow([x[k] for k in ('date','market','symbol','name','currency','price','blue_group')]+
             ['是' if x[k] else '否' for k in ('blue_qualified','blue_discount')]+[x['blue_method']]+
             [val('blue_'+k) for k in ('bear','base','bull')]+
             [pct(k) for k in 'blue_upside blue_mos roic_used wacc spread roe ke equity_spread'.split()]+
             [val('pb'),val('bvps'),x['years'] if x['stable'] else '',x['blue_reason'],
              ' | '.join(f'{k} {v}' for k,v in b.get('details',{}).items()),' '.join(b.get('sources',[]))])
    for t in ('stable','bank'):
        a=[x for x in data if x[t]]
        print(t,len(a),'qualified',sum(r['blue_qualified'] for r in a),'valued',sum(num(r['blue_base']) for r in a),'discount',sum(r['blue_discount'] for r in a))
