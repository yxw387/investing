# Investing verification map

This directory is the maintained source for verifying user-facing behavior in the investing research repo. Read this index before driving the app, then open the matching feature file.

## Baseline preconditions

- Work from the repository root.
- Use Python 3.10+.
- Run `python3 .cursor/skills/verify-investing/control-investing doctor` and require exit code 0.
- Put proof under `work/verify-evidence/<run-id>/`.
- Set `VERIFY_RUN_ID` or `--run-id` so concurrent notes do not overwrite each other.
- Never treat `work/捡垃圾.csv` from unit tests as a live dashboard export. The fixture symbols are `AAA`, `BBB`, and `TRAP`.

## Driving conventions

- Start every recipe from `doctor` unless the feature file says otherwise.
- Prefer the control CLI over ad-hoc scripts.
- Keep example JSON paths unchanged unless the task is to verify a new input file.
- Dashboard recipes require `outputs/index.html`. If it is missing, build it or report `verified-unreachable`.
- A live dashboard build needs network access and `SEC_USER_AGENT`.
- A cached rebuild needs `work/prices.json`, `work/quality.json`, `work/history.json`, and `work/events.json`.

## Proof and skip reporting

- Capture the command and the resulting artifact, not only a summary sentence.
- Calculator proof includes JSON with `value_per_share`.
- Dashboard proof includes the served page title `捡垃圾研究台` and a screenshot.
- Record the feature ID with every artifact folder.
- Report an unreachable path with the attempted command and the unmet precondition.
- Do not report a skipped dashboard path as verified through the offline calculators.

## Feature entry contract

Each feature file starts with an H1 title and one paragraph. It then uses exactly four H2 sections in this order: `Sub-features`, `How to get to it (user POV)`, `Driving it with control-investing`, and `Gotchas`.

## Features

- [FCFE example valuation](./fcfe-example.md) covers the README cashflow example that must price at 10 dollars per share.
- [FCFF example valuation](./fcff-example.md) covers the README operating-company calculator.
- [Unit tests](./unit-tests.md) covers reverse DCF, alpha ranking, and beta helpers.
- [Dashboard build](./dashboard-build.md) covers generating and validating the local research dashboard.
- [Dashboard browse](./dashboard-browse.md) covers opening the generated 捡垃圾研究台 page.
- [Personal valuation checks](./personal-valuation.md) covers the default nine-step valuation record and mandatory checks.
