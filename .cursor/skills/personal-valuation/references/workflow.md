# Nine-step valuation workflow

Work from the repository root. Use one valuation record per company and date.

## 1. Confirm company and valuation date

Resolve ticker, exchange or market, share class or ADS ratio, reporting currency, and valuation date. Reject a perpetual quote or pre-IPO instrument if the claim is an ordinary share.

Acceptance: `identity.ticker`, `identity.market`, `identity.currency`, and `identity.valuation_date` match `model_input`.

## 2. Load the specified valuation tool

Choose the calculator from company type. Record `tool.name` and `tool.version`. Run the script; do not retype its arithmetic by hand as the official result.

Acceptance: output `model` and `model_version` match the loaded tool.

## 3. Collect filings and announcements

Prefer regulator filings, then company reports, then IR materials. Each material input needs value, period, publication date, URL, and whether it is reported, derived, normalized, or assumed.

Acceptance: sources cover revenue or the equivalent operating anchor, cash or claims, share count, and the latest reporting period.

## 4. Rebuild historical financials

Build LTM when an interim report exists: latest FY + current YTD - prior-year comparable YTD. Keep fiscal labels distinct from calendar labels. Check revenue, EBIT, tax, cash, debt, and shares for period and unit consistency.

Acceptance: history identities hold, and fiscal versus calendar labels are not mixed.

## 5. Build forecast assumptions

Write facts, guidance, and assumptions as three lists. A guidance number is not a fact. A forecast number is not guidance.

Acceptance: the three lists exist, and no item is copied into more than one list without a note.

## 6. Calculate value

Run the calculator. Independently recompute FCFF or discounted cashflow, the equity bridge, and value per share for at least the base scenario.

Acceptance: independent recomputation matches the calculator within tolerance.

## 7. Reverse valuation

If a market price is available, solve for one or two operating conditions that reproduce that price while holding the rest fixed. State what the market must believe. Do not call the price irrational by default.

Acceptance: the implied case reprices to the market quote within tolerance.

## 8. Compare with the previous valuation

Load the last saved record for the same ticker. Attribute the value change to updated financials, assumptions, discount rate, share count, bridge items, or price date.

Acceptance: either a previous model is compared, or the record states that none exists.

## 9. Save the model

Save the record, calculator output, and check report together. Rerun the same inputs and confirm the same result.

Acceptance: a second run matches the saved value per share.
