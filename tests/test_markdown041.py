"""Lossless Markdown intake; synthetic fragments never enter the research archive."""
import unittest

from research.validation.markdown import parse


class MarkdownIntake(unittest.TestCase):
    def test_anchored_cells_and_body(self):
        text = ("# Noon — Quick Screen\r\nCurrency: CAD\r\nUnits: millions\r\n"
                "Plain text.\r\nMetric | FY2023 | FY2024\r\n---|---|---\r\n"
                "**Revenue** | **1,200** | 1,200\r\nNet income | (66) | −13\r\n")
        d = parse(text)
        self.assertEqual(d["text"], text)
        self.assertEqual(d["headings"][0]["title"], "Noon — Quick Screen")
        self.assertEqual(d["tables"][0]["line"], 5)
        self.assertEqual(d["meta"]["company"], "Noon")
        self.assertEqual([c["value"] for c in d["cells"]], [1200, 1200, -66, -13])
        self.assertNotEqual(d["cells"][0]["start"], d["cells"][1]["start"])
        for c in d["cells"]:
            self.assertEqual(c["raw"], text.splitlines()[c["line"]-1][c["start"]:c["end"]])
            self.assertEqual(c["scale"], 1e6)
            self.assertEqual(c["currency"], "CAD")

    def test_restatement_scope(self):
        text = """## Attachment X
Document ID: OLD
Publication Date: 2025-06-30
Fiscal Period: FY2025 Q1
Cash: EUR 18 million
Debt: EUR 33 million
## Attachment Y
Document ID: NEW
Amends: OLD
Publication Date: 2025-07-01
Fiscal Period: FY2025 Q1
Debt:
Previously reported: EUR 33 million
Corrected amount: EUR 23 million"""
        d = parse(text)
        a, b = d["sources"]
        self.assertEqual(d["cells"], [])
        self.assertEqual(a["cells"][1]["value"], 33)
        self.assertEqual(b["amends"], "OLD")
        self.assertEqual([(c["period"], c["key"], c["value"]) for c in b["cells"]],
                         [("2025Q1", "debt", 23)])

    def test_bad_numbers_and_fenced_text(self):
        text = """Ticker: ABC
<!--
Ticker: XYZ
-->
~~~
Revenue: 1
~~~
Revenue: 1,2
CapEx: =42+2
EBIT: N/A
Operating cash flow: 10%
Debt: 1.2–1.6 bn
Cash: 42"""
        d = parse(text)
        self.assertEqual(d["meta"]["ticker"], "ABC")
        self.assertEqual([c["value"] for c in d["cells"]], [None]*5+[42])
        self.assertEqual(len(d["unknown"]), 5)

    def test_valuation_and_theses(self):
        d = parse("""## 预测假设
WACC: 8%
永续增长率：3%
Revenue CAGR, Years 2–4: 6.5%
## 预测
| Year | 营业收入 | FCFF |
|---|---|---|
| 2031 | 120 | 65 |
### 核心假设 1 — 续约率将提升
支持证据：附件 A
反证：附件 B
失效条件：续约率连续两季低于七成
置信度：65%
置信依据：历史队列
验证指标：续约率
下次验证：2027-01-01""")
        self.assertEqual([(c["key"], c["value"], c["period"]) for c in d["cells"]],
                         [("wacc", .08, ""), ("terminal_growth", .03, ""),
                          ("growth_2_4", .065, ""), ("revenue", 120, "2031"),
                          ("fcff", 65, "2031")])
        claim, = d["theses"]
        self.assertEqual(claim["confidence"], .65)
        self.assertEqual(claim["contradicting_evidence"], ["附件 B"])
        self.assertEqual(claim["next_review_trigger"], "2027-01-01")

    def test_locators_and_dates(self):
        d = parse("""## Source A
Document ID: A1
Publication date: 2025-01-02
URL: [Annual report](https://example.org/ad.pdf)
## Source B
Document ID: A2
Locator: attachment:annual.pdf""")
        self.assertEqual(d["dates"], [{"line": 3, "date": "2025-01-02"}])
        self.assertEqual([s["url"] for s in d["sources"]],
                         ["https://example.org/ad.pdf", "attachment:annual.pdf"])

    def test_metadata_conflicts(self):
        d = parse("Ticker: ABC\nTicker: CAB\nCompany: Elm Inc.\n")
        self.assertIsNone(d["meta"]["ticker"])
        self.assertEqual(d["meta"]["company"], "Elm Inc.")
        self.assertEqual(d["locations"]["ticker"], [1, 2])
