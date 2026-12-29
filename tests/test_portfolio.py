import unittest
import sqlite3
from research.portfolio.manage import connect,weights,ranking
from research.performance.returns import performance,contribution,scenario
from research.risk.stress import stress,runway,reconcile


class Portfolio(unittest.TestCase):
    def setUp(self):
        self.db=db=connect(':memory:')
        self.addCleanup(db.close)
        db.execute("insert into snapshots values('s','2025-01-01','fixture','AUD',1,null)")
        db.execute("""insert into positions(snapshot,account,market,symbol,kind,currency,
          quantity,price,price_date,fx,fx_date,fx_pair) values
          ('s','a','US','X','equity','USD',2,25,'2025-01-01',1.5,'2025-01-01','USD/AUD'),
          ('s','a','AU','AUD','cash','AUD',25,1,'2025-01-01',null,null,null)""")

    def test_stress(self):
        rows=weights(self.db,'s')
        loss=stress(rows,{('US','X'):-.2,('AU','AUD'):0},{'USD':-.1,'AUD':0})
        self.assertAlmostEqual(sum(loss.values()),-.21)
        with self.assertRaises(KeyError):
            stress(rows,{},{})

    def test_stale_or_inverse(self):
        self.db.commit()
        for day,pair in [('2024-12-31','USD/AUD'),('2025-01-01','AUD/USD')]:
            with self.db:
                self.db.execute("""insert into positions(snapshot,account,market,symbol,kind,currency,
                 quantity,price,price_date,fx,fx_date,fx_pair) values
                 ('s',?,'US','Y','equity','USD',1,1,?,1.5,'2025-01-01',?)""",(pair,day,pair))
                with self.assertRaises(ValueError):
                    weights(self.db,'s')
                self.db.rollback()

    def test_append(self):
        sql="insert into ledger(account,event_id,occurred,kind,currency,source) values('a','1','2025-01-01','buy','USD','test')"
        self.db.execute(sql)
        for q in [sql,'delete from ledger',"update ledger set amount=1"]:
            with self.assertRaises(sqlite3.IntegrityError):
                self.db.execute(q)
        self.assertTrue(reconcile(10,[('split',3),('trade',-1)],29))
        self.assertFalse(reconcile(10,[('split',3)],10))

    def test_flows(self):
        rows=[dict(series='a',currency='USD',day=d,closing=v,external_eod=f,
                   benchmark_total_index=100) for d,v,f in
              [('2025-01-01',100,0),('2025-06-01',200,100),('2026-01-01',200,0)]]
        p=performance(rows)
        for v in p.values():
            self.assertAlmostEqual(v,0)
        rows[1]['closing']=180
        self.assertAlmostEqual(performance(rows)['mdd'],-.2)
        self.assertAlmostEqual(sum(contribution(100,.1,-.1,2,1,100).values()),0)
        self.assertAlmostEqual(scenario(100,130,[1]*3,1,3)['break_even_exit'],98)

    def test_sequence(self):
        def end(seq):
            return list(runway(100,0,[(10,0,r) for r in seq]))[-1]['capital']
        self.assertLess(end([-.5,1]),end([1,-.5]))

    def test_ideas(self):
        data=list(ranking('2026-12-29'))
        self.assertTrue(all(r['price'] and not r['allocation_rank'] for r in data))
        self.assertEqual(len({r['ticker'] for r in data}),6)
