# Research And Normalization

Use this workflow before creating assumptions. A precise DCF built on mismatched accounting periods is still wrong.

## Source Priority

1. Securities-regulator filings, annual reports, interim reports, prospectuses, and debt filings.
2. Company investor-relations releases and audited financial statements.
3. Earnings-call transcripts and investor presentations for guidance and operating detail.
4. Central banks, sovereign debt sources, and Damodaran datasets for riskfree rates, equity risk premiums, country risk, betas, margins, and sales-to-capital benchmarks.
5. Reputable market-data services for current price, market capitalization, yields, and FX.
6. News or secondary research only for context, never as the sole source for a material financial input when a primary source exists.

Record the document date, fiscal period, publication date, URL, units, and whether each input is reported or derived. If current information is unavailable, disclose the cutoff instead of filling the gap from memory.

Damodaran data hub: https://pages.stern.nyu.edu/~adamodar/New_Home_Page/data.html

## Build A Consistent Base Period

- Prefer LTM when a recent interim report exists: `latest FY + current YTD - prior-year comparable YTD`.
- Use revenue and operating income from the same consolidation scope and period.
- Use balance-sheet items from the latest reporting date, adjusted for material post-period financing, acquisitions, buybacks, or dividends.
- Use the latest actual basic share count when subtracting option value. Use diluted shares only when the model deliberately uses the dilution shortcut.
- Match ADS or depositary-receipt ratios before calculating value per traded security.
- Convert all values at one disclosed FX rate or model each currency separately. Do not translate only the share price.

## Normalize Operating Earnings

Start from reported EBIT or operating profit, then explain each adjustment.

- Remove genuinely non-recurring restructuring, litigation, impairment, disposal, and acquisition-accounting effects only when they are not expected to recur.
- Keep recurring stock compensation as an operating expense. If future grants create dilution, model the claim consistently and do not add the same expense back without a dilution cost.
- Capitalize R&D when it materially improves comparability between current expense and long-lived benefits. Add current R&D back to EBIT, subtract amortization of the research asset, add the unamortized research asset to invested capital, and treat current R&D as reinvestment.
- Treat operating leases as debt when material. Add the imputed lease interest component back to operating income and include lease debt in the equity bridge and WACC weights.
- For acquisitions, distinguish maintenance acquisitions from growth acquisitions. A serial acquirer's acquisition spending is reinvestment, not a free optional extra.
- For commodity and memory-cycle businesses, normalize revenue, margin, and working-capital release across a cycle. Do not capitalize a peak spot price forever.

Damodaran's R&D and lease treatment: https://pages.stern.nyu.edu/~adamodar/New_Home_Page/valquestions/opler%26d.htm

Analytical R&D capitalization does not by itself change actual cash taxes. If
reported EBIT is 100, currently deductible R&D is 30, research amortization is
10, and tax is 25%, adjusted EBIT is 120 but actual tax is still 25. Adjusted
NOPAT is 95; subtract net research investment of 20 to recover the original FCFF
of 75. Multiplying adjusted EBIT by 75% instead would incorrectly produce 70.
Verify the applicable tax law rather than assuming immediate deductibility.
Include research amortization in net reinvestment consistently, and never add
the accounting research asset to enterprise value as a second independent asset.
When these adjustments matter, construct cash taxes and reinvestment explicitly
and use `value_cashflows.py`; the simple sales-to-capital engine does not perform
this tax reclassification automatically.

Source: https://pages.stern.nyu.edu/~adamodar/New_Home_Page/valquestions/R%26D.htm

## Tax

- Use the effective tax rate only as a near-term starting point when it reflects current geography and tax shields.
- Fade to a sustainable marginal tax rate by the terminal year.
- Track NOL carryforwards. Losses create NOLs; they do not create immediate cash tax refunds unless the company can legally use them against other taxable income.
- Keep tax rates, riskfree rates, and inflation consistent with the valuation currency and operating geography.

## Reinvestment

Choose the method that best reflects the business, and do not mix methods without reconciliation.

- Direct method: net capital expenditure plus change in non-cash working capital plus capitalized intangibles or acquisitions.
- Sales-to-capital method: incremental revenue divided by the marginal sales-to-capital ratio.
- Return method: growth divided by expected marginal return on invested capital.

For changing-margin firms, revenue growth is not the only source of operating-income growth. Check the implied return on incremental capital and the trajectory of invested capital. A model that expands margins with no execution cost may understate reinvestment.

## Cost Of Capital Inputs

- Riskfree rate: a default-free rate in the valuation currency, not automatically the government bond yield if the sovereign has default risk.
- Equity risk premium: current implied or otherwise justified forward-looking premium.
- Beta: preferably a bottom-up business beta, relevered using the company's market-value debt ratio.
- Country risk: based on operating exposure when material, with the method disclosed.
- Cost of debt: current riskfree rate plus a traded or synthetic default spread.
- Weights: market value of equity and debt, including leases.
- Stable WACC: fade toward a mature-company beta, debt ratio, and default spread.

Damodaran's cost-of-capital definition: https://pages.stern.nyu.edu/~adamodar/New_Home_Page/definitions.html

## Equity Bridge Inventory

Create a separate ledger for:

- operating cash versus excess cash;
- term deposits and marketable securities;
- unconsolidated equity investments and cross-holdings at market or estimated fair value;
- gross debt, convertible debt, and lease liabilities;
- preferred stock and non-controlling interests;
- underfunded pensions and probable legal or environmental claims;
- employee options, restricted units, warrants, and convertibles;
- actual shares, ADS ratio, treasury shares, and announced buybacks not yet settled.

The operating forecast and bridge must use the same consolidation scope. Damodaran's equity-bridge discussion: https://pages.stern.nyu.edu/~adamodar/New_Home_Page/littlebook/valuepershare.htm

## Narrative-To-Numbers Table

Before running the model, write a compact table with these links:

| Narrative claim | Numerical input | Evidence that would confirm it | Evidence that would reject it |
| --- | --- | --- | --- |
| Market expands or contracts | Revenue growth and duration | Volume, backlog, utilization, customer budgets | Cancellations, pricing pressure, share loss |
| Pricing power or competition changes | Target operating margin | Gross margin, price/mix, unit cost | Discounting, customer concentration, cost inflation |
| Growth is capital efficient | Sales-to-capital or marginal ROIC | Capex productivity, working capital, capacity output | Cost overruns, low utilization, dilution |
| Risk declines with maturity | WACC fade and failure probability | Funding access, leverage, profitability | Refinancing stress, covenant pressure |
| Moat persists | Stable ROIC above WACC | Retention, switching costs, IP, network effects | Entry, regulation, standard substitution |

Every important assumption should have an observable falsifier. This keeps the valuation useful after the report is published.
