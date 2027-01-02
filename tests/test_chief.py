from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from research.chief import brief, digest, summary


class ChiefTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root/'work'
        self.now = datetime(2027, 1, 2, tzinfo=timezone.utc)
        self.at = self.now.isoformat()
        (self.root/'research/coverage').mkdir(parents=True)
        (self.root/'research/coverage/watchlist.txt').write_text('AAA')
        self.write('thesis/checks.json', rows=[])
        self.checks = self.work/'thesis/checks.json'
        self.checks.write_text(json.dumps([dict(issuer='AAA',source='SEC',ok=1,at=self.at)]))
        self.price = dict(id='one', ticker='AAA', status='RESEARCH_PENDING',
                          priority='P2', action='check', day='2027-01-01')
        self.write('watchlist/state.json', updated=self.at, companies={}, tasks={'one':self.price})
        self.write('thesis/snapshot.json', at=self.at, jobs={
            'one':dict(self.price, priority='P0', causes=['price',dict(thesis='A')])})
        self.write('validation/inbox.json', packages={}, decisions=[{'question':'unverified'}])
        (self.work/'inbox').mkdir()
        db = self.work/'research/daily/daily.sqlite'
        db.parent.mkdir(parents=True)
        with closing(sqlite3.connect(db)) as conn:
            conn.executescript("""CREATE TABLE runs(id, status);
                INSERT INTO runs VALUES (1,'ok');
                CREATE TABLE snapshots(id, created, delta);""")
            conn.execute('INSERT INTO snapshots VALUES(1,?,?)',
                         (self.at,json.dumps(dict(entered=['BBB'],review=[]))))
            conn.commit()

    def write(self, name, **kw):
        dest = self.work/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(json.dumps(kw))

    def test_join_without_double_count_or_cached_question(self):
        result = brief(self.root,self.now)
        self.assertEqual(result['coverage'],'OK')
        self.assertEqual(result['decisions'],[])
        self.assertEqual([t['priority'] for t in result['tasks']],['P0','P3'])
        self.assertEqual(len(result['tasks'][0]['steps']),2)
        self.assertEqual(result,brief(self.root,self.now))

    def test_closed_price_not_revived_by_mirror(self):
        self.write('watchlist/state.json', updated=self.at, companies={}, tasks={'one':dict(self.price,status='PASS')})
        self.write('thesis/snapshot.json', at=self.at, jobs={'one':dict(self.price,causes=['price'])})
        self.assertEqual([t['ticker'] for t in brief(self.root,self.now)['tasks']],['BBB'])

    def test_missing_and_stale(self):
        (self.work/'watchlist/state.json').unlink()
        result = brief(self.root,self.now+timedelta(days=4))
        self.assertEqual(result['coverage'],'PARTIAL')
        self.assertEqual([t['ticker'] for t in result['tasks']],['AAA'])

    def test_source_outage_preserves_queue(self):
        self.checks.write_text('[]')
        data = brief(self.root,self.now)
        self.assertIn('AAA SEC 未核实',data['technical'])
        self.assertEqual(len(data['tasks']),2)

    def test_all_urgent_visible(self):
        self.write('watchlist/state.json', updated=self.at, companies={}, tasks={
            str(i):dict(self.price, id=str(i), priority='P0') for i in range(4)})
        self.assertEqual(summary(brief(self.root,self.now),1).count('P0 '),5)

    def test_validation_routes(self):
        self.write('inbox/abc/record.json',test=True)
        stamp = digest(self.work/'inbox/abc')
        self.write('validation/inbox.json', packages={
            'abc':dict(decision='REVIEW_PENDING',stamp=stamp), 'bad':dict(decision='BLOCKED')})
        result = brief(self.root,self.now)
        self.assertEqual([t['priority'] for t in result['tasks']],['P0','P1','P2','P3'])
        self.assertFalse(result['decisions'])

    def test_recheck_and_expire_decision(self):
        self.write('inbox/abc/record.json',test=True)
        run = self.work/'validation/run-1'
        meta = dict(decision='HUMAN REVIEW',research_id='abc',digest='v1')
        self.write('validation/inbox.json', packages={'abc':dict(meta,output=str(run),
                   stamp=digest(self.work/'inbox/abc'))})
        self.write('validation/run-1/report.json',**meta,environment='research',
                   profile='initial-research',review_status='RECEIVED')
        item = dict(category='growth',question='Which growth?',why='range',options=['a','b'],
                    valuation_impact='large',urgency='today',supporting_evidence=['A'],
                    contradicting_evidence=[])
        self.write('validation/run-1/record.json',research_id='abc',company='AAA',human_decisions=[item])
        self.write('validation/run-1/review.json',issues=[])
        self.write('validation/run-1/evidence.json')
        row = dict(item,company='AAA',research_id='abc',digest='v1')
        (run/'decisions.json').write_text(json.dumps([row]))
        with patch('research.chief.inspect_record',return_value=(dict(meta,review_status='RECEIVED'),)):
            self.assertEqual(brief(self.root,self.now)['decisions'],[row])
            self.write('inbox/abc/record.json',changed=True)
            self.assertFalse(brief(self.root,self.now)['decisions'])
