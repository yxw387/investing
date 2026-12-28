# Dashboard build

Dashboard build lets a user generate the local 捡垃圾研究台 files from cached or freshly downloaded market data, then run the integrity checker.

## Sub-features

- `dash-live` downloads data and writes `outputs/index.html`.
- `dash-cached` rebuilds from `work/*.json` without moving quote dates forward.
- `dash-validate` runs `outputs/validate.py` on `outputs/screen.csv` and `work/combined.json`.
- `dash-status` reports whether cache files and the dashboard exist.

## How to get to it (user POV)

- Read the README section `生成本地 Dashboard`.
- Set `SEC_USER_AGENT`.
- Run `python3 outputs/run.py`, `python3 outputs/run.py --cached`, or `python3 outputs/run.py --retry-missing`.
- Limit markets with `--markets US` or `--markets CN,HK`.
- Run `python3 outputs/validate.py`.
- Open `outputs/index.html`.

## Driving it with control-investing

Preconditions:

- `doctor` exits 0.
- Live build: network works and `SEC_USER_AGENT` is set.
- Cached build: `dashboard-status` shows `complete: true`.

- **Check status.** Run `python3 .cursor/skills/verify-investing/control-investing dashboard-status`.
- **Build.** Run `python3 .cursor/skills/verify-investing/control-investing dashboard-build` or add `--cached`. Exit code `0`. `outputs/index.html` exists.
- **Validate.** Run `python3 .cursor/skills/verify-investing/control-investing validate`. Exit code `0`. Stdout contains `errors 0`.
- **Confirm proof.** Keep `dashboard-build.json`, `validate.json`, and `dashboard-status.json` in the evidence folder.

## Gotchas

- `--cached` fails if `work/prices.json` is missing. That is `verified-unreachable` until a live build succeeds.
- Yahoo, SEC, Finviz, TradingView, and Stock Analysis can rate-limit or change formats. A failed download is a real failure, not a reason to skip validation.
- Finviz may answer with HTTP 403 and a Cloudflare challenge page. In that case the live dashboard is `verified-unreachable` until a cache exists or the source is reachable again.
- `outputs/validate.py` defaults to `outputs/screen.csv`. After `run.py`, that file is the live export.
- Generated CSV, HTML, and `work/` caches are gitignored. Proof still belongs in `work/verify-evidence/`.
- Screening results are a research list, not a trade instruction. Verification checks that the pipeline ran and the export is internally consistent.
