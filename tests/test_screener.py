import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "outputs"))

import asia
import banks
import classify
import dcf
import fetch
import validate
import watchlist


UNH_INCOME = """
financial:"USD"
period ending Dec 31, 2025
financialData:{datekey:["TTM","2025-12-31","2024-12-31","2023-12-31","2022-12-31"],revenueIns:[400,380,360,340,320],revenueAsReported:[401,381,361,341,321],opincIns:[40,38,36,34,32],ebit:[39,37,35,33,31]}
"""


def history_years(n=6, margin=0.20, roic=0.22, fcf=0.12, capex=0.04, growth=0.06):
    rows = []
    revenue = 100.0
    for i in range(n):
        year = 2020 + i
        rows.append(
            dict(
                year=year,
                end=f"{year}-12-31",
                revenue=revenue,
                op=revenue * margin,
                fcf=revenue * fcf,
                capex=revenue * capex,
                roic=roic,
            )
        )
        revenue *= 1 + growth
    return rows


class WatchlistTests(unittest.TestCase):
    def test_routes_us_hk_and_a_share_suffixes(self):
        self.assertEqual(watchlist.parse_symbol("BRK.B")["symbol"], "BRK-B")
        self.assertEqual(watchlist.parse_symbol("9988.HK"), {"symbol": "9988.HK", "market": "HK", "currency": "HKD"})
        self.assertEqual(watchlist.parse_symbol("00700.HK")["symbol"], "0700.HK")
        self.assertEqual(watchlist.parse_symbol("0700.HK")["symbol"], "0700.HK")
        self.assertEqual(watchlist.parse_symbol("858.SZ")["symbol"], "000858.SZ")
        self.assertEqual(watchlist.parse_symbol("600436.SS")["market"], "CN")
        self.assertIsNone(watchlist.parse_symbol("# comment"))

    def test_load_deduplicates_and_keeps_markets(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "watchlist.txt"
            path.write_text("SBUX\n9988.HK\n000858.SZ\nSBUX\n", encoding="utf-8")
            rows = watchlist.load(path)
        self.assertEqual([row["symbol"] for row in rows], ["SBUX", "9988.HK", "000858.SZ"])
        self.assertEqual({row["market"] for row in rows}, {"US", "HK", "CN"})


class FetchTests(unittest.TestCase):
    def test_retry_missing_keeps_existing_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "UNH-income-statement"
            path.write_text("cached-body", encoding="utf-8")
            with patch.object(fetch, "curl") as curl:
                text = fetch.fetch_text("https://stockanalysis.com/stocks/unh/financials/", path, retry_missing=True, max_age=1)
            self.assertEqual(text, "cached-body")
            curl.assert_not_called()

    def test_404_is_not_retried(self):
        with patch.object(fetch, "curl", return_value=(404, "missing")) as curl:
            with self.assertRaises(fetch.FetchError):
                fetch.fetch_text("https://stockanalysis.com/quote/hkg/9988/financials/", attempts=5)
        self.assertEqual(curl.call_count, 1)

    def test_429_backs_off_then_succeeds(self):
        responses = [(429, "slow"), (200, "x" * 200)]
        with patch.object(fetch, "curl", side_effect=responses), patch.object(fetch.time, "sleep"):
            text = fetch.fetch_text("https://stockanalysis.com/stocks/sbux/financials/", attempts=3)
        self.assertEqual(text, "x" * 200)

    def test_curl_disconnect_is_not_treated_as_success(self):
        completed = fetch.subprocess.CompletedProcess(
            args=[],
            returncode=18,
            stdout=b"partial-body200",
            stderr=b"transfer closed with outstanding read data remaining",
        )
        with patch.object(fetch.subprocess, "run", return_value=completed):
            with self.assertRaises(fetch.FetchError) as raised:
                fetch.curl("https://stockanalysis.com/stocks/sbux/financials/")
        self.assertIn("curl 18", str(raised.exception))


class StatementFallbackTests(unittest.TestCase):
    def test_insurance_keys_are_parsed(self):
        parsed = dcf.parse(UNH_INCOME)
        self.assertEqual(parsed["revenueIns"][0], 400)
        self.assertEqual(parsed["opincIns"][0], 40)

    def test_asia_table_reads_insurance_keys(self):
        with tempfile.TemporaryDirectory() as folder:
            funds = Path(folder) / "funds"
            funds.mkdir()
            (funds / "2318.HK.income").write_text(
                '(HKG:2318) Financials datekey:["TTM","2025-12-31"] fiscalYear:[2025,2025] '
                "revenueIns:[100,90] opincIns:[20,18] capex:[-1,-1] fcf:[8,7]",
                encoding="utf-8",
            )
            original = asia.W
            asia.W = Path(folder)
            try:
                table = asia.table("2318.HK", "income")
            finally:
                asia.W = original
        row = table["2025-12-31"]
        self.assertEqual(row["revenueIns"], 90)
        self.assertEqual(row["opincIns"], 18)
        self.assertNotIn("revenue", row)


class BankCurrencyTests(unittest.TestCase):
    def test_h_share_ke_follows_cny_reporting_currency(self):
        row = {"symbol": "1398.HK", "currency": "HKD"}
        listing_ke = 0.0875
        spread = {
            "1398.HK": {"beta": 1.0, "rf": 0.036, "rf_url": "https://www.tradingview.com/symbols/TVC-HK10Y/"},
            "601398.SS": {"beta": 1.0, "rf": 0.018, "rf_url": "https://www.tradingview.com/symbols/TVC-CN10Y/"},
        }
        ke, note = banks.reporting_ke(row, listing_ke, "CNY", spread)
        self.assertAlmostEqual(ke, 0.018 + 1.0 * 0.0507)
        self.assertIn("CNY", note)
        self.assertLess(ke, listing_ke)

    def test_same_currency_keeps_listing_ke(self):
        row = {"symbol": "601398.SS", "currency": "CNY"}
        ke, note = banks.reporting_ke(row, 0.08, "CNY", {})
        self.assertEqual(ke, 0.08)
        self.assertIn("上市", note)

    def test_snapshot_covers_later_annual_period_within_window(self):
        packed = banks.official_report("601398.SS", "2026-12-31")
        self.assertIsNotNone(packed)
        report, stale = packed
        self.assertTrue(stale)
        self.assertAlmostEqual(report["cet1"], 0.1307)
        self.assertIsNone(banks.official_report("601398.SS", "2027-06-30"))


class ClassifyTests(unittest.TestCase):
    def test_stable_quality_name_enters_compounder_pool(self):
        row = dict(
            symbol="QUAL",
            date="2026-12-24",
            market="US",
            sector="Technology",
            industry="Software - Application",
            op_margin=0.20,
            debt_equity=0.4,
            drop=False,
            deep=False,
            dd52=-0.12,
        )
        result = classify.analyse(row, history_years())
        self.assertEqual(result["group"], "优质复利")
        self.assertTrue(result["quality_pool"])
        self.assertTrue(result["selected"])
        self.assertGreaterEqual(result["score"], 70)

    def test_financials_stay_pending(self):
        row = dict(
            symbol="BAC",
            date="2026-12-24",
            market="US",
            sector="Financials",
            industry="Banks - Diversified",
            op_margin=0.30,
            debt_equity=1.0,
            drop=True,
            deep=True,
            dd52=-0.35,
        )
        result = classify.analyse(row, history_years())
        self.assertEqual(result["group"], "待核验")
        self.assertIsNone(result["score"])


class ValidateTests(unittest.TestCase):
    def test_small_universe_can_pass_with_min_rows(self):
        history_rows = history_years()
        classified = classify.analyse(
            dict(
                symbol="QUAL",
                date="2026-12-24",
                market="US",
                sector="Technology",
                industry="Software - Application",
                op_margin=0.20,
                debt_equity=0.4,
                drop=False,
                deep=False,
                dd52=-0.12,
            ),
            history_rows,
        )
        row = {
            "symbol": "QUAL",
            "date": "2026-12-24",
            "price": "100",
            "r30": "-0.04",
            "r90": "-0.08",
            "dd52": "-0.12",
            "drop": "False",
            "deep": "False",
            "group": classified["group"],
            "score": str(classified["score"]),
            "years": str(classified["years"]),
            "cycle": classified["cycle"],
            "selected": str(classified["selected"]),
            "reason": classified["reason"],
            "quality_pool": str(classified["quality_pool"]),
            "tier": classified["tier"],
            "market": "US",
            "currency": "USD",
            "roic_years": str(classified["roic_years"]),
            "fcf_years": str(classified["fcf_years"]),
            "positive_fcf": str(classified["positive_fcf"]),
            "median_margin": str(classified["median_margin"]),
            "median_roic": str(classified["median_roic"]),
        }
        errors, _ = validate.validate([row], {"QUAL": history_rows}, min_rows=1)
        self.assertEqual(errors, [])

    def test_default_floor_still_rejects_tiny_exports(self):
        errors, _ = validate.validate(
            [{"symbol": "QUAL", "date": "2026-12-24", "price": "1", "r30": "0", "r90": "0", "dd52": "0",
              "drop": "False", "deep": "False", "group": "待核验", "score": "", "years": "0",
              "cycle": "unknown", "selected": "False", "reason": "x"}],
            {"QUAL": []},
        )
        self.assertTrue(any("small universe" in item for item in errors))


class ConfigFileTests(unittest.TestCase):
    def test_extracted_snapshots_are_present(self):
        data = ROOT / "outputs" / "data"
        reports = json.loads((data / "bank_reports.json").read_text())
        params = json.loads((data / "market_params.json").read_text())
        overrides = json.loads((data / "sec_overrides.json").read_text())
        self.assertEqual(reports["period"], "2026-09-30")
        self.assertIn("601398.SS", reports["reports"])
        self.assertEqual(params["CN"]["currency"], "CNY")
        self.assertTrue(overrides["symbols"]["NKE"]["derive_op_from_gross_sga"])

    def test_dashboard_writers_use_utf8(self):
        source = (ROOT / "outputs" / "run.py").read_text(encoding="utf-8")
        self.assertIn("annual.js').write_text(", source)
        self.assertIn("encoding='utf-8'", source)
        self.assertIn("index.html').write_text(html, encoding='utf-8')", source)


if __name__ == "__main__":
    unittest.main()
