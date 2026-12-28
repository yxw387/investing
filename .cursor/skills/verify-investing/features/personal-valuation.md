# Personal valuation checks

The personal-valuation checker lets a user confirm that a saved model followed the default nine-step process and mandatory consistency tests.

## Sub-features

- `pv-demo` checks `examples/personal-valuation/demo-fcff.json`.
- `pv-report` writes pass/fail results for identity, tool version, sources, history, assumptions, modules, and the mandatory consistency tests.
- `pv-reverse` confirms the implied growth shift reprices to the demo market quote of 35.

## How to get to it (user POV)

- Read `.cursor/skills/personal-valuation/SKILL.md`.
- Run `python3 .cursor/skills/personal-valuation/scripts/check_valuation.py examples/personal-valuation/demo-fcff.json`.

## Driving it with control-investing

Preconditions:

- `doctor` exits 0.
- The demo record exists.

- **Run checker.** Run `python3 .cursor/skills/verify-investing/control-investing personal-valuation`. Exit code `0`. Stdout JSON has `"passed": true`.
- **Confirm proof.** Read `work/verify-evidence/<run-id>/personal-valuation.json`. `returncode` is `0` and stdout contains `"passed": true`.

## Gotchas

- A calculator JSON dump is not a completed personal valuation. The checker needs a full record.
- Demo prices and financials are fixtures, not live market data.
- Passing checks does not mean the user believes the growth assumptions.
