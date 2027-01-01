import json
import tempfile
import unittest
from copy import deepcopy
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

from research.watchlist.catalog import POLICY, ROOT, catalog, inbox
from research.watchlist.engine import update, equivalent
from research.watchlist.quotes import chart, session, fetch
from research.watchlist.__main__ import bind_trigger, embed, public, refresh, review_result


class Watchlist(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d, patch('research.validation.validator.today',return_value=date(2027,1,1)):
            cls.ledger,_=catalog(validation=Path(d))

    def setUp(self):
        self.state={}
        self.company=deepcopy(self.ledger['UBER'])
        self.model=self.company['versions'][-1]
        self.policy=deepcopy(POLICY)

    def tick(self,price,index=0,**changes):
        day=str(date(2026,12,31)+timedelta(days=index))
        q=dict(symbol='UBER',price=price,date=day,currency='USD',exchange='NYQ',market='US',source='test')
        q.update(changes)
        update(self.company,q,day,self.state,self.policy)
        return list(self.state.get('tasks',{}).values())

    def test_history(self):
        self.assertTrue(set('BABA BIDU MRNA NTES PDD TCOM TME TSLA TWST UBER VIPS YMM'.split())<=self.ledger.keys())
        for ticker in ['PDD','TME','UBER']:
            self.assertGreaterEqual(len(self.ledger[ticker]['versions']),2)
        self.assertIn('margin-review',self.ledger['PDD']['versions'][-1]['path'])
        for ticker in ('NVDA','MU'):
            self.assertFalse(self.ledger[ticker]['versions'])
        self.assertEqual(self.model['date'],'2026-12-31')
        self.assertEqual(self.model['price'],58.27)
        self.assertAlmostEqual(self.model['values'][1],46.96215278)
        self.assertEqual(self.model['failures'],[])

    def test_reverse(self):
        for ticker in ['VIPS','BIDU','TWST','TSLA','BABA']:
            v=self.ledger[ticker]['versions'][-1]
            self.assertTrue(any('reverse' in k for k in v['failures']))

    def test_required_uber_path(self):
        for i,p in enumerate([58.27,52,49,48,46,39,39,34,29]):
            tasks=self.tick(p,i)
            self.assertEqual(len(tasks),[0,0,1,1,2,3,3,4,5][i])
        self.assertEqual([t['line'] for t in tasks],[50,47,40,35,30])
        self.assertEqual([t['priority'] for t in tasks],['P3','P2','P1','P0','P0'])
        self.assertEqual([t['level'] for t in tasks],[1,2,2,3,3])
        self.assertTrue(all(t['model']==self.model['id'] and t['status']=='RESEARCH_PENDING' for t in tasks))

    def test_gap_and_repeat(self):
        self.tick(58)
        task,=self.tick(29,1)
        self.assertEqual(len(task['hits']),5)
        self.assertEqual(task['priority'],'P0')
        self.assertEqual(self.tick(29,1),[task])
        self.assertEqual(self.tick(29,2),[task])

    def test_reactivation(self):
        self.tick(49)
        self.tick(55,1)
        self.assertEqual(len(self.tick(49,2)),1)
        self.tick(51.5,3)
        self.assertEqual(len(self.tick(49,4)),2)

    def test_initial(self):
        task,=self.tick(39)
        self.assertEqual(task['reason'],'首次纳入')
        self.assertEqual(len(task['hits']),3)

    def test_metrics(self):
        self.tick(39,history={'2026-12-30':58.27})
        m=self.company['metrics']
        self.assertAlmostEqual(m['discount'],1-39/46.9621527814)
        self.assertAlmostEqual(m['upside'],46.9621527814/39-1)
        self.assertAlmostEqual(m['distance'],35/39-1)
        self.assertAlmostEqual(m['drawdown'],39/58.27-1)
        self.assertAlmostEqual(m['value_change'],0)

    def test_missing_halted_stale_foreign(self):
        for x in [dict(status='HALTED'),dict(status='DELISTED'),dict(currency='HKD'),
                  dict(exchange='NMS'),dict(symbol='OTHER'),dict(date='2026-12-29')]:
            self.assertFalse(self.tick(20,**x))
            self.assertIsNone(self.company['quote'])
        for p in [None,0,-1,float('nan')]:
            self.assertFalse(self.tick(p))

    def test_split_expired_negative(self):
        self.assertFalse(self.tick(20,2,splits=['2027-01-01']))
        self.assertFalse(self.tick(20,121))
        for base in (0,-2,None):
            self.model['values'][1]=base
            self.assertFalse(self.tick(20))
            self.assertEqual(self.company['status'],'REVALUATION REQUIRED')

    def test_revision(self):
        self.tick(49)
        self.model['id']='revised'
        self.assertEqual(len(self.tick(49)),1)
        self.policy['overrides'].clear()
        self.model['values']=[30,60,70]
        task=self.tick(49,1)[-1]
        self.assertEqual(task['reason'],'模型或规则更新')
        self.model['id']='revised-again'
        self.model['values'][1]=59
        self.assertEqual(len(self.tick(49,2)),2)

    def test_adr_requires_evidence(self):
        self.assertEqual(equivalent(100,2),50)
        self.assertEqual(equivalent(100,.5),200)
        rule=dict(model=self.model['id'],day='2026-12-31',symbol='TEST.HK',market='HK',currency='HKD',
                  exchange='HKG',target='UBER',shares_per_old=.125,fx=.125)
        self.policy['overrides']['UBER']['conversion']=rule
        args=dict(symbol='TEST.HK',market='HK',currency='HKD',exchange='HKG')
        self.assertFalse(self.tick(39,**args))
        rule['source']='test only'
        self.assertEqual(self.tick(39,**args)[0]['quote']['price'],39)
        self.assertFalse(self.tick(29,1,**args)[1:])

    def test_unreviewed_supersedes(self):
        self.company['open_reviews']=[['2026-12-31','REVIEW_PENDING','x']]
        self.assertFalse(self.tick(20))
        self.assertEqual(self.company['status'],'REVALUATION REQUIRED')

    def test_trigger_binding(self):
        from hashlib import sha256
        task,=self.tick(29)
        original=ROOT/self.model['path']
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'prior.json'
            p.write_bytes(original.read_bytes())
            report=dict(attempts=[dict(originals=dict(old=sha256(p.read_bytes()).hexdigest()))])
            fact=dict(metric='close_price',period=task['day'],currency='USD',unit='per_share',raw_value=29)
            identity=dict(ticker='UBER',security='Common stock',currency='USD',cik='0001543151')
            record=dict(security_identity=identity,sources=[dict(id='old',locator='attachment:prior.json')],financial_facts=[fact])
            bind_trigger(task,record,report,p.parent)
            for k,x in [('cik','0001737806'),('security','ADS'),('ticker','PDD')]:
                with self.assertRaises(ValueError):
                    bind_trigger(task,dict(record,security_identity=dict(identity,**{k:x})),report,p.parent)
            for key,value in [('period','2026-12-30'),('currency','HKD'),('raw_value',30),('unit','million')]:
                with self.assertRaises(ValueError):
                    bind_trigger(task,dict(record,financial_facts=[dict(fact,**{key:value})]),report,p.parent)
            p.write_bytes((ROOT/self.company['versions'][0]['path']).read_bytes())
            with self.assertRaises(ValueError):
                bind_trigger(task,record,report,p.parent)
            report['attempts'][0]['originals']['old']=sha256(p.read_bytes()).hexdigest()
            with self.assertRaises(ValueError):
                bind_trigger(task,record,report,p.parent)

    def test_thesis_monitor_projection(self):
        task,=self.tick(49)
        self.state['companies']={'UBER':self.company}
        task.update(review='sample',reviewed_at=task['day'],monitor=[dict(next_review_trigger='filing')],
                    follow_up=[dict(metric='sales',next_review='2027-03-01')],decisions=['private'])
        self.assertNotIn('last_review',public(self.state)['companies'][0])
        task['status']='PASS'
        result=public(self.state)['companies'][0]
        self.assertEqual(result['review_trigger'],'filing')
        self.assertEqual(result['follow_up'],task['follow_up'])
        self.assertNotIn('private',json.dumps(result))

    def test_comparable_adr_history(self):
        previous=self.company['versions'][-2]
        self.model['security']='American depositary shares'
        for alias in ['ADS','ADR','American depositary receipts']:
            previous['security']=alias
            self.tick(49)
            self.assertEqual(self.company['metrics']['value_change'],0)
        with patch.dict(previous,cik='UNKNOWN'), patch.dict(self.model,cik='UNKNOWN'):
            self.tick(49)
            self.assertIsNone(self.company['metrics']['value_change'])
        self.tick(49,splits=['2026-12-29'])
        self.assertIsNone(self.company['metrics']['value_change'])
        for key,value in [('security','common'),('cik','123'),('exchange','HKEX'),('currency','HKD')]:
            with patch.dict(previous,{key:value}):
                self.tick(49)
                self.assertIsNone(self.company['metrics']['value_change'])

    def test_after_close_valuation(self):
        q=dict(symbol='UBER',price=29,date='2026-12-31',currency='USD',exchange='NYQ',market='US',source='test')
        self.model['date']='2027-01-01'
        update(self.company,q,q['date'],self.state,self.policy,'2027-01-01')
        self.assertEqual(self.company['trigger'],'等待估值后收盘')
        self.assertEqual(self.company['metrics']['age'],0)
        self.assertFalse(self.state.get('tasks'))
        self.model['date']='2027-01-02'
        update(self.company,q,q['date'],self.state,self.policy,'2027-01-01')
        self.assertEqual(self.company['status'],'REVALUATION REQUIRED')

    def test_stale_package(self):
        from research.validation.inbox import digest
        task,=self.tick(29)
        key='watch-'+task['id']
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'validation'
            out.mkdir()
            src=Path(d)/'inbox'/key
            src.mkdir(parents=True)
            index={'packages':{key:{'stamp':digest(src)}}}
            (out/'inbox.json').write_text(json.dumps(index))
            (src/'record.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'Submission changed'):
                review_result(task,out)
            self.assertEqual(task['status'],'RESEARCH_PENDING')

    def test_embedded_model_review_ids(self):
        from research.validation.workflow import task
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            ledger=p/'evidence.json'
            ledger.write_text(json.dumps({'valuation':{'sources':[{'url':'a'},{'id':'rate'}]}}))
            args=SimpleNamespace(input=p/'record.json',evidence=ledger,profile='deep-research',out=p,test_mode=False)
            record=dict(author='analyst',sources=[dict(id='quarter')],claims=[])
            job=task(p,args,record,dict(digest='a',originals={}),p)
            self.assertEqual(job['source_ids'],['quarter','valuation.s1','valuation.rate'])

    def test_no_reviewer(self):
        task,=self.tick(29)
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(FileNotFoundError):
                review_result(task,Path(d))
            self.assertEqual(task['status'],'RESEARCH_PENDING')

    def test_reject_simulated(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/'inbox.json').write_text(json.dumps(dict(packages={'x':dict(decision='PASS',archive=d,research_id='x')})))
            (p/'manifest.json').write_text('{"environment":"simulation","files":{}}')
            (p/'report.json').write_text('{}')
            with self.assertRaises(ValueError):
                inbox(p)

    def test_service_failure(self):
        with tempfile.TemporaryDirectory() as d, patch('prices.get',side_effect=OSError()):
            result=fetch([('UBER','US','USD')],Path(d),Path(d))
            self.assertIn('error',result['UBER'])
            now=datetime(2026,12,31,22,tzinfo=timezone.utc)
            for i,n in [(0,0),(5,1),(6,0)]:
                notices=refresh(self.state,{'UBER':self.company},result,POLICY,now+timedelta(days=i))
                self.assertEqual(len(notices),n)
            self.assertFalse(self.state['tasks'])

    def test_no_partial_bar(self):
        stamp=int(datetime(2026,12,31,18,tzinfo=timezone.utc).timestamp())
        meta=dict(symbol='UBER',currency='USD',instrumentType='EQUITY',regularMarketTime=stamp,exchangeName='NYQ')
        a=dict(meta=meta,timestamp=[stamp],indicators={'quote':[{'close':[29]}]})
        def parse():
            return chart('UBER','US','USD','2026-12-31',json.dumps({'chart':{'result':[a]}}))
        with self.assertRaises(ValueError):
            parse()
        meta.update(regularMarketTime=stamp+3*3600,regularMarketPrice=58.37)
        self.assertEqual(parse()['price'],58.37)

    def test_calendar(self):
        now=datetime(2027,1,3,12,tzinfo=timezone.utc)
        self.assertEqual(session('US',now),'2026-12-31')
        self.assertEqual(session('JP',now),'2026-12-30')

    def test_frozen_economics(self):
        from research.watchlist.filings import reprice
        for ticker,p in [('TME',10.3),('PDD',86.48),('NTES',110.09),('TCOM',41.55)]:
            v=self.ledger[ticker]['versions'][-1]
            task=dict(path=v['path'],model=v['id'],quote=dict(price=p),checks=[],unresolved=[])
            reprice(task)
            self.assertAlmostEqual(task['constant_model']['Base'],v['values'][1],places=6)
            self.assertLess(abs(task['price_only_reverse']['residual']),.001)

    def test_bad_index(self):
        from research.watchlist.filings import start
        task,=self.tick(29)
        bad=dict(cik=1543151,tickers=['UBER'],filings=dict(recent=dict(filingDate=['2026-12-31'],
                 form=['8-K'],accessionNumber=['test'],primaryDocument=[])))
        with patch('research.watchlist.filings.get_submissions',return_value=bad):
            start(task,self.model)
        self.assertEqual(task['filing_status'],'UNKNOWN')
        self.assertEqual(task['status'],'RESEARCH_PENDING')

    def test_durable_refresh(self):
        now=datetime(2026,12,31,22,tzinfo=timezone.utc)
        q=dict(symbol='UBER',price=29,date='2026-12-31',currency='USD',exchange='NYQ',market='US',source='test')
        for n in (1,0):
            state=json.loads(json.dumps(self.state))
            result=refresh(state,{'UBER':deepcopy(self.company)},{'UBER':q},POLICY,now)
            self.assertEqual(len(result),n)
            self.assertEqual(len(state['tasks']),1)
            self.state=state

    def test_site_projection(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'index.html'
            p.write_text('<header></header><nav id="markets"></nav><main></main></html>')
            embed(p,{'name':'unrelated'})
            embed(p,{'name':'</script><script>bad()'})
            self.assertNotIn('unrelated',p.read_text())
            self.assertNotIn('<script>bad()',p.read_text())
            self.assertEqual(p.read_text().count('valuation-watch:start'),1)
