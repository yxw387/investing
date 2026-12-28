# Deterministic FCFF Calculator

Run:

```bash
python3 value-cashflow-assets/scripts/value_fcff.py path/to/input.json
python3 value-cashflow-assets/scripts/value_fcff.py examples/fcff.json --reverse 35 --driver revenue_growth
```

The script uses only the Python standard library and prints JSON to standard output. Redirect it to a file when useful. Input percentages are decimals: use `0.10` for 10%, not `10`.

## Input Shape

```json
{
  "company": "Company name and ticker",
  "valuation_date": "YYYY-MM-DD",
  "currency": "USD",
  "units": "millions",
  "base": {
    "revenue": 10000,
    "cash": 1000,
    "cross_holdings": 0,
    "debt": 2000,
    "minority_interest": 0,
    "other_claims": 0,
    "option_value": 0,
    "shares": 500,
    "nol_carryforward": 0
  },
  "riskfree_rate": 0.04,
  "scenarios": [
    {
      "name": "Base",
      "forecast": {
        "revenue_growth": [0.08, 0.07, 0.06, 0.05, 0.04],
        "ebit_margin": [0.18, 0.19, 0.20, 0.20, 0.20],
        "tax_rate": 0.25,
        "sales_to_capital": 1.5,
        "minimum_reinvestment": [0, 0, 0, 0, 0],
        "cost_of_capital": [0.10, 0.095, 0.09, 0.0875, 0.085],
        "reinvestment_lag_years": 1
      },
      "terminal": {
        "growth": 0.03,
        "cost_of_capital": 0.085,
        "return_on_invested_capital": 0.085
      },
      "failure": {
        "probability": 0,
        "proceeds": 0
      }
    }
  ],
  "sources": [
    {
      "input": "LTM revenue",
      "url": "https://example.com/filing",
      "note": "Derived from FY plus current YTD less prior YTD"
    }
  ]
}
```

## Fields

Top level:

- `company`, `valuation_date`, `currency`, and `units` are required labels.
- `riskfree_rate` is required for the stable-growth diagnostic.
- `current_price` is optional, positive, and in the same currency and share/ADS basis as the calculated per-share value. It enables a value-to-price comparison, not a live quote lookup.
- `sources` are copied into the result as provenance, but their truth is not validated by the calculator.
- The root, scenario envelopes and numerical blocks reject unknown keys to catch misspellings. Put additional narrative metadata in `notes` or `sources`, not arbitrary root fields. `notes` is allowed in each object, including a recovery bridge. Use finite JSON numbers, not NaN, Infinity, booleans or numeric strings.

`base`:

- `revenue`: current normalized or LTM operating revenue.
- `cash`: excess cash and marketable securities to add.
- `cross_holdings`: fair value of unconsolidated investments and other non-operating assets to add.
- `debt`: gross interest-bearing and lease debt to subtract.
- `minority_interest`: market value of outside ownership in consolidated subsidiaries.
- `other_claims`: pensions, preferred stock, litigation, environmental claims, or similar deductions.
- `option_value`: value of employee options and equivalent dilution claims. Use actual shares when this is nonzero.
- `shares`: actual shares outstanding in the same unit scale as the financial statements.
- Every asset/claim amount is non-negative. Enter debt as `200`, not `-200`; the calculator subtracts it. Convert ADS ratios and monetary scales before input.
- `nol_carryforward`: tax loss carryforward entering year 1.

`forecast`:

- `revenue_growth` must be an array. Its length is the explicit forecast horizon.
- `ebit_margin`, `tax_rate`, `sales_to_capital`, and `cost_of_capital` may be a scalar or arrays matching the horizon.
- `minimum_reinvestment` is optional and may be a non-negative scalar or array matching the horizon. When present, explicit-period reinvestment is the greater of the sales-to-capital result and this floor. Use it only for unavoidable capacity, contractual, regulatory, or maintenance spending, and disclose the evidence. Do not add the same spending again in the equity bridge.
- `reinvestment_lag_years` may be `0` or `1`. Damodaran's general FCFF workbook defaults to `1`.
- Negative explicit revenue growth is allowed. It produces negative reinvestment, representing released capital.
- `capital_release_fraction` is optional, from 0 to 1. It scales only negative sales-to-capital reinvestment. Default 1 is the legacy recover-all assumption and generates a warning when used on decline. Use zero when specialized assets cannot be sold; model realistic recoveries separately when material.
- `nol_utilization_limit` is optional, scalar or array from 0 to 1, default 1. It caps the fraction of positive EBIT offset by NOL. For an 80% legal limit use 0.8, subject to jurisdiction-specific verification. The calculator does not handle expiry, jurisdictions, interest limits or ownership-change restrictions.

`terminal`:

- `growth`: perpetual nominal growth in the valuation currency.
- `cost_of_capital`: mature-company WACC.
- `return_on_invested_capital`: sustainable marginal ROIC. Set it equal to stable WACC when excess returns are expected to fade.
- WACC and ROIC must be positive, and perpetual growth must be below WACC and no higher than ROIC. The final EBIT margin must be positive and no higher than 100%. A loss-making terminal business needs a longer transition or a finite-life model, not a negative perpetuity.
- Negative growth uses zero terminal net reinvestment, with a runoff warning. Remaining NOL is not perpetuated; its value should be separately modeled when material.

`failure`:

- `probability`: cumulative probability of failure over the valuation horizon, from `0` to `1`.
- `proceeds`: total operating-asset proceeds in failure, in the same currency units as revenue. It is not a percentage or common-equity recovery.
- `proceeds_basis`: `present_value` or `future_value`. If future value, supply non-negative `year` and a `discount_rate` greater than -1. The script discounts proceeds before the equity bridge.
- `equity_bridge`: optional complete recovery-state object with all six fields `cash`, `cross_holdings`, `debt`, `minority_interest`, `other_claims`, `option_value`. Amounts must be present values. Explicit zero is different from an omitted field. Without this object, the going-concern bridge is reused and a warning is issued.
- Failure is a mutually exclusive alternative to the full conditional going-concern forecast. Do not already reduce that forecast by the same failure probability. For failure at intermediate times with staged spending, use explicit dated branches instead.
- Equity calculation: `(1-p)*max(going_concern + going_bridge,0) + p*max(recovery_PV + recovery_bridge,0)`. Output retains the pre-floor expected equity and each branch's raw equity for audit. This differs from the version 1.0 floor-after-averaging shortcut.

## Output

For each scenario the script returns:

- annual forecast rows and present values;
- going-concern and probability-adjusted operating value;
- terminal NOPAT, reinvestment rate, FCFF, value, and terminal-value share;
- full equity bridge, raw equity value, common equity value, and value per share;
- a 5-by-5 terminal WACC versus growth sensitivity table;
- diagnostics for invalid or fragile assumptions.

The calculator does not research inputs or judge whether assumptions are plausible. That remains the AI's job. A clean JSON result is not evidence that the valuation is economically sound.

Sensitivity changes terminal WACC/growth while holding the explicit WACC path
fixed, and fully recomputes final-year lagged reinvestment. When terminal ROIC is
omitted, its default follows each tested WACC; when explicitly provided it stays
fixed. Invalid cells are null, not zero or a plausible-looking price. The web
workbench's grid also changes the explicit WACC fade and therefore is a different
sensitivity experiment. Do not compare these grids as if they held the same inputs fixed.
