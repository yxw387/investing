# Unit tests

Unit tests let a user confirm reverse DCF, alpha ranking, beta helpers, screener hardening, and valuation CLI commands without downloading market data.

## Sub-features

- `tests-run` executes `tests/test_alpha.py`, `tests/test_personal_valuation.py`, `tests/test_screener.py`, and `tests/test_valuation_cli.py`.
- `tests-reverse-dcf` checks implied growth recovery and stable-growth caps.
- `tests-alpha` checks that a cheap quality fixture ranks first and a cycle trap stays out of 捡垃圾.
- `tests-beta` checks industry beta mapping and relevering.
- `tests-screener` checks StockAnalysis retry, watchlist routing, insurance field fallbacks, bank reporting-currency `ke`, classify, and validate.
- `tests-cli` checks `value_fcff.py --reverse` and the FCFE example.

## How to get to it (user POV)

- Read the README section `离线试算`.
- Run `python3 -m unittest discover -s tests -v`.

## Driving it with control-investing

Preconditions:

- `doctor` exits 0.

- **Run tests.** Run `python3 .cursor/skills/verify-investing/control-investing test`. Exit code `0`. Stdout contains `OK`. The suite includes reverse DCF, alpha, beta, personal-valuation, screener hardening, and valuation CLI checks.
- **Confirm proof.** Read `work/verify-evidence/<run-id>/unit-tests.json`. `returncode` is `0` and stdout contains `OK`.

## Gotchas

- `alpha.enrich` writes `work/捡垃圾.csv` with fixture symbols such as `AAA`. That file is not a live market export.
- Passing tests do not prove the dashboard downloaded current prices.
- If the test count changes, update this file after confirming the new tests still prove the same user-facing calculations.

Research Validator v0.4 adds profile, ledger, independent review, repair, replay and public submission tests. Confirm the count against the current suite. Run python3 -m research.validation.replay for labelled cases and the separate historical audit. Test success does not grant report approval.
