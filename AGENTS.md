# Investing repo agents

Valuation work follows `.cursor/skills/personal-valuation/SKILL.md`.

Verification of calculators, tests, and the dashboard follows `.cursor/skills/verify-investing/SKILL.md`.

Do not treat a narrative valuation as complete until the personal-valuation checks pass or each failed check is reported with evidence.

## Structured research v0.4.2

For **every new** company screen, including “研究一下某家公司是否值得进一步投资”, automatically follow [structured-research](.cursor/skills/structured-research/SKILL.md) through collection, structured authoring, repair, independent review and final verification. No extra user reminder is needed. Explicitly delegate each pending review to an independent, fresh-context subagent using research-review when available. Never sign your own review. Otherwise leave REVIEW_PENDING and the resumable task. Read [contract and commands](research/validation/STRUCTURED.md).

- 00 reads the current work/validation/inbox.json decisions only. Keep technical backlog with agents.
- 01 uses quick-screen, 02 uses valuation or thesis-review, 03 uses initial-research, deep-research or earnings-update. Only current PASS archives may be used. Do not trade or publish.
- 04 runs python3 -m research.validation.quality and regression tests and preserves evidence. Keep simulations and private work separate.

## Existing Markdown and legacy JSON acceptance

For new screens, research, valuation, earnings or thesis updates and pre-publication review, follow [Research Validator](research/validation/README.md). Trigger automatically before archiving, presenting to the owner or publishing. Accept Markdown directly (.md) or the existing JSON record. Keep a separate verified evidence ledger. For Markdown check record.md against original.md, reconcile prose with corrected tables and report theses.json to 00. Require the personal-valuation model on real valuations. Never use --test-mode for research or promote simulation results. UNKNOWN remains unresolved. Run `python3 -m research.validation --input FILE --profile PROFILE --evidence EVIDENCE --repair`. Have a separate reviewer use [.cursor/skills/research-review/SKILL.md](.cursor/skills/research-review/SKILL.md) on the resulting record and primary documents. Rerun the complete command with --review REVIEW. Re-review changed inputs, at most three repair rounds total. Preserve failed evidence and report the actual decision and audit path. Never accept missing evidence, self-review, an unreviewed draft or a successful test suite as report approval. Only PASS clears this gate. Do not edit historical originals, owner assumptions or decisions. Private material and output remain outside Git.

## Valuation Watchlist v0.4.3

After saving a personal valuation or rebuilding the screening dashboard, automatically run [valuation-watchlist](.cursor/skills/valuation-watchlist/SKILL.md) in the production checkout. Preserve all versions. 01 imports research, 02 and 03 use [price-triggered-review](.cursor/skills/price-triggered-review/SKILL.md) for pending events and delegate independent research-review. 00 reads only validated judgment items. 04 verifies timestamps, duplicate suppression, UI, tests and scheduled runs. Never infer trade authorization from price alerts.

## Thesis Monitor v0.5

After every new validated archive or valuation, 01–03 run [thesis-extraction](.cursor/skills/thesis-extraction/SKILL.md). For disclosures and linked price triggers use [thesis-review](.cursor/skills/thesis-review/SKILL.md) and delegate independent fresh-context review. 00 consumes only validated decisions in work/thesis/queue.json. 04 owns [CLI, evidence, tests and deployment](research/thesis/README.md). Keep reminders disabled. Never upload local snapshots.
