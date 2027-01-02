# Investing

Load only the Skill for the current step and its relevant references, issuer history and originals. Resolve links from the real SKILL.md. For missing local Skills use [setup](SKILLS.md) or read the matching .cursor/skills source directly.

- 01 automatically uses structured-research for every new company screen (default quick-screen). 02 uses valuation or thesis-review and portfolio-review for account checks. 03 uses initial-research, deep-research or earnings-update.
- Use personal-valuation and the relevant value-cashflow-assets calculator for valuations. Require the model and checker. Report every failed check with evidence.
- Before delivery, archive or publication run [Validator](research/validation/README.md) with separate evidence. Accept legacy JSON and Markdown directly, reconcile original.md, record.md and tables. Repair at most three rounds. Explicitly delegate each pending research-review to an independent fresh-context subagent. Never self-sign. Revalidate changes and deliver only current PASS archives. Otherwise retain REVIEW_PENDING with a resumable task or BLOCKED. UNKNOWN stays unresolved.
- After valuations or dashboard rebuilds run valuation-watchlist. After validated archives or valuations run thesis-extraction. Use price-triggered-review and thesis-review for linked events. 00 consumes only validated judgment items. Agents handle technical failures.
- 04 uses verify-investing for calculators, tests and dashboard, plus python3 -m research.validation.quality. Preserve audit evidence. Keep private data outside Git and simulations separate. Never change historical originals, owner assumptions or decisions. No trading, publishing or reminder activation.

- 00 uses [chief-of-staff](.cursor/skills/chief-of-staff/SKILL.md) for daily priorities. Only revalidated decisions go to the owner.
