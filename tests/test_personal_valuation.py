import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".cursor/skills/personal-valuation/scripts"))

import check_valuation as cv

DEMO = ROOT / "examples/personal-valuation/demo-fcff.json"


def load_demo():
    return json.loads(DEMO.read_text(encoding="utf-8"))


class PersonalValuationTests(unittest.TestCase):
    def evaluate(self, record):
        return cv.evaluate(record, DEMO)

    def failed_names(self, record):
        return self.evaluate(record)["failed"]

    def test_demo_record_passes_all_required_checks(self):
        report = self.evaluate(load_demo())
        self.assertTrue(report["passed"], report["failed"])
        self.assertAlmostEqual(report["value_per_share"], 39.7347690644, places=6)

    def test_identity_mismatch_fails(self):
        record = load_demo()
        record["identity"]["currency"] = "HKD"
        self.assertIn("identity", self.failed_names(record))

    def test_wrong_tool_version_fails(self):
        record = load_demo()
        record["tool"]["version"] = "1.0.0"
        self.assertIn("tool", self.failed_names(record))

    def test_incomplete_sources_fail(self):
        record = load_demo()
        record["sources"] = record["sources"][:1]
        self.assertIn("sources", self.failed_names(record))

    def test_history_mismatch_fails(self):
        record = load_demo()
        record["history"]["revenue"] = 1
        self.assertIn("history", self.failed_names(record))

    def test_mixed_assumption_lists_fail(self):
        record = load_demo()
        record["assumptions"]["guidance"].append(record["assumptions"]["facts"][0])
        self.assertIn("assumptions", self.failed_names(record))

    def test_fcff_tampering_is_detected_by_fresh_run(self):
        record = load_demo()
        record["saved_output"]["scenario_results"][1]["forecast"][0]["fcff"] = 0
        self.assertIn("reproducible", self.failed_names(record))

    def test_terminal_growth_above_riskfree_fails(self):
        record = load_demo()
        for scenario in record["model_input"]["scenarios"]:
            scenario["terminal"]["growth"] = 0.05
        record["model_input"]["riskfree_rate"] = 0.04
        self.assertIn("wacc_vs_growth", self.failed_names(record))

    def test_cash_double_count_fails(self):
        record = load_demo()
        record["bridge_policy"]["cash_in_operating_forecast"] = True
        self.assertIn("cash_debt_double_count", self.failed_names(record))

    def test_dilution_double_count_fails(self):
        record = load_demo()
        record["model_input"]["base"]["option_value"] = 100
        record["bridge_policy"]["share_basis"] = "diluted"
        record["bridge_policy"]["option_treatment"] = "deduct_option_value"
        self.assertIn("dilution_double_count", self.failed_names(record))

    def test_lease_double_count_fails(self):
        record = load_demo()
        record["bridge_policy"]["lease_treatment"] = "rent_in_ebit"
        record["bridge_policy"]["lease_debt"] = 200
        self.assertIn("lease_double_count", self.failed_names(record))

    def test_sbc_without_dilution_fails(self):
        record = load_demo()
        record["bridge_policy"]["sbc_treatment"] = "added_back"
        record["bridge_policy"]["share_basis"] = "basic"
        record["bridge_policy"]["option_treatment"] = "none"
        self.assertIn("sbc_dilution", self.failed_names(record))

    def test_fiscal_calendar_mix_fails(self):
        record = load_demo()
        record["history"]["fiscal_year_end"] = "06-30"
        record["history"]["source_period_labels"] = ["FY2025", "CY2025"]
        record["history"]["calendarized"] = False
        self.assertIn("fiscal_vs_calendar", self.failed_names(record))

    def test_stale_discount_timing_fails(self):
        record = load_demo()
        record["discount"]["updated_for_valuation_date"] = False
        self.assertIn("discount_timing", self.failed_names(record))

    def test_inverted_scenarios_fail(self):
        record = load_demo()
        scenarios = record["model_input"]["scenarios"]
        scenarios[0]["forecast"]["revenue_growth"], scenarios[2]["forecast"]["revenue_growth"] = (
            scenarios[2]["forecast"]["revenue_growth"],
            scenarios[0]["forecast"]["revenue_growth"],
        )
        self.assertIn("scenario_consistency", self.failed_names(record))

    def test_reverse_requires_price_for_operating_module(self):
        record = load_demo()
        record["identity"].pop("price")
        self.assertIn("reverse_valuation", self.failed_names(record))

    def test_biotech_requires_pipeline_modules(self):
        record = load_demo()
        record["company_type"] = "biotech"
        record["modules"] = ["fcff"]
        failed = self.failed_names(record)
        self.assertIn("company_modules", failed)
        self.assertIn("tool", failed)

    def test_previous_change_needs_explanation(self):
        record = load_demo()
        record.pop("change_explanation")
        self.assertIn("previous_comparison", self.failed_names(record))


if __name__ == "__main__":
    unittest.main()
