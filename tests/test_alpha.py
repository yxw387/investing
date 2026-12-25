import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "outputs"))

import alpha
import betas
import dcf


def base_model(**overrides):
    model = dict(
        rev=1000,
        margin=0.20,
        tax=0.21,
        g=0.06,
        w=0.09,
        t=0.025,
        roc=0.18,
        invest=0.30,
        net=50,
        minority=0,
        shares=100,
        fx=1,
        historical=0.07,
    )
    model.update(overrides)
    return model


class ReverseDcfTests(unittest.TestCase):
    def test_implied_growth_recovers_model_price(self):
        z = base_model()
        price = dcf.calculate(z)[0]
        implied, note = dcf.implied_growth(z, price)
        self.assertEqual(note, "")
        self.assertIsNotNone(implied)
        self.assertAlmostEqual(implied, z["g"], places=3)
        self.assertAlmostEqual(dcf.value_at(z, g=implied), price, delta=0.05)

    def test_cheaper_price_implies_lower_growth(self):
        z = base_model()
        fair = dcf.calculate(z)[0]
        implied, _ = dcf.implied_growth(z, fair * 0.7)
        self.assertLess(implied, z["g"])

    def test_stable_growth_cannot_exceed_cashflow_riskfree_rate(self):
        self.assertAlmostEqual(dcf.stable_growth(0.01542), 0.01542)
        self.assertAlmostEqual(dcf.stable_growth(0.0503), 0.025)
        z = base_model(t=0.01542, tmax=0.01542, w=0.05)
        bull = dcf.calculate(z, 1)[0]
        base = dcf.calculate(z)[0]
        self.assertGreater(bull, base)


class AlphaScoreTests(unittest.TestCase):
    def universe(self):
        rows = []
        for i, symbol in enumerate(["AAA", "BBB", "CCC", "DDD", "EEE", "FFF"]):
            rows.append(
                dict(
                    symbol=symbol,
                    name=symbol,
                    market="US",
                    sector="Technology",
                    industry="Software - Application",
                    group="优质复利",
                    quality_pool=True,
                    recovery=False,
                    bank=False,
                    blue_qualified=False,
                    blue_discount=False,
                    cycle="low",
                    price=100,
                    pe=12 + i,
                    fcf_yield=0.09 - i * 0.005,
                    wacc=0.08,
                    ke=0.09,
                    rf=0.04,
                    spread=0.12,
                    score=80,
                    fcf_years=8,
                    positive_fcf=8,
                    op_margin=0.22,
                    median_margin=0.20,
                    dd52=-0.18,
                    r30=-0.04,
                    r90=-0.12,
                    debt_equity=0.3,
                    sales_growth_5y=0.08,
                    date="2026-12-24",
                    events=[],
                    dcf=130,
                    mos=0.23,
                    terminal_weight=0.60,
                    implied_g=0.02,
                    growth_gap=0.06,
                    model={"w": 0.09, "historical": 0.08},
                )
            )
        trap = dict(rows[0])
        trap.update(
            symbol="TRAP",
            name="TRAP",
            group="周期股",
            quality_pool=False,
            cycle="high",
            fcf_yield=0.16,
            op_margin=0.25,
            median_margin=0.18,
            pe=8,
        )
        rows.append(trap)
        return rows

    def test_quality_cheap_name_ranks_as_alpha(self):
        rows = alpha.enrich(self.universe())
        cheap = next(r for r in rows if r["symbol"] == "AAA")
        expensive = next(r for r in rows if r["symbol"] == "FFF")
        trap = next(r for r in rows if r["symbol"] == "TRAP")
        self.assertTrue(cheap["alpha"])
        self.assertGreater(cheap["alpha_score"], expensive["alpha_score"])
        self.assertTrue(trap["cycle_trap"])
        self.assertFalse(trap["alpha"])
        self.assertEqual(trap["alpha_bucket"], "周期陷阱观察")
        self.assertEqual(cheap["alpha_rank"], 1)
        self.assertTrue(cheap["alpha_bucket"])

    def test_hurdle_does_not_use_raw_sub_five_percent_wacc(self):
        row = dict(wacc=0.023, ke=0.07, rf=0.018, model={"w": 0.05}, sector="Consumer Defensive")
        self.assertGreaterEqual(alpha.hurdle_rate(row), 0.06)


class BottomUpBetaTests(unittest.TestCase):
    def test_pharma_beta_relevers_with_company_debt(self):
        low, industry, _ = betas.levered_beta("CN", "Pharmaceuticals: Major", "Health Technology", debt=8, equity=100, tax=0.25)
        high, _, _ = betas.levered_beta("CN", "Pharmaceuticals: Major", "Health Technology", debt=40, equity=100, tax=0.25)
        self.assertEqual(industry, "Drugs (Pharmaceutical)")
        self.assertGreater(high, low)
        self.assertGreater(low, 1.0)

    def test_bank_uses_industry_levered_beta(self):
        beta, industry, note = betas.levered_beta("US", "Regional Banks", "Financials", debt=200, equity=100, tax=0.21)
        self.assertEqual(industry, "Banks (Regional)")
        self.assertAlmostEqual(beta, 0.40)
        self.assertIn("金融业", note)

    def test_small_china_industry_keeps_published_beta(self):
        beta, industry, _ = betas.levered_beta("CN", "Beverages: Non-Alcoholic", "Consumer Non-Durables", debt=8, equity=100, tax=0.25)
        self.assertEqual(industry, "Beverage (Soft)")
        self.assertGreater(beta, 1.3)

    def test_missing_china_reit_beta_falls_back_to_real_estate(self):
        _, industry, _ = betas.levered_beta("CN", "Real Estate Investment Trusts", "Real Estate")
        self.assertEqual(industry, "Real Estate (General/Diversified)")


if __name__ == "__main__":
    unittest.main()
