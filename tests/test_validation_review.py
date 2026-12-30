import unittest
from copy import deepcopy

from research.validation.review import TOPICS, validate
from research.validation.schema import digest


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.record = dict(author="Lab Analyst", as_of="2020-02-14",
                           sources=[dict(id="release", url="https://example.org/report")],
                           claims=[dict(id="profit", text="Quarterly income rose.",
                                        kind="fact", source_ids=["release"])])
        self.sha = digest(self.record, "quick-screen", {})
        self.review = dict(
            digest=self.sha, reviewer="second-reader", checked_at="2020-02-15T09:00:00Z",
            sources={"release": dict(status="verified", locator="p.4 Income statement",
                                     evidence="Quarterly net income increased from 4 to 5.")},
            claims={"profit": dict(status="supported", evidence="5 exceeded 4 for the quarter.")},
            topics={k: f"Examined {k} within scope of a historical quarterly comparison." for k in TOPICS},
            issues=[])

    def assess(self, review):
        return {r["id"]: r for r in validate(self.record, review, self.sha) if r["status"] != "PASS"}

    def test_independence_and_binding(self):
        self.assertEqual(self.assess(self.review), {})
        self.assertEqual(self.assess(None)["review.missing"]["status"], "UNKNOWN")
        for reviewer in ("ＬＡＢ Analyst", "lab analyst ", "  "):
            self.assertIn("review.independence", self.assess(dict(self.review, reviewer=reviewer)))
        for other in (digest(self.record, "valuation", {}), digest(self.record, "quick-screen", {"v": 2}),
                      digest(dict(self.record, claims=[]), "quick-screen", {})):
            self.assertIn("review.digest", self.assess(dict(self.review, digest=other)))
        for timestamp in ("2020-02-15", "2019-02-14T09:00:00Z", "2999-02-14T09:00:00Z"):
            self.assertIn("review.time", self.assess(dict(self.review, checked_at=timestamp)))

    def test_coverage_and_unavailable(self):
        for field in ("topics", "sources", "claims", "issues"):
            copy = deepcopy(self.review)
            del copy[field]
            self.assertIn("review." + field, self.assess(copy))
        copy = deepcopy(self.review)
        copy["sources"]["release"].update(status="unavailable", evidence="HTTP 503, no snapshot")
        self.assertEqual(self.assess(copy)["review.source.release"]["status"], "UNKNOWN")
        self.review["topics"]["bias"] = "N/A"
        self.assertIn("review.topic.bias", self.assess(self.review))

    def test_material_finding_not_silenced(self):
        self.review["claims"]["profit"]["status"] = "contradicted"
        issue = dict(target="profit", severity="Major", problem="Different periods compared",
                     evidence="Comparative column is YTD", impact="Trend unproven",
                     fix="Compare the same quarter last year")
        self.review["issues"].append(issue)
        self.assertEqual(self.assess(self.review)["review.issue.1"]["fix"], issue["fix"])
        issue["severity"] = "Minor"
        self.assertEqual(self.assess(self.review)["review.claim.profit"]["severity"], "Major")
        for field, value in (("target", "other"), ("severity", "minor"), ("impact", ""), ("fix", {})):
            with self.subTest(field=field):
                review = dict(self.review, issues=[dict(issue, **{field: value})])
                self.assertEqual(self.assess(review)["review.issue.1"]["severity"], "Major")

    def test_judgment_and_anonymous_native_sources(self):
        self.record = dict(sources=[{"input": "growth"}])
        self.sha = digest(self.record, "valuation", {})
        review = dict(self.review, digest=self.sha, claims={}, sources={"s1": self.review["sources"]["release"]})
        self.assertEqual(self.assess(review), {})
        self.assertIn("review.independence", self.assess(dict(review, reviewer="researcher")))
        issue = dict(target="assumptions", severity="Judgment", problem="Sustainability uncertain",
                     evidence="Market share varies", impact="Terminal economics depend on pricing",
                     fix="Owner to choose the appropriate margin assumption")
        review["issues"].append(issue)
        self.assertEqual(self.assess(review)["review.issue.1"]["severity"], "Judgment")

    def test_embedded_model_needs_independent_source_coverage(self):
        self.record["valuation"] = {"sources": [{"input": "cash"}]}
        self.sha = digest(self.record, "deep-research", {})
        self.review["digest"] = self.sha
        self.assertIn("review.sources", self.assess(self.review))
        self.review["sources"]["valuation.s1"] = dict(
            status="verified", locator="Balance sheet p.6", evidence="Cash and equivalents, 20")
        self.assertEqual(self.assess(self.review), {})
