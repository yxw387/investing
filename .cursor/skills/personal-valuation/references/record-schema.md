# Valuation record schema

A saved model is one JSON object. The checker reads this record, not a loose calculator input.

Required top-level fields:

- `record_version`: `1.0.0`
- `identity`: `ticker`, `market`, `company`, `currency`, `valuation_date`
- `tool`: `name`, `version`
- `company_type`: one of `operating`, `cyclical`, `biotech`, `bank`, `insurer`, `holding`, `finite`
- `modules`: required modules for that type
- `sources`: material inputs with `input`, `period`, `publication_date`, `url`, `kind`
- `history`: rebuilt financials and period labels
- `assumptions`: `facts`, `guidance`, `assumptions`
- `bridge_policy`: cash, debt, lease, SBC, and share-count treatment
- `discount`: origin date and first cashflow timing
- `model_input`: calculator JSON
- `scenarios_expected`: optional Bear/Base/Bull names

Optional fields:

- `identity.price` and `identity.price_date` for reverse valuation
- `previous_record`: path to the last saved record
- `human_judgment`: notes reserved for the user

`history` fields used by checks:

- `period_basis`: `fiscal` or `calendar`
- `fiscal_year_end`: `MM-DD`
- `calendarized`: true only after an explicit conversion
- `revenue`, `ebit`, `tax`, `cash`, `debt`, `shares`
- `source_period_labels`: labels copied from filings

`bridge_policy` fields:

- `cashflow_basis`: `fcff`, `fcfe`, or `dividends`
- `share_basis`: `basic` or `diluted`
- `option_treatment`: `deduct_option_value`, `diluted_shares`, or `none`
- `lease_treatment`: `capitalized_in_debt` or `rent_in_ebit`
- `lease_adjusted_ebit`: boolean
- `lease_debt`: number
- `sbc_treatment`: `expensed` or `added_back`
- `cash_in_operating_forecast`: boolean
- `debt_service_in_operating_forecast`: boolean
