"""python3 outputs/run.py [--cached] [--retry-missing] [--markets US,CN,HK]"""
from classify import analyse
import asia,dcf,blue,alpha,watchlist
import sys,json,csv,subprocess,collections,datetime,argparse
from pathlib import Path
O=Path(__file__).resolve().parent
W=O.parent/'work'
def read(f):
    return json.loads((W/(f+'.json')).read_text())
def parse_args(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cached',action='store_true')
    parser.add_argument('--fill-dcf',action='store_true',help='Fetch missing DCF statements when replaying a snapshot')
    parser.add_argument('--retry-missing',action='store_true')
    parser.add_argument('--markets',default='US,CN,HK')
    return parser.parse_args(argv)
def wanted_markets(text):
    markets=[item.strip().upper() for item in text.split(',') if item.strip()]
    unknown=[item for item in markets if item not in ('US','CN','HK')]
    if unknown: raise ValueError('unknown markets: '+','.join(unknown))
    return markets
def build(markets):
    p=read('prices') if 'US' in markets else []
    q={r['symbol']:r for r in read('quality')} if 'US' in markets else {}
    hist=read('history') if 'US' in markets else {}
    ev=read('events') if (W/'events.json').exists() else {}
    watch={row['symbol'] for row in watchlist.load() if row['market'] in markets}
    date=collections.Counter(r['date'] for r in p).most_common(1)[0][0] if p else datetime.date.today().isoformat()
    if 'US' in markets:
        assert len({x['symbol'] for x in p})==len(p)>=470
    notes=json.loads((O/'notes.json').read_text()) if (O/"notes.json").exists() else {}
    data=[]
    conflict=[]
    ap,ah,summary=([],{},[])
    if {'CN','HK'} & set(markets):
        ap,ah,summary=asia.load('--cached' in sys.argv or '--retry-missing' in sys.argv)
        ap=[x for x in ap if x['market'] in markets]
    hist.update(ah)
    (W/'combined.json').write_text(json.dumps(hist,allow_nan=False))
    for x in p+ap:
        x.setdefault('market','US')
        x.setdefault('currency','USD')
        s=x['symbol']
        if x['market'] not in markets: continue
        if (x['market']=='US' and x['date']!=date) or not x['price']>0: continue
        f=q.get(s,{})
        if f and (not f['finviz_price'] or abs(f['finviz_price']/x['price']-1)>.01):
            conflict.append(s)
            f={}
        r={**f,**x}
        debt,fcf,roi,pe=[r.get(k) for k in ['debt_equity','fcf_yield','roic','pe']]
        ok=x['market']=='US' and all(v is not None for v in [debt,fcf,roi]) and r['sector'] not in ('Financials','Financial Services','Real Estate','自选')
        drop=r.get('r30') is not None and r['r30']<=-.20
        deep=r.get('dd52') is not None and r['dd52']<=-.30
        focus=ok and (drop or deep) and roi>=.15 and fcf>=.05 and 0<=debt<=1
        cheap=ok and drop and pe is not None and 0<pe<=15 and fcf>=.07 and roi>=.10 and 0<=debt<=1
        r.update(note=notes.get(s),all=True,eligible=ok,watch=s in watch,drop=drop,deep=deep,focus=focus,cheap=cheap,events=ev.get(s,[]))
        r.update(analyse(r,hist.get(s,[])))
        data.append(r)
    extra=[]
    if '--retry-missing' in sys.argv: extra.append('--retry-missing')
    if '--markets' in sys.argv: extra += ['--markets', sys.argv[sys.argv.index('--markets')+1]]
    blue.integrate(data,hist,'--cached' in sys.argv and '--retry-missing' not in sys.argv, extra)
    if 'US' in markets and sum(x['score'] is not None for x in data if x['market']=='US')<150: raise RuntimeError('Insufficient financial history, check SEC response')

    if 'US' in markets and (len(conflict)>25 or len([x for x in data if x['market']=='US'])<470): raise ValueError('Check date and price coverage')
    missing=watch-{x['symbol'] for x in data}
    fetched=[x['fetched_at'] for x in q.values() if x.get('fetched_at')]
    note=f"财务数据采集于 {(min(fetched)[:10] if fetched else date)} UTC。SEC 返回 {len(ev)} 家。报价差异超过 1% 或无法核价而剔除财务数据的代码为 {', '.join(conflict) or '无'}。缺少行情的自选为 {', '.join(sorted(missing)) or '无'}。"
    note+='　'+' / '.join(summary)+'。' if summary else ''
    fallback=sum(bool(x.get('close_source')) for x in p)
    if fallback:note+=f' 美股 {fallback} 只日线末栏缺失，使用同日已收市的 Yahoo 常规时段收盘价作为复权基点。'
    repairs=asia.REPAIRS
    for row in ap:
        repair=repairs.get(row['symbol'])
        if repair and 'gtimg.cn' in row.get('source',''):
            note+=' '+repair.get('note','')
    for market in ('CN','HK'):
        if market not in markets: continue
        marketrows=[x for x in data if x['market']==market]
        if marketrows and sum(x['score'] is not None for x in marketrows)<len(marketrows)*.25:raise ValueError('Low financial coverage '+market)
    data.sort(key=lambda x:(not x['selected'], -(x['score'] if x['score'] is not None else -1),x['symbol']))
    if '--fill-dcf' in sys.argv and '--cached' in sys.argv:
        incomplete=[r for r in data if dcf.valued(r) and any(
            not (dcf.W/((r.get('issuer') or r['symbol'])+'-'+page)).exists() for page in dcf.pages)]
        if incomplete: dcf.prepare(incomplete)
    dcf.enrich(data,'--cached' in sys.argv and '--retry-missing' not in sys.argv)
    alpha.enrich(data)
    annual={row['symbol']:row.get('annual') or [] for row in data}
    slim=[]
    for row in data:
        item=dict(row)
        item.pop('annual',None)
        slim.append(item)
    js=json.dumps(dict(data=slim,date=date,note=note),ensure_ascii=False,allow_nan=False).replace('</','<\\/')
    html=(O/'template.html').read_text().replace('DATA_HERE',js).replace('/*BLUE_SCRIPT*/',(O/'blue.js').read_text()).replace('/*DCF_SCRIPT*/',(O/'valuation.js').read_text()).replace('/*ALPHA_SCRIPT*/',(O/'alpha.js').read_text())
    cols='date market currency symbol name sector industry group selected compound cyclical recovery pending dcf dcf_bear dcf_bull upside mos terminal_weight dcf_error quality_pool tier cycle score years reason cycle_reason median_margin median_roic margin_ratio roic_years fcf_years positive_fcf price r30 r90 dd52 pe forward_pe roic fcf_yield debt_equity op_margin sales_growth_5y focus cheap drop deep watch eligible source financial_url issuer fetched_at independent'.split()+alpha.FIELDS+blue.FIELDS
    with (W/'screen.csv').open('w',encoding='utf-8-sig',newline='') as out:
        writer=csv.DictWriter(out,cols,extrasaction='ignore')
        writer.writeheader()
        writer.writerows(data)
    validate_cmd=[sys.executable,str(O/'validate.py'),'--csv',str(W/'screen.csv'),'--history',str(W/'combined.json')]
    if markets!=['US','CN','HK']:
        validate_cmd+=['--min-rows',str(max(1,len(data)//2))]
    subprocess.run(validate_cmd,check=True)
    with (W/'compounders.csv').open('w',encoding='utf-8-sig',newline='') as out:
        writer=csv.writer(out)
        writer.writerow('收盘日 市场 代码 公司 币种 收盘价 回撤分档 进入候选 52周回撤 30天回报 可预测性 历史年数 PE 当期营业利润率 历史营业利润率中位数 历史ROIC中位数'.split())
        for r in sorted((x for x in data if x['quality_pool']),key=lambda x:x['dd52'] if x['dd52'] is not None else 1):
            pct=lambda key: '' if r[key] is None else format(r[key],'.2%')
            writer.writerow([r['date'],r['market'],r['symbol'],r['name'],r['currency'],r['price'],r['tier'],'是' if r['selected'] else '否',pct('dd52'),pct('r30'),r['score'],r['years'],round(r['pe'],2) if r.get('pe') else '',pct('op_margin'),pct('median_margin'),pct('median_roic')])
    with (W/'candidates.csv').open('w',encoding='utf-8-sig',newline='') as out:
        writer=csv.writer(out)
        writer.writerow('收盘日 市场 币种 策略 代码 公司 收盘价 30天回报 52周回撤 周期暴露 可预测性 年数 当期营业利润率 历史营业利润率中位数 估算ROIC中位数 估算ROIC年数 分类依据 周期依据'.split())
        for k in ('compound','cyclical','recovery'):
            for r in data:
                if r[k]:
                    pct=lambda key: '' if r[key] is None else format(r[key],'.2%')
                    writer.writerow([r['date'],r['market'],r['currency'],r['group'],r['symbol'],r['name'],r['price'],pct('r30'),pct('dd52'),{'medium':'中','low':'低','high':'高'}[r['cycle']],r['score'],r['years'],pct('op_margin'),pct('median_margin'),pct('median_roic'),r['roic_years'],r['reason'],r['cycle_reason']])
    archive=W/'history' 
    archive.mkdir(exist_ok=True)
    asia_dates=[r['date'] for r in ap] or [date]
    (archive/(date+'_'+str(max(asia_dates))+'.csv')).write_bytes((W/'screen.csv').read_bytes())
    (W/'annual.js').write_text('window.ANNUAL='+json.dumps(annual,ensure_ascii=False,allow_nan=False)+';\n', encoding='utf-8')
    (W/'index.html').write_text(html, encoding='utf-8')
    for f in ['screen.csv','candidates.csv','compounders.csv','dcf.csv','捡垃圾.csv','bluechips.csv','capital.csv','index.html','annual.js']:(W/f).replace(O/f)
    print(date,note)
    for k in ['all','alpha','quality_pool','compound','cyclical','recovery','pending','eligible','watch','drop','deep','focus','cheap']:
        a=[x['symbol'] for x in data if x[k]]
        print('捡垃圾' if k=='alpha' else k,len(a),a[:20])
def refresh_events():
    hist=read('history')
    q={r['symbol']:r for r in read('quality')}
    extras=[r['symbol'] for r in read('prices') if (r.get('r30') or 0)<=-.2 or (r.get('dd52') or 0)<=-.3]
    for row in read('prices'):
        r={**q.get(row['symbol'],{}),**row,'deep':False,'drop':False}
        classified=analyse(r,hist.get(row['symbol'],[]))
        if classified['quality_pool'] or classified['group']=='困境反转':
            extras.append(row['symbol'])
    path=W/'flagged.json'
    path.write_text(json.dumps(extras))
    subprocess.run([sys.executable,str(O/'events.py'),'--extra',str(path)],check=True)

def missing_us_cache():
    return not all((W/(name+'.json')).exists() for name in ('quality','prices','history','events'))

if __name__=='__main__':
    args=parse_args()
    markets=wanted_markets(args.markets)
    extra=['--markets', args.markets]
    if args.retry_missing:
        extra.append('--retry-missing')
        if 'US' in markets and missing_us_cache():
            for name in ['quality','prices','history']:
                subprocess.run([sys.executable,str(O/(name+'.py'))],check=True)
            refresh_events()
        if {'CN','HK'} & set(markets):
            subprocess.run([sys.executable,str(O/'asia.py'),*extra],check=True)
        sys.argv.extend(['--retry-missing','--markets',args.markets])
    elif not args.cached:
        if 'US' in markets:
            for name in ['quality','prices','history']:
                subprocess.run([sys.executable,str(O/(name+'.py'))],check=True)
        if {'CN','HK'} & set(markets):
            sys.argv.extend(['--markets',args.markets])
            asia.download()
        if 'US' in markets:
            refresh_events()
        if '--markets' not in sys.argv:
            sys.argv.extend(['--markets',args.markets])
    elif args.cached:
        sys.argv.extend(['--cached','--markets',args.markets])
    build(markets)
