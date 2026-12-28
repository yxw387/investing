import unittest

from research import monitor


def feed(cik=1, n=1):
    return {"cik": cik, "filings": {"recent": {
        "form": ["10-Q", "10-Q/A"][:n],
        "accessionNumber": ["0000000001-26-000001", "0000000001-26-000002"][:n],
        "primaryDocument": ["q.htm", "a.htm"][:n],
        "filingDate": ["2026-01-01", "2026-01-02"][:n]}}}


class Inbox(unittest.TestCase):
    def setUp(self):
        self.db = monitor.connect(":memory:")
        self.addCleanup(self.db.close)

    def test_baseline_amendment_replay(self):
        def run(n):
            return monitor.poll(self.db, {"X":1}, lambda cik: feed(cik, n))
        self.assertEqual(run(1), (0, {}))
        self.assertEqual(run(2), (1, {}))
        self.assertEqual(run(2), (0, {}))
        self.assertEqual(self.db.execute("SELECT form FROM filings WHERE state='pending'").fetchall(), [('10-Q/A',)])

    def test_partial_failure(self):
        bad = feed(2, 2)
        bad["filings"]["recent"]["form"].pop()
        _, errors = monitor.poll(self.db, {"A":1, "B":2}, lambda c: bad if c==2 else feed(c))
        self.assertEqual(list(errors), ["B"])
        self.assertEqual(self.db.execute("SELECT cik FROM baseline").fetchall(), [(1,)])
        self.assertEqual(monitor.poll(self.db, {"B":2}, feed), (0, {}))

    def test_wrong_issuer(self):
        with self.assertRaises(ValueError):
            list(monitor.extract(feed(), 2))
