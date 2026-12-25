# Damodaran Valuation Model Reference

This reference follows Aswath Damodaran's cashflow, growth, terminal-value, and equity-bridge framework. The deterministic script implements the FCFF path below; the other models are selection and audit guidance.

## Authoritative Sources

- Financial definitions and FCFF: https://pages.stern.nyu.edu/~adamodar/New_Home_Page/definitions.html
- Fundamental growth and reinvestment: https://pages.stern.nyu.edu/~adamodar/New_Home_Page/valquestions/growth.htm
- Stable growth and excess returns: https://pages.stern.nyu.edu/~adamodar/New_Home_Page/valquestions/termvalueexreturns.htm
- Terminal-value approaches: https://pages.stern.nyu.edu/~adamodar/New_Home_Page/valquestions/termvalapproaches.htm
- Equity bridge and value per share: https://pages.stern.nyu.edu/~adamodar/New_Home_Page/littlebook/valuepershare.htm
- Official valuation spreadsheets: https://pages.stern.nyu.edu/~adamodar/New_Home_Page/eqspread.htm
- General FCFF workbook: https://pages.stern.nyu.edu/~adamodar/pc/fcffsimpleginzu.xlsx

## FCFF

Use operating income before interest because FCFF belongs to debt and equity claimholders.

```text
Revenue_t = Revenue_(t-1) * (1 + growth_t)
EBIT_t = Revenue_t * operating margin_t

If EBIT_t <= 0:
    Taxes_t = 0
    NOPAT_t = EBIT_t
    NOL_t = NOL_(t-1) - EBIT_t
Else:
    Taxable EBIT_t = max(0, EBIT_t - NOL_(t-1))
    Taxes_t = Taxable EBIT_t * tax rate_t
    NOPAT_t = EBIT_t - Taxes_t
    NOL_t = max(0, NOL_(t-1) - EBIT_t)

Reinvestment_t = change in revenue supporting future growth / sales-to-capital_t
FCFF_t = NOPAT_t - Reinvestment_t
PV(FCFF_t) = FCFF_t / cumulative discount factor_t
```

Damodaran's general FCFF workbook defaults to a one-year lag between reinvestment and growth. With that convention:

```text
Reinvestment_t = (Revenue_(t+1) - Revenue_t) / sales-to-capital_t
```

With no lag, use `(Revenue_t - Revenue_(t-1)) / sales-to-capital_t`. State the convention. Do not silently switch between them.

For shrinking revenue, reinvestment can be negative because capital is released. Do not automatically floor explicit-period reinvestment at zero unless there is a business reason that assets cannot be recovered.

When a company has disclosed unavoidable capacity, contractual, regulatory, or maintenance spending, a scenario-specific reinvestment floor may override the sales-to-capital result. Treat the floor as a minimum, not an additive second deduction, and reconcile it to the disclosed spending plan so growth capex is not counted twice.

## Cost Of Capital

```text
Cost of equity = riskfree rate + levered beta * equity risk premium
Pre-tax cost of debt = riskfree rate + company default spread
After-tax cost of debt = pre-tax cost of debt * (1 - marginal tax rate)
WACC = cost of equity * E/(D+E) + after-tax cost of debt * D/(D+E)
```

Use market-value weights and include lease debt. Add country risk according to operating exposure when material. Fade beta, debt ratio, default spread, and WACC toward mature-company levels rather than holding a distressed or high-growth WACC forever.

## Stable Phase

Growth must be linked to reinvestment quality:

```text
Stable reinvestment rate = stable growth / stable ROIC
Terminal NOPAT_(n+1) = EBIT_(n+1) * (1 - marginal tax rate)
Terminal FCFF_(n+1) = Terminal NOPAT_(n+1) * (1 - stable growth / stable ROIC)
Terminal value_n = Terminal FCFF_(n+1) / (stable WACC - stable growth)
```

Damodaran's conservative default is `stable ROIC = stable WACC`, which assumes competitive advantages fade. Override this only with an explicit moat argument. Stable growth should be no greater than the long-run riskfree rate in the valuation currency and must be below stable WACC.

If stable growth is zero or negative, do not create a positive perpetual reinvestment rate mechanically. Model maintenance reinvestment in the normalized margin or use an explicit liquidation/decline model when appropriate.

## Failure And Distress

For material failure risk:

```text
Adjusted operating value = going-concern operating value * (1 - probability of failure)
                         + failure proceeds * probability of failure
```

Failure proceeds may be estimated as a percentage of current book capital or of undistressed operating value. State the basis and keep proceeds in the same units as the valuation. This is separate from ordinary operating risk already reflected in expected cashflows and WACC.

## Enterprise-To-Common-Equity Bridge

```text
Operating asset value
+ cash and marketable securities, after any justified haircut
+ market value of unconsolidated cross-holdings and other non-operating assets
- market value of debt, including lease debt
- market value of minority interests in consolidated subsidiaries
- underfunded pensions, litigation, preferred stock, and other claims
= equity value before employee options
- value of outstanding employee options or equivalent dilution claim
= raw common equity value

Common equity value in each outcome = max(0, raw common equity value in that outcome)
Value per share = common equity value / actual shares outstanding
```

Use either actual shares plus an option-value deduction, or a clearly justified diluted-share shortcut. Do not subtract option value and also use a fully diluted share count for the same grants.

For a probability tree, apply the bridge and floor separately within each
mutually exclusive outcome, then probability-weight common equity. Recovery
proceeds and claim values must share a valuation date. The enterprise failure
formula above is not a substitute for this claim-level step. A floor is also not
a substitute for an option-pricing model or a credible financing plan.

For unconsolidated holdings, add only the investor's share of value. For consolidated subsidiaries, either deconsolidate and value the stake separately or subtract the market value of minority interest. Do not count the subsidiary twice.

## FCFE

```text
FCFE_t = net income_t
       - (capital expenditure_t - depreciation_t)
       - change in non-cash working capital_t
       + debt issued_t
       - debt repaid_t

Cost of equity = riskfree rate + beta * equity risk premium
Equity value = PV(explicit FCFE) + PV(terminal equity value)
```

In stable growth:

```text
Equity reinvestment rate = stable growth / stable non-cash ROE
Stable FCFE_(n+1) = net income_(n+1) * (1 - stable growth / stable ROE)
Terminal equity value_n = Stable FCFE_(n+1) / (stable cost of equity - stable growth)
```

Use FCFE only when leverage and net debt cashflows can be forecast consistently. If leverage changes unpredictably, FCFF is usually cleaner.

## DDM And Retained Cash

DDM is an equity model, discounted at cost of equity. When dividends are below FCFE, reconcile the retained amount:

```text
Cash buildup_t = cash buildup_(t-1) * (1 + return on retained cash)
               + FCFE_t
               - dividends_t

DDM value = PV(explicit dividends)
          + PV(terminal dividend value)
          + PV(cash buildup at the end of the explicit period)
```

FCFE and DDM agree only when dividend policy, cash returns, and terminal treatment are economically consistent. In the simple retained-cash reconciliation, exact arithmetic equality occurs if dividends equal FCFE or retained cash compounds at the same discount rate. Otherwise the gap reflects the assumed retention return and payout timing. Cash returns should be after tax. Negative cash buildup requires explicit financing, not fictional negative deposits. Explain the gap instead of averaging the two values.

## Diagnostics

Reject or warn on:

- stable growth greater than or equal to the stable discount rate;
- stable growth above the currency riskfree rate without a finite-life or special justification;
- stable reinvestment above 100% without explaining external funding or persistent negative FCFF;
- terminal value above 85% of total operating value;
- stable ROIC far above WACC with no durable competitive-advantage evidence;
- taxes applied to losses before NOLs can be used;
- negative or zero shares, mixed currencies, mixed units, `NaN`, or infinity;
- cash, investments, minority interests, options, leases, or stock compensation counted twice;
- current price compared with a valuation using a stale share count or balance sheet without disclosure.
