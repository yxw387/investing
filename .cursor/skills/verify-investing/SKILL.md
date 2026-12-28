---
name: verify-investing
description: Launch, drive, and prove the investing research repo. Use when verifying FCFF/FCFE calculators, unit tests, the 捡垃圾 dashboard, or when asked to show evidence that a change works.
---

# Verify investing

This skill is for the next agent. Drive the real repo, capture evidence, then clean up processes. Do not treat a confident explanation as proof.

Repository root is the directory that contains `README.md`, `outputs/`, and `value-cashflow-assets/`. The control CLI is `.cursor/skills/verify-investing/control-investing`.

Read [features/README.md](features/README.md) before driving a user-facing path. Use the matching feature file as the recipe.

## Launch

Offline valuation and tests need no server:

```bash
python3 .cursor/skills/verify-investing/control-investing doctor
```

Ready means `doctor` exits 0 and reports Python 3.10+, curl, both valuation scripts, and both example JSON files.

The dashboard is a generated file, `outputs/index.html`. It is gitignored. Build it only when cache or network is available:

```bash
export SEC_USER_AGENT='Research project contact@example.com'
python3 .cursor/skills/verify-investing/control-investing dashboard-build
```

If `work/prices.json`, `work/quality.json`, `work/history.json`, and `work/events.json` already exist, rebuild without downloading:

```bash
python3 .cursor/skills/verify-investing/control-investing dashboard-build --cached
```

Serve the generated page from `outputs/` on `127.0.0.1:8765`:

```bash
python3 .cursor/skills/verify-investing/control-investing serve
```

Ready means `serve` prints a URL and that URL returns HTTP 200.

Two live dashboard builds share `work/` and `outputs/`. Do not start a second build or a second server on the same checkout. Isolated copies of the repo are required for parallel dashboard runs. Offline valuation commands may run in parallel.

## Doctor

```bash
python3 .cursor/skills/verify-investing/control-investing doctor
python3 .cursor/skills/verify-investing/control-investing dashboard-status
```

Doctor is read-only. Re-run it after any surprising failure. If the dashboard server is wedged, `stop` or `cleanup`, then `serve` again.

## Drive

Use the control CLI. Do not invent one-off scrape scripts.

```bash
python3 .cursor/skills/verify-investing/control-investing test
python3 .cursor/skills/verify-investing/control-investing value-fcfe
python3 .cursor/skills/verify-investing/control-investing value-fcff
python3 .cursor/skills/verify-investing/control-investing personal-valuation
python3 .cursor/skills/verify-investing/control-investing dashboard-build --cached
python3 .cursor/skills/verify-investing/control-investing validate
python3 .cursor/skills/verify-investing/control-investing serve
python3 .cursor/skills/verify-investing/control-investing dump-dom
python3 .cursor/skills/verify-investing/control-investing screenshot
```

`--run-id` or `VERIFY_RUN_ID` names the evidence folder. Default examples live in `examples/fcfe.json` and `examples/fcff.json`.

## Evidence

Proof goes in `work/verify-evidence/<run-id>/`. Cleanup must not delete that directory.

- CLI proof is the command transcript: stdout, stderr, and exit code.
- FCFE example proof includes `value_per_share` equal to `10.0`.
- FCFF example proof includes a JSON payload with `scenario_results[0].equity_bridge.value_per_share`.
- Unit-test proof is the verbose unittest transcript ending in `OK`.
- Personal-valuation proof is checker JSON with `"passed": true` for `examples/personal-valuation/demo-fcff.json`.
- Dashboard proof is `outputs/index.html`, `validate` output with `errors 0`, a DOM dump containing `捡垃圾研究台`, and a screenshot of the served page.
- Exercise the user path. Do not treat imported helper calls as a substitute for the documented commands.

If a dashboard path cannot run, report `verified-unreachable` with the missing cache files, missing `SEC_USER_AGENT`, or network error. Do not mark it verified through the offline calculators.

## Cleanup

```bash
python3 .cursor/skills/verify-investing/control-investing cleanup
```

Stop only the server this skill started. Do not kill processes by name. Leave `work/verify-evidence/` in place. `work/捡垃圾.csv` may be rewritten by unit tests because `alpha.enrich` writes that file; that is expected and is not dashboard proof.

## Helpers

`control-investing` is the helper. Invoke it with `python3` as shown above. Run `python3 .cursor/skills/verify-investing/control-investing --help` for the command list.
