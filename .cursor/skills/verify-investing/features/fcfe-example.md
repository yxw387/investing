# FCFE example valuation

The FCFE example lets a user run the README cashflow file and confirm the documented result of 10 dollars per share.

## Sub-features

- `fcfe-run` values `examples/fcfe.json` from the repository root.
- `fcfe-price` checks that the printed per-share value is 10.
- `fcfe-error` returns exit code 2 and `valuation error:` for a missing or invalid file.

## How to get to it (user POV)

- Read the README section `离线试算`.
- Run `python3 value-cashflow-assets/scripts/value_cashflows.py examples/fcfe.json`.

## Driving it with control-investing

Preconditions:

- `doctor` exits 0.
- `examples/fcfe.json` exists.

- **Run example.** Value the README file. Run `python3 .cursor/skills/verify-investing/control-investing value-fcfe`. Exit code `0`. Stdout JSON contains `"value_per_share": 10.0`.
- **Confirm proof.** Read `work/verify-evidence/<run-id>/fcfe-summary.json`. `value_per_share` is `10.0` or `10`.
- **Invalid input.** Run `python3 .cursor/skills/verify-investing/control-investing value-fcfe missing.json`. Exit code `2`. Stderr contains `valuation error:`.

## Gotchas

- The README states the expected price. A successful JSON dump with any other per-share value is a failure.
- `value_cashflows.py` discounts cashflows that are already built. Do not treat this command as a full company research write-up.
- Keep the example file unchanged unless the task is to verify a different input.
