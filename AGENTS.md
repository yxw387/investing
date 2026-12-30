# Investing repo agents

Valuation work follows `.cursor/skills/personal-valuation/SKILL.md`.

Verification of calculators, tests, and the dashboard follows `.cursor/skills/verify-investing/SKILL.md`.

Do not treat a narrative valuation as complete until the personal-valuation checks pass or each failed check is reported with evidence.

## Research acceptance

For new screens, research, valuation, earnings or thesis updates and pre-publication review, follow [Research Validator](research/validation/README.md). Trigger automatically before archiving, presenting to the owner or publishing. Accept Markdown directly (.md) or the existing JSON record. Keep a separate verified evidence ledger. For Markdown check record.md against original.md, reconcile prose with corrected tables and report theses.json to 00. Require the personal-valuation model on real valuations. Never use --test-mode for research or promote simulation results. UNKNOWN remains unresolved. Run `python3 -m research.validation --input FILE --profile PROFILE --evidence EVIDENCE --repair`. Have a separate reviewer use [.cursor/skills/research-review/SKILL.md](.cursor/skills/research-review/SKILL.md) on the resulting record and primary documents. Rerun the complete command with --review REVIEW. Re-review changed inputs, at most three repair rounds total. Preserve failed evidence and report the actual decision and audit path. Never accept missing evidence, self-review, an unreviewed draft or a successful test suite as report approval. Only PASS clears this gate. Do not edit historical originals, owner assumptions or decisions. Private material and output remain outside Git.
