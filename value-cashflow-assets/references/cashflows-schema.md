# Explicit Cashflows, Finite Assets and Decision Trees

Use `python3 value-cashflow-assets/scripts/value_cashflows.py input.json`. Python 3.10+ standard library
only; keep `value_fcff.py` in the same scripts directory for shared validation.
Use this for finite-life projects, drug pipelines, explicit FCFE and dividends.
The user/AI must build the cashflows before discounting. For banks, forecast
regulatory capital and distributable earnings first; do not subtract deposits as
corporate debt. For SOTP, sum attributable values once, then bridge at the parent.

Required root fields: `company`, `valuation_date` (YYYY-MM-DD), `currency`,
`units`, `cashflow_basis` (`fcff`, `fcfe`, `dividends`), positive `shares`,
and nonempty `scenarios`. `sources` is returned without endorsing its contents.
Unknown root or model-block fields are rejected. Use `notes` for explanations
and `sources` for provenance; arbitrary root metadata is not accepted. This
engine does not accept `current_price`; compare its result to a separately
verified quote in the same currency/share basis after calculating.
Money and shares must use the same scale. Use 100 million dollars and 10 million
shares as `100` and `10`, yielding $10/share, not 100 and 10,000,000.

Each scenario has `name` and `branches`. Scenarios are alternative operating
assumptions; do not mechanically average their values. Branches within a scenario
are mutually exclusive exhaustive outcomes whose `probability` sums to exactly 1
within numerical tolerance. These are joint probabilities, not a list of marginal
per-drug success rates. For a single deterministic forecast use one branch with 1.

Each branch contains:

- `name`, `probability` from 0 to 1;
- `wacc` for FCFF, or `cost_of_equity` for FCFE/dividends, as a decimal;
- `cashflows`: ordered objects with `time` (years after valuation, fractional
  values allowed, zero allowed) and `amount` (signed attributable free cashflow),
  optional `source` and `notes`; combine coincident flows into one row;
- `terminal`: omit or null for finite life. For a perpetuity, specify positive
  `next_cashflow`, `growth`, `discount_rate`, and `reinvestment_explanation`.
  This next cashflow is one year after the final explicit time, already net of
  growth reinvestment or regulatory capital. Terminal value is at the last
  explicit time; perpetual discount rate must be positive and greater than growth;
- `equity_bridge`: nonnegative assets/claims (`cash`, `cross_holdings`, `debt`,
  `minority_interest`, `other_claims`, `option_value`), all present values;
- `adjustment_explanation` is required if an equity cashflow model also adds cash,
  holdings or subtracts debt/minority interest. Such adjustments can double count
  items already in net income, distributions or debt cashflows.

The calculator uses one explicit discount rate per branch. For changing annual
discount rates, discount outside this engine and independently audit, or extend
it with tests; do not sneak in already-discounted cashflows and discount twice.

For every branch it computes annual PV, terminal PV, the raw common-equity
residual and a limited-liability floor. It then weights those equity outcomes.
An investor contribution is a negative FCFE cashflow, not a negative dividend.
An ownership dilution or new investor claim must be built into cashflows/claims;
the simple payoff floor does not establish solvency or value financing options.

## Required Biotech Build-Up

1. Specify eligible treated patients and net price per course/year. Do not use all
   prevalent patients as annual new courses; separate one-time and recurring use.
2. Build launch timing, adoption, competition, capacity, peak and decline by drug
   and indication. Identify overlap to avoid double-counting the same patients.
3. Separate technical/regulatory probability from commercial adoption. A positive
   trial is not approval and approval is not peak sales. Label judgmental inputs.
4. Apply contract economics: a royalty is on the stated sales base, while a
   profit split comes after specified costs. Do not count the partner's revenue
   as the company's own free cashflow.
5. Deduct manufacturing, selling, medical support, maintenance R&D, tax, capex,
   working capital, development and corporate costs once. State whether costs
   stop on failure, continue contractually, or are incurred only after success.
6. Model drug life and competitive erosion. Patent expiry, regulatory exclusivity
   and actual biosimilar/generic entry are different dates. Finite truncation is
   a valuation assumption, not proof all later economic value vanishes.
7. Build cash taxes within each branch. Probabilities cannot be applied to
   average EBIT first when losses and tax shields are nonlinear. Document NOL
   limits, jurisdictions and any simplification. No automatic refunds on losses.
8. Reconcile joint outcomes and shared costs. A common platform factor can
   correlate approvals, sales, costs and funding. Independence is an explicit
   approximation and requires downside sensitivity when material.
9. Check minimum dated cash, debt maturities and financing terms in each relevant
   downside branch. Positive expected cash does not establish solvency.

Do not impose a universal 2036, 2040 or 2050 end date, a generic 50% approval
chance, a default 65% drug margin or a fixed stock-compensation deduction.
Those were company-scenario assumptions, not valuation laws. A peak-sales
multiple may be a comparables cross-check but must not be called annual rNPV.
