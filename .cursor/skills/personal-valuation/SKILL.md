---
name: personal-valuation
description: Run the user's nine-step valuation process, mandatory checks, and company-type research modules. Use for any company valuation, reverse valuation, model save, or when asked to value a stock with this repo's method.
---

# Personal valuation

Resolve this SKILL.md through symlinks first. From its real containing directory go up 3 level(s) to the investing repository. Run the documented commands relative to that root, even when invoked elsewhere. Resolve caller inputs against the original working directory first. Check Python 3.10+, the named scripts and requested inputs before running. If missing, report the dependency and restore the checkout or rerun its skills installer. Never substitute a different project or write outside the requested scope.

This is the default valuation method for this repository. Follow the nine steps in order. Do not skip a step because a number already looks plausible.

The remaining human job is judging whether key assumptions are credible. Compute the effect of a growth change. Do not decide that the growth can last.

Read [references/workflow.md](references/workflow.md) before starting a company. Read [references/company-modules.md](references/company-modules.md) to choose modules. Save records in the shape documented in [references/record-schema.md](references/record-schema.md).

## Tools

Load a named calculator and check the version before using its output.

| Tool | Version | Use |
| --- | --- | --- |
| `value-cashflow-assets/scripts/value_fcff.py` | `2.0.0` | Ordinary operating companies, including cyclicals after normalization |
| `value-cashflow-assets/scripts/value_cashflows.py` | `2.0.0` | Explicit FCFE, dividends, finite projects, biotech decision trees |

```bash
python3 .cursor/skills/personal-valuation/scripts/check_valuation.py examples/personal-valuation/demo-fcff.json
```

The checker reruns the calculator, independently recomputes key results, and writes a pass/fail report. Exit code `0` means every required check passed.

## Nine steps

| Step | Automatic work | Acceptance |
| --- | --- | --- |
| 1 | Confirm company and valuation date | Ticker, market, and currency are correct |
| 2 | Load the specified valuation tool | Tool name and version match |
| 3 | Collect filings and announcements | Sources and reporting periods are complete |
| 4 | Rebuild historical financials | Accounting relationships check out |
| 5 | Build forecast assumptions | Facts, guidance, and assumptions stay separate |
| 6 | Calculate value | Key results are independently recomputed |
| 7 | Reverse valuation | Market price matches the implied conditions |
| 8 | Compare with the previous valuation | Change sources are explained |
| 9 | Save the model | The run is reproducible and traceable |

If a live company has no previous saved model, step 8 records `no_previous_model` instead of inventing a comparison.

## Mandatory checks

The checker must test:

- FCFF consistency
- WACC versus terminal growth
- Gordon growth applicability
- Net cash and debt double counting
- Share-dilution double counting
- Lease-liability double counting
- SBC versus dilution treatment
- Fiscal year versus calendar year
- Discount timing updated to the valuation date
- Bear / Base / Bull internal consistency
- Reverse valuation reproduces the market price
- Same model and inputs reproduce the same result

## Company modules

Select modules from company type before forecasting.

- Operating company: FCFF, reverse DCF, Bear/Base/Bull
- Cyclical: normalized earnings, down-cycle stress, then FCFF
- Biotech or pre-revenue pipeline, including Moderna: clinical pipeline, decision tree, funding runway
- Bank or insurer: excess return or FCFE, regulatory capital; do not use a standard enterprise bridge
- Holding company: sum of the parts
- Finite project: explicit dated cashflows

## Save path

Write completed models to `valuations/<ticker>/<valuation_date>/record.json` plus the checker report. Keep the input, tool version, sources, and output together.

## Human judgment

After the checks, list the three to five assumptions that drive most of the range. For each one, state the evidence for and against. Ask the user whether they believe the assumption. Do not convert that judgment into a trade instruction.

For research acceptance, also run the [valuation profile](../../../research/validation/README.md) and independent research-review. Keep this checker and every mandatory failure intact. A separate reverse solution cannot waive an unsuccessful required check.

Save each revision under a new dated path. Follow [valuation-watchlist](../valuation-watchlist/SKILL.md) after saving, including failed checks. A price-only reverse calculation does not replace full revaluation.
