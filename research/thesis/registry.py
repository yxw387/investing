import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from research.validation.record import fingerprint
from research.watchlist.catalog import ROOT, read, rows, inbox, catalog

FOCUS='MU NVDA UBER MRNA QURE SPRB ABVX TME YMM NTES VIPS BABA BIDU PDD TCOM'.split()
UNKNOWN='UNKNOWN'
# Research prompts, never attributed to the investor.
CORE={
'MU':('存储需求能吸收新增有效供给，投入不会吞噬周期现金流','库存、位元出货、资本支出、客户押金','库存上升且售价和自由现金流连续走弱','收入增长、再投资、正常化利润率'),
'NVDA':('云客户持续采购足以支撑加速计算的资本回报','客户资本支出、库存、应收、毛利率','客户削减订单且自研芯片持续替代外购','增长、毛利率、超额回报期限'),
'MRNA':('现金可支撑关键临床与商业化节点','现金跑道、试验终点、审批','融资前跑道早于关键读出或关键终点失败','成功概率、上市时间、稀释'),
'UBER':('自动驾驶下平台仍可保有分发优势','订单、车辆融资、资本承诺','车队自营获客取代平台且贡献利润下降','增长、资本密集度'),
'QURE':('长期功能改善证据可支持监管判断','审评、长期终点','监管否定关键疗效证据','批准概率'),
'SPRB':('融资可覆盖生产和审批节点','现金、融资、CMC','融资不足以推进申报','稀释、上市时间'),
'ABVX':('临床获益可转化为可持续收入','审批、支付覆盖、现金','监管拒绝或可及性低于商业化门槛','收入、上市时间')}
EDGES=[
('MU','Samsung','竞争','有效供给改变价格，计划产能需另核'),('MU','SK hynix','竞争','实际出货改变供需'),
('MU','NVDA','客户','加速器对高带宽存储的用量影响需求'),('NVDA','MSFT','客户','自研芯片影响外购订单'),
('NVDA','TSM','供应商','先进封装影响交付'),('NVDA','ASIC','替代','专用计算替代通用方案'),
('UBER','Waymo','替代','直接获客绕开平台'),('UBER','Delivery Hero','合作','交易对价和协同回报'),
('MRNA','MRK','合作','共同开发的临床终点改变上市概率'),('MRNA','FDA','监管','审批与审评时间影响现金跑道'),
('MRNA','ClinicalTrials.gov','登记','读出时间影响融资需求')]
UBER=[('出行订单规模能带来经营杠杆','mobilityYield','订单增长而贡献率持续下降','营业利润率'),
      ('配送效率可随规模改善','deliveryYield','补贴持续快于订单增长','利润率'),
      ('车辆融资不显著抬高资本密集度','车辆担保及承购义务','高额自持成为扩张必要条件','再投资率'),
      ('Delivery Hero 交易的增量回报可覆盖资金成本','投入资本与增量利润','整合后回报持续低于资本成本','增量 ROIC')]


def now():
    return datetime.now(timezone.utc).isoformat()


def connect(path):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path,timeout=30)
    db.row_factory=sqlite3.Row
    db.executescript("""
    CREATE TABLE IF NOT EXISTS eligibility(tid TEXT,version INTEGER,at TEXT,ok INTEGER);
    CREATE TABLE IF NOT EXISTS recovery(issuer TEXT PRIMARY KEY,start TEXT);
    CREATE TABLE IF NOT EXISTS identities(ticker TEXT PRIMARY KEY,cik TEXT,name TEXT);
    CREATE TABLE IF NOT EXISTS registry(id TEXT,version INTEGER,stamp TEXT,available TEXT,data TEXT,
      PRIMARY KEY(id,version),UNIQUE(id,stamp));
    CREATE TABLE IF NOT EXISTS evidence(id TEXT PRIMARY KEY,event TEXT,observed TEXT,data TEXT);
    CREATE TABLE IF NOT EXISTS history(seq INTEGER PRIMARY KEY,tid TEXT,version INTEGER,eid TEXT,
      at TEXT,status TEXT,data TEXT);
    CREATE TABLE IF NOT EXISTS checks(issuer TEXT,source TEXT,at TEXT,ok INTEGER,message TEXT,
      PRIMARY KEY(issuer,source,at));
    CREATE TABLE IF NOT EXISTS alerts(id TEXT PRIMARY KEY,at TEXT,data TEXT);
    CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,data TEXT);
    """)
    # Earlier databases deduplicated distinct reviews of the same primary source.
    # Only input ingestion and completed jobs are idempotence boundaries.
    with db:
        db.execute('BEGIN IMMEDIATE')
        if any(r['origin']=='u' for r in db.execute("PRAGMA index_list('history')")):
            db.execute('ALTER TABLE history RENAME TO history_v1')
            db.execute("""CREATE TABLE history(seq INTEGER PRIMARY KEY,tid TEXT,version INTEGER,
                         eid TEXT,at TEXT,status TEXT,data TEXT)""")
            db.execute('INSERT INTO history SELECT * FROM history_v1')
            db.execute('DROP TABLE history_v1')
    return db


def dump(x):
    return json.dumps(x,ensure_ascii=False,allow_nan=False)


def register(db,ticker,key,statement,source,kind='AI',when=None,valid=None,**fields):
    tid=ticker+'.'+key
    if when:
        from datetime import date
        if date.fromisoformat(when).isoformat()!=when:
            raise ValueError('Invalid thesis date')
    stamp=fingerprint(statement,source,fields,kind)
    if valid is not None:
        valid.add((tid,stamp))
    if db.execute('SELECT 1 FROM registry WHERE id=? AND stamp=?',(tid,stamp)).fetchone():
        return tid
    version=db.execute('SELECT coalesce(max(version),0)+1 FROM registry WHERE id=?',(tid,)).fetchone()[0]
    created=now()
    row=dict(thesis_id=tid,company_id=ticker,ticker=ticker,thesis_version=version,created_at=created,
        last_verified_at=UNKNOWN,original_statement=statement,hypothesis_type=kind,
        source_research_id=source,author=kind,ownership=kind,extraction='direct',
        supporting_evidence=[],contradicting_evidence=[],key_metrics=[],baseline_values={},
        expected_direction=UNKNOWN,warning_conditions=[],invalidation_conditions=[],monitoring_sources=[source],
        monitoring_frequency='disclosure',next_review_trigger=UNKNOWN,valuation_dependencies=[],
        materiality='normal',confidence_basis=UNKNOWN,current_status='PROPOSED',review_history=[])
    row.update(fields)
    db.execute('INSERT INTO registry VALUES(?,?,?,?,?)',(tid,version,stamp,when or created[:10],dump(row)))
    return tid


def seed(db,validation=ROOT/'work/validation'):
    watch=ROOT/'work/watchlist/state.json'
    extra=[Path(x) for x in read(watch)['archives']] if watch.exists() else []
    companies,_=catalog(extra,validation)
    for t,c in companies.items():
        db.execute('INSERT OR REPLACE INTO identities VALUES(?,?,?)',(t,c['cik'],c['name']))
        original=c['checkpoint']
        if original and original!=UNKNOWN:
            register(db,t,'question',original,'research/universe/universe.csv#'+t+'/open_hypotheses'
                     if c['idea']==UNKNOWN else c['idea']+'#'+t+'/next_checkpoint','RESEARCH_QUESTION',
                     next_review_trigger=original)
        for v in c['versions']:
            if v.get('assumptions'):
                register(db,t,'model',dump(v['assumptions']),v['path']+'#/assumptions/assumptions',
                         'MODEL',v['date'],baseline_values=dict(zip(['Bear','Base','Bull'],v['values'])),
                         valuation_dependencies=['model_input.scenarios'],confidence_basis=v['validation'])
        if t in FOCUS and original and original!=UNKNOWN:
            spec=CORE.get(t,(original,'增长与利润率','关键经营指标持续偏离原模型','增长、利润率、资本成本'))
            for i,(statement,metric,invalid,param) in enumerate([spec]+(UBER if t=='UBER' else [])):
                register(db,t,'core'+str(i),statement,'research/universe/universe.csv#'+t+' + registry.py#'+t,
                         extraction='inferred',key_metrics=metric.split('、'),expected_direction='保持或改善',
                         warning_conditions=['可比指标不利偏离'],invalidation_conditions=[invalid],
                         monitoring_sources=['SEC','IR']+[b for a,b,_,_ in EDGES if a==t],
                         next_review_trigger=original,materiality='high',valuation_dependencies=param.split('、'))
    db.execute("INSERT OR REPLACE INTO identities VALUES('MRK','0000310158','Merck')")
    for path in sorted((ROOT/'research/reviews').glob('*.md'))+[ROOT/'research/coverage/README.md']:
        for i,line in enumerate(path.read_text().splitlines(),1):
            for t in FOCUS:
                if ('| '+t+' |' in line or '**'+t+'**' in line) and len(line)>45:
                    register(db,t,'excerpt.'+fingerprint(line)[:10],line,str(path.relative_to(ROOT))+f'#L{i}',
                             'RESEARCH_NOTE')
    views=ROOT/'research/universe/views.md'
    for n,line in enumerate(views.read_text().splitlines(),1):
        parts=[x.strip() for x in line.strip('|').split('|')]
        if len(parts)==5 and parts[1] in companies and ('「' in parts[2] or parts[2].startswith('用户确认')) and parts[1] in ('QURE','ANAB','ABVX','SPRB','ADMA','SRPT','IOVA','TME'):
            register(db,parts[1],'owner',parts[2],f'research/universe/views.md#L{n}','USER',confidence_basis=parts[3])
    for path in sorted((ROOT/'research/ideas').glob('*.tsv')):
        for r in rows(path):
            t=r.get('ticker')
            if t in companies:
                for field,owner in [('market_expectation','MARKET_INFERENCE'),('potential_mispricing','AI')]:
                    if r.get(field):
                        register(db,t,field,r[field],str(path.relative_to(ROOT))+'#'+t+'/'+field,owner,
                                 r['last_updated'][:10],contradicting_evidence=[r['counterargument']])
    index=validation/'inbox.json'
    valid=set()
    if index.exists():
        inbox(validation)
        from research.validation.inbox import digest
        for name,pkg in sorted(read(index)['packages'].items()):
            if pkg['decision']!='PASS':
                continue
            submission=validation.parent/'inbox'/name
            if submission.is_symlink() or not submission.is_dir() or digest(submission)!=pkg['stamp']:
                continue
            d=Path(pkg['archive'])
            r=read(d/'research.json')
            t=r['security_identity']['ticker']
            for a in read(d/'theses.json')['theses']:
                register(db,t,'archive.'+a['thesis_id'],a['statement'],r['research_id']+'/theses.json#'+a['thesis_id'],
                         'AI',r['research_date'],valid=valid,author=r['author'],baseline_values=a['values'],deadlines=r['monitoring_requirements'],
                         monitoring_sources=[x['locator'] for x in r['sources']],materiality='high',
                         **{k:a[k] for k in ('supporting_evidence','contradicting_evidence','key_metrics',
                            'invalidation_conditions','next_review_trigger','confidence_basis','last_verified_at')})
            for a in r['claims']:
                if a['kind'] in ('management_guidance','investor_assumption'):
                    register(db,t,a['id'],a['statement'],r['research_id']+'/research.json#'+a['id'],
                             a['kind'].upper(),r['research_date'],valid=valid)
    for row in db.execute('SELECT * FROM registry'):
        loc=json.loads(row['data'])['source_research_id']
        if '/theses.json#' not in loc and '/research.json#' not in loc:
            continue
        args=(row['id'],row['version'])
        ok=(row['id'],row['stamp']) in valid
        prev=db.execute('SELECT ok FROM eligibility WHERE tid=? AND version=? ORDER BY at DESC LIMIT 1',args).fetchone()
        if not prev or prev[0]!=ok:
            db.execute('INSERT INTO eligibility VALUES(?,?,?,?)',(*args,now(),ok))
    for t,c in companies.items():
        if not db.execute("SELECT 1 FROM registry WHERE json_extract(data,'$.ticker')=?",(t,)).fetchone():
            register(db,t,'question',UNKNOWN,'research/universe/universe.csv#'+t,'RESEARCH_QUESTION',current_status=UNKNOWN)
    return companies
