import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FCFF = ROOT / "value-cashflow-assets" / "scripts" / "value_fcff.py"
CASHFLOWS = ROOT / "value-cashflow-assets" / "scripts" / "value_cashflows.py"
FCFF_EXAMPLE = ROOT / "examples" / "fcff.json"
FCFE_EXAMPLE = ROOT / "examples" / "fcfe.json"


def run_script(script, *args):
    completed = subprocess.run(
        [sys.executable, str(script), *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    return completed


class FcffCliTests(unittest.TestCase):
    def test_example_prints_base_value(self):
        completed = run_script(FCFF, str(FCFF_EXAMPLE), "--compact")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertGreater(payload["scenario_results"][0]["equity_bridge"]["value_per_share"], 0)

    def test_reverse_recovers_example_price(self):
        base = json.loads(run_script(FCFF, str(FCFF_EXAMPLE), "--compact").stdout)
        price = base["scenario_results"][0]["equity_bridge"]["value_per_share"]
        completed = run_script(
            FCFF,
            str(FCFF_EXAMPLE),
            "--compact",
            "--reverse",
            str(price),
            "--driver",
            "revenue_growth",
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = json.loads(completed.stdout)
        reverse = payload["reverse"]
        self.assertAlmostEqual(reverse["recovered_price"], price, places=3)
        self.assertAlmostEqual(reverse["implied"], 0.08, places=3)

    def test_reverse_terminal_growth_and_margin_are_accepted(self):
        base = json.loads(run_script(FCFF, str(FCFF_EXAMPLE), "--compact").stdout)
        price = base["scenario_results"][0]["equity_bridge"]["value_per_share"]
        for driver in ("terminal.growth", "ebit_margin"):
            completed = run_script(
                FCFF,
                str(FCFF_EXAMPLE),
                "--compact",
                "--reverse",
                str(price),
                "--driver",
                driver,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr + driver)
            reverse = json.loads(completed.stdout)["reverse"]
            self.assertAlmostEqual(reverse["recovered_price"], price, places=3)


class CashflowCliTests(unittest.TestCase):
    def test_fcfe_example_is_ten_per_share(self):
        completed = run_script(CASHFLOWS, str(FCFE_EXAMPLE))
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = json.loads(completed.stdout)
        value = payload["scenario_results"][0]["value_per_share"]
        self.assertAlmostEqual(value, 10.0)


if __name__ == "__main__":
    unittest.main()
