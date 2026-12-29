import sqlite3
import unittest
from copy import deepcopy

from research.daily import latest, publish, transition


class Daily(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.execute('CREATE TABLE snapshots(id INTEGER PRIMARY KEY, created TEXT, payload TEXT, delta TEXT)')
        self.base = dict(date='2026-11-30', period='2026-09-30', managers=list(range(39)),
                         universe=500, matched=400, results=[
                             dict(symbol=str(i), cusip=str(i), both=i == 0) for i in range(400)])
        self.new = deepcopy(self.base)
        self.new['date'] = '2026-12-01'
        self.new['results'][0]['both'] = False
        self.new['results'][1]['both'] = True

    def test_replay_and_delta(self):
        self.assertTrue(publish(self.db, self.base)['baseline'])
        self.assertTrue(publish(self.db, self.base)['duplicate'])
        self.new.update(period='2026-12-31', date='2027-02-28', filings=['new url'])
        result = publish(self.db, self.new)
        self.assertEqual(result['entered'], ['1'])
        self.assertEqual(result['exited'], ['0'])
        self.assertEqual(self.db.execute('SELECT count(*) FROM snapshots').fetchone()[0], 2)

    def test_missing_and_identity(self):
        self.new['results'].pop(0)
        self.new['results'][0]['cusip'] = 'changed'
        self.assertEqual(transition(self.base, self.new)['review'], ['0', '1'])
        self.new['results'][0].update(symbol='0', both=True)
        self.assertEqual(transition(self.base, self.new)['review'], ['0'])

    def test_manager_change(self):
        self.new['managers'].pop()
        result = transition(self.base, self.new)
        self.assertEqual(result['review'], ['0', '1'])
        self.assertFalse(result['exited'])

    def test_reject_bad_inputs_preserve_last(self):
        publish(self.db, self.base)
        for change in [dict(results=[]), dict(results=self.new['results'][:350]),
                       dict(date='2026-11-29'), dict(period='2026-06-30'),
                       dict(managers=[]), dict(universe=400)]:
            with self.assertRaises(ValueError):
                publish(self.db, dict(self.new, **change))
            self.assertEqual(latest(self.db), self.base)

    def test_cli_failure_and_recovery(self):
        import io
        import sys
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from research import daily
        with TemporaryDirectory() as tmp, patch.object(daily, 'STATE', Path(tmp)), \
                patch.object(sys, 'argv', ['daily']), patch('sys.stdout', new_callable=io.StringIO), \
                patch('sys.stderr', new_callable=io.StringIO), \
                patch.object(daily, 'run', side_effect=[self.base, ValueError('bad data'), self.base]):
            self.assertEqual(daily.main(), 0)
            self.assertEqual(daily.main(), 1)
            self.assertEqual(daily.main(), 0)
            db = sqlite3.connect(Path(tmp)/'daily.sqlite')
            self.assertEqual(latest(db), self.base)
            self.assertEqual(db.execute('SELECT count(*) FROM snapshots').fetchone()[0], 1)
            self.assertEqual([s for s, in db.execute('SELECT status FROM runs ORDER BY id')],
                             ['ok', 'failed', 'ok'])
            db.close()
