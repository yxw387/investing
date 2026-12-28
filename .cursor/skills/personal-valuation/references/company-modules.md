# Company-type research modules

Choose the company type before building a forecast. Add every required module to the valuation record.

| Company type | Required modules | Calculator |
| --- | --- | --- |
| `operating` | `fcff`, `reverse-dcf`, `scenarios` | `value_fcff.py` |
| `cyclical` | `normalized-earnings`, `downcycle-stress`, `fcff` | `value_fcff.py` after through-cycle normalization |
| `biotech` | `clinical-pipeline`, `decision-tree`, `funding-runway` | `value_cashflows.py` |
| `bank` | `excess-return-or-fcfe`, `regulatory-capital` | `value_cashflows.py` |
| `insurer` | `excess-return-or-fcfe`, `regulatory-capital` | `value_cashflows.py` |
| `holding` | `sum-of-parts` | Value parts separately, then bridge once |
| `finite` | `explicit-cashflows` | `value_cashflows.py` |

## Biotech

Moderna and other pipeline companies need clinical-stage probabilities, remaining development cost, launch timing, partner economics, and finite product life. Do not replace that tree with smooth revenue growth. A peak-sales multiple is a cross-check, not rNPV.

## Cyclicals

Normalize revenue, margin, and working capital across a cycle. Include at least one explicit down-cycle or supply-glut case. Do not capitalize a peak spot price forever.

## Banks and insurers

Debt and deposits are operating items. Forecast distributable equity cashflow or excess return and regulatory capital. Do not subtract deposits as corporate debt in a standard FCFF bridge.

## Operating companies

Use FCFF when leverage may change. Discount at WACC, then bridge to common equity. Keep Bear, Base, and Bull as coherent business states, not plus or minus 20 percent.
