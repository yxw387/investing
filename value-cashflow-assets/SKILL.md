---
name: value-cashflow-assets
description: Research, model, audit, and explain intrinsic valuations for companies, projects, securities, and cash-flowing assets using Damodaran-style FCFF, FCFE, DDM, excess-return, or sum-of-the-parts methods. Use for company valuation, reverse DCF, scenario analysis, terminal value, equity bridges, and valuation-tool audits.
---

# Value Cashflow Assets

Resolve this SKILL.md through symlinks first. From its real containing directory go up 1 level(s) to the investing repository. Run the documented commands relative to that root, even when invoked elsewhere. Resolve caller inputs against the original working directory first. Check Python 3.10+, the named scripts and requested inputs before running. If missing, report the dependency and restore the checkout or rerun its skills installer. Never substitute a different project or write outside the requested scope.

Produce an auditable valuation in which the story, operating assumptions, cashflows, discount rates, terminal economics, and claim-level value all reconcile.

Version 2.0.0, audited 2026-09-12. This is an original implementation informed by
Damodaran's public framework, not an official Damodaran product or a guarantee of
forecast accuracy. Treat old company examples as historical, not verified defaults.

## Start Here

For a real company, read [references/research-and-normalization.md](references/research-and-normalization.md), then [references/valuation-models.md](references/valuation-models.md). For the deterministic FCFF calculator, read [references/input-schema.md](references/input-schema.md).

1. Set a valuation date, reporting currency, unit scale, and security or claim being valued.
2. Gather current filings and market inputs. Label every number as reported, derived, normalized, or assumed.
3. Select the model before forecasting. Do not force every asset into FCFF.
4. Write a business narrative that maps explicitly to revenue growth, margins, reinvestment, risk, and failure.
5. Build bear, base, and bull scenarios plus a market-implied case when a current price is available.
6. Run the deterministic calculator for ordinary non-financial companies:

```bash
python3 value-cashflow-assets/scripts/value_fcff.py examples/fcff.json
```

7. Investigate every diagnostic warning. Do not publish a valuation that merely produces a number.
8. Present the result as a range, explain the key drivers, and cite the source of every material historical input.

For a portable handoff or a new receiving AI, read
[references/ai-handoff.md](references/ai-handoff.md). It defines capability checks,
research evidence, model routing and the output contract. For finite assets,
biotech decision trees, explicit FCFE or dividends, use
[references/cashflows-schema.md](references/cashflows-schema.md) and
`python3 value-cashflow-assets/scripts/value_cashflows.py examples/fcfe.json`.
That calculator discounts already-built cashflows; it does not invent sales,
clinical probabilities, taxes, product margins or funding assumptions.

## Model Choice

- Use FCFF for operating businesses when leverage may change or when valuing enterprise operations. Discount FCFF at WACC, then bridge to common equity.
- Use FCFE for equity after debt cashflows when leverage is forecastable. Discount FCFE at cost of equity.
- Use DDM only when dividends are a reasonable proxy for distributable equity cashflow. Reconcile retained FCFE and cash buildup.
- Use an excess-return or FCFE model for banks and insurers. Debt and cash are operating inputs for financial firms, so a standard enterprise bridge is usually misleading.
- Use project cashflow valuation for finite-life assets. Match discount rate and terminal or salvage value to the project's risk and life.
- Use sum-of-the-parts for holding companies or materially different businesses. Value each operation and non-operating holding once, then reconcile claims.
- Use decision trees, risk-adjusted NPV, or option models for pre-revenue biotech, natural-resource rights, and other contingent assets. Do not disguise binary outcomes as smooth revenue growth.

## Non-Negotiable Checks

- Never mix FCFF with cost of equity or FCFE/dividends with WACC.
- Keep nominal cashflows with nominal discount rates in the same currency. Stable growth should not exceed the currency's long-run riskfree rate and must remain below the stable discount rate.
- Growth must be earned. In stable growth, use `reinvestment rate = g / stable ROIC` for FCFF or `equity reinvestment rate = g / stable ROE` for FCFE.
- Do not recognize an immediate tax benefit on operating losses. Track net operating losses and use the marginal tax rate once they are exhausted.
- Treat R&D, leases, stock compensation, acquisitions, one-time items, cross-holdings, minority interests, pensions, and options consistently. Avoid double counting dilution or non-operating assets.
- Probability-weight a going-concern value and failure proceeds when failure is material. Do not just add a risk premium to WACC and call it distress modeling.
- Show raw equity value before the limited-liability floor. Common equity value per share cannot be below zero.
- Report terminal value as a percentage of operating value. Above 85% requires an explicit warning and stronger sensitivity testing.
- In a decision tree, apply the asset-to-equity bridge and limited-liability floor in each outcome before averaging common equity. Do not floor expected enterprise value once and call it expected equity.
- Label recovery proceeds as present value or discount dated proceeds. Cash retained in failure is not necessarily today's cash; use a separate recovery-state bridge.
- A peak-sales multiple is a heuristic comparable valuation, not rNPV. Clinical success is distinct from commercial adoption; count taxes, partner economics, development costs, reinvestment and finite product life explicitly.
- Do not combine all bull assumptions just to match price, or assign exact approval probabilities without evidence and sensitivity. Use a market-implied case as a diagnostic, not proof that the market is irrational.

## Scenario Discipline

Each scenario must be a coherent business state, not a fixed percentage added to or subtracted from the base case.

- Bear: identify the specific broken link, such as demand, pricing, market share, capacity, regulation, funding, or execution.
- Base: use the most probable operating path without treating management guidance as fact.
- Bull: identify the evidence required for upside and the reinvestment needed to achieve it.
- Market-implied: solve for one or two operating assumptions that reproduce the current enterprise or equity value. State what the market must believe; do not label the current price irrational by default.

For cyclical companies, include at least one explicit down-cycle or supply-glut case. For capital-intensive growth companies, test funding needs and dilution before positive free cashflow.

## Required Output

State:

- valuation date, price date, currency, units, model, and claim valued;
- source-backed LTM or normalized base numbers;
- bear, base, bull, and market-implied values where possible;
- annual revenue, margin, NOPAT, reinvestment, FCFF or FCFE, discount factor, and present value;
- terminal growth, stable return, stable reinvestment, terminal discount rate, and terminal-value share;
- the full enterprise-to-common-equity bridge;
- discount-rate versus terminal-growth sensitivity;
- the three to five assumptions that explain most of the range;
- catalysts or observable milestones that would confirm or reject the thesis;
- limitations and any unresolved data gaps.

Do not average incompatible methods mechanically. If two methods disagree, explain the cashflow, leverage, terminal, or non-operating-asset assumption causing the gap.

## Artifact Verification

- Recompute at least one scenario independently.
- Check units, signs, share basis, balance-sheet date, and market-price date.
- Scan for `NaN`, infinity, negative shares, invalid terminal spreads, and accidental tax benefits.
- Preserve the raw source and a source ledger.
- For web tools, run a syntax check and verify representative rendered cases.
- For spreadsheets, inspect formulas and scan for formula errors without overwriting the source workbook.

Run the portable test suite with `python3 -m unittest discover -s tests -v`.
Tests prove arithmetic and defined behavior, not the truth of company forecasts.

This is an assumptions engine, not an investment recommendation. Separate intrinsic value, market-implied expectations, and position sizing or trading conclusions.
