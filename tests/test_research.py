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

    def test_missing_primary_document_is_skipped(self):
        data = feed(1, 2)
        data["filings"]["recent"]["primaryDocument"][0] = ""
        rows = list(monitor.extract(data, 1))
        self.assertEqual([row[0] for row in rows], ["0000000001-26-000002"])

    def test_cik_lookup_prefers_prices_then_overrides_then_tickers(self):
        prices = {"SBUX": None, "AAPL": 320193}
        overrides = {"SBUX": 829224}
        tickers = monitor.ticker_map({"0": {"cik_str": 78003, "ticker": "PFE", "title": "Pfizer"}})
        self.assertEqual(monitor.resolve_cik("AAPL", prices, overrides, tickers), 320193)
        self.assertEqual(monitor.resolve_cik("SBUX", prices, overrides, tickers), 829224)
        self.assertEqual(monitor.resolve_cik("PFE", prices, overrides, tickers), 78003)
        self.assertIsNone(monitor.resolve_cik("MISSING", prices, overrides, tickers))

    def test_ack_accepts_multiple_rows_and_replay(self):
        self.db.execute(
            "INSERT INTO filings VALUES (1,'0000000001-26-000001','AAA','2026-01-01','8-K','https://example.com/a','pending')"
        )
        self.db.execute(
            "INSERT INTO filings VALUES (2,'0000000001-26-000001','BBB','2026-01-01','8-K','https://example.com/b','pending')"
        )
        self.assertEqual(monitor.acknowledge(self.db, "0000000001-26-000001"), 2)
        self.assertEqual(monitor.acknowledge(self.db, "0000000001-26-000001"), 0)
        with self.assertRaises(SystemExit):
            monitor.acknowledge(self.db, "0000000001-26-000099")

    def test_resolved_companies_do_not_require_ticker_service(self):
        def unavailable():
            self.fail("should not fetch tickers")
        self.assertEqual(monitor.resolve_companies(["A", "B"], {"A": 1}, {}, {"B": 2}, unavailable),
                         {"A": 1, "B": 2})

    def test_lookup_outage_preserves_known_issuers(self):
        def unavailable():
            raise OSError("offline")
        companies = monitor.resolve_companies(["A", "B"], {"A": 1}, {}, {}, unavailable)
        added, errors = monitor.poll(self.db, companies, feed)
        self.assertEqual(list(errors), ["B"])
        self.assertEqual(self.db.execute("SELECT cik FROM baseline").fetchall(), [(1,)])
