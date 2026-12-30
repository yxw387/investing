"""Check an independent review's attestations. Only the reviewer can assess truth."""
from datetime import datetime, timezone
import unicodedata

from .schema import day, present

TOPICS = ("support", "negatives", "bias", "cycle", "guidance", "price",
          "assumptions", "double_count", "loss", "failure")
SEVERITIES = ("Critical", "Major", "Minor", "Judgment")
RERUN = "Have a separate reviewer inspect the original evidence for this exact input and profile."


def _text(value):
    return present(value) and value.strip().casefold() not in {
        "na", "none", "todo", "pass", "ok", "无", "通过", "不适用", "待定"
    }


def _name(value):
    return "".join(unicodedata.normalize("NFKC", value).casefold().split())


def _keys(items, prefix):
    if not isinstance(items, list):
        return None
    keys = set()
    for index, item in enumerate(items, 1):
        if not isinstance(item, dict):
            return None
        key = item.get("id", f"{prefix}{index}")
        if not _text(key) or key in keys:
            return None
        keys.add(key)
    return keys


def validate(record: dict, review: dict | None, digest: str) -> list[dict]:
    checks = []

    def add(key, status, evidence, severity="Major", fix=RERUN):
        checks.append(dict(id="review." + key, status=status, severity=severity,
                           evidence=evidence, fix="" if status == "PASS" else fix))

    if review is None:
        add("missing", "UNKNOWN", "Independent review not supplied")
        return checks
    if not isinstance(review, dict) or not digest or review.get("digest") != digest:
        add("digest", "FAIL", "Malformed or stale independent review", "Critical")
        return checks
    add("digest", "PASS", digest)
    reviewer = review.get("reviewer")
    author = record.get("author", "researcher")
    if not _text(reviewer) or not _text(author) or _name(reviewer) == _name(author):
        add("independence", "FAIL", "Missing identity or self-review", "Critical")
        return checks
    add("independence", "PASS", f"Reviewer {reviewer} declared separately from author {author}")

    try:
        checked = datetime.fromisoformat(str(review.get("checked_at")).replace("Z", "+00:00"))
        if checked.utcoffset() is None or checked > datetime.now(timezone.utc):
            raise ValueError
        identity = record.get("identity")
        as_of = day(record.get("as_of"))
        if not as_of and isinstance(identity, dict):
            as_of = day(identity.get("valuation_date"))
        if as_of and checked.date() < as_of:
            raise ValueError
        add("time", "PASS", checked.isoformat())
    except ValueError:
        add("time", "FAIL", "Review timestamp missing, timezone-naive, in the future or before the research date")
        return checks

    sources = _keys(record.get("sources"), "s")
    claims = _keys(record.get("claims", []), "c")
    if not sources or claims is None:
        add("coverage", "FAIL", "Review needs original sources and unique reference IDs")
        return checks
    model = record.get("valuation")
    if isinstance(model, dict) and "sources" in model:
        nested = _keys(model["sources"], "s")
        model_ids = {"valuation." + key for key in nested or ()}
        if not model_ids or sources & model_ids:
            add("coverage", "FAIL", "Embedded model source IDs missing or ambiguous")
            return checks
        sources.update(model_ids)
    for name, keys in (("sources", sources), ("claims", claims), ("topics", set(TOPICS))):
        block = review.get(name)
        if not isinstance(block, dict) or set(block) != keys:
            add(name, "FAIL", f"Expected exactly {sorted(keys)} in {name}")
            return checks

    for key, result in review["sources"].items():
        if not isinstance(result, dict) or not _text(result.get("locator")) or not _text(result.get("evidence")):
            add("source." + key, "FAIL", "Missing primary evidence or locator")
            continue
        status = {"verified": "PASS", "unavailable": "UNKNOWN"}.get(str(result.get("status")), "FAIL")
        add("source." + key, status, f"{result['locator']} — {result['evidence']}")

    for key, note in review["topics"].items():
        if _text(note):
            add("topic." + key, "PASS", note)
        else:
            add("topic." + key, "FAIL", "Missing assessment or reason for inapplicability")

    issues = review.get("issues")
    if not isinstance(issues, list):
        add("issues", "FAIL", "Expected an explicit findings list")
        return checks
    # An ID can coincide with a topic name. Permit explicit paths to remove ambiguity.
    targets = sources | claims | set(TOPICS)
    targets |= {'claim.'+k for k in claims} | {'source.'+k for k in sources} | {'topic.'+k for k in TOPICS}
    findings = set()
    for index, issue in enumerate(issues, 1):
        key = f"issue.{index}"
        if (not isinstance(issue, dict)
                or not all(_text(issue.get(k)) for k in ("target", "problem", "evidence", "impact", "fix"))
                or issue.get("severity") not in SEVERITIES or issue["target"] not in targets):
            add(key, "FAIL", "Incomplete finding, unknown finding target or invalid severity")
            continue
        target = issue['target']
        if target.startswith('claim.') and target[6:] in claims:
            target = target[6:]
        findings.add((target, issue["severity"]))
        add(key, "FAIL", "{target} — {problem} | {evidence} | {impact}".format(**issue),
            issue["severity"], issue["fix"])

    for key, result in review["claims"].items():
        check = "claim." + key
        if not isinstance(result, dict) or not _text(result.get("evidence")):
            add(check, "FAIL", "Missing explanation of support")
            continue
        status, evidence = result.get("status"), result["evidence"]
        if status == "supported":
            add(check, "PASS", evidence)
        elif status == "unknown":
            add(check, "UNKNOWN", evidence)
        elif status == "judgment" and (key, "Judgment") in findings:
            add(check, "FAIL", evidence, "Judgment", "See the corresponding judgment finding.")
        elif status == "contradicted" and any((key, level) in findings for level in ("Major", "Critical")):
            add(check, "FAIL", evidence, "Major", "See the corresponding contradictory evidence.")
        else:
            add(check, "FAIL", "Invalid disposition or missing matching finding")
    return checks
