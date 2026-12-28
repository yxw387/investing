# FCFF example valuation

The FCFF example lets a user run the README operating-company file and inspect a deterministic Damodaran-style valuation.

## Sub-features

- `fcff-run` values `examples/fcff.json` from the repository root.
- `fcff-json` returns model metadata and scenario results.
- `fcff-error` returns exit code 2 and `valuation error:` for a missing or invalid file.

## How to get to it (user POV)

- Read the README section `离线试算`.
- Run `python3 value-cashflow-assets/scripts/value_fcff.py examples/fcff.json`.

## Driving it with control-investing

Preconditions:

- `doctor` exits 0.
- `examples/fcff.json` exists.

- **Run example.** Value the README file. Run `python3 .cursor/skills/verify-investing/control-investing value-fcff`. Exit code `0`. Stdout JSON `model` is `Damodaran-style FCFF` and `scenario_results[0].equity_bridge.value_per_share` is a finite number.
- **Confirm proof.** Read `work/verify-evidence/<run-id>/fcff-summary.json`. It records `company`, `model`, and `value_per_share`.
- **Invalid input.** Run `python3 .cursor/skills/verify-investing/control-investing value-fcff missing.json`. Exit code `2`. Stderr contains `valuation error:`.

## Gotchas

- The control CLI passes `--compact`. Direct README usage without `--compact` prints indented JSON; both are valid user paths.
- A printed number is not enough if diagnostics in the full JSON show a broken bridge or impossible discount rate. Read the scenario result when the task is a real valuation, not only this example.
- Keep the example file unchanged unless the task is to verify a different input.
