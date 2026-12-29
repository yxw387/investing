CREATE TABLE IF NOT EXISTS evidence(
 id TEXT PRIMARY KEY NOT NULL, asof TEXT NOT NULL, instrument TEXT NOT NULL,
 category TEXT NOT NULL CHECK(category IN ('historical','unverified','excluded','outside')),
 source TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS snapshots(
 id TEXT PRIMARY KEY NOT NULL, asof TEXT NOT NULL, source TEXT NOT NULL,
 base TEXT, verified_complete INTEGER NOT NULL DEFAULT 0 CHECK(verified_complete IN (0,1)),
 replaces TEXT REFERENCES snapshots);
CREATE TABLE IF NOT EXISTS positions(
 snapshot TEXT NOT NULL REFERENCES snapshots, account TEXT NOT NULL, market TEXT NOT NULL,
 symbol TEXT NOT NULL, company TEXT, kind TEXT NOT NULL, currency TEXT NOT NULL,
 quantity REAL, avg_cost REAL, price REAL, price_date TEXT, fx REAL CHECK(fx>0), fx_date TEXT,
 fx_pair TEXT, realized REAL, dividends REAL, fx_pnl REAL, fees REAL, taxes REAL,
 notional REAL, margin REAL, PRIMARY KEY(snapshot,account,market,symbol,currency));
CREATE TABLE IF NOT EXISTS ledger(
 account TEXT NOT NULL, event_id TEXT NOT NULL, occurred TEXT NOT NULL,
 kind TEXT NOT NULL CHECK(kind IN ('buy','sell','deposit','withdrawal','transfer','dividend','tax','fee','split','fx','interest','adjustment')),
 instrument TEXT, quantity_delta REAL, price REAL, amount REAL, currency TEXT NOT NULL,
 fee REAL, tax REAL, split_ratio REAL CHECK(split_ratio>0), source TEXT NOT NULL,
 reverses TEXT, PRIMARY KEY(account,event_id),
 CHECK(kind!='split' OR (split_ratio IS NOT NULL AND amount=0 AND amount IS NOT NULL)),
 CHECK(kind NOT IN ('deposit','withdrawal') OR (amount IS NOT NULL AND
 ((kind='deposit' AND amount>0) OR (kind='withdrawal' AND amount<0)))));
CREATE TABLE IF NOT EXISTS thesis(
 id TEXT PRIMARY KEY NOT NULL, instrument TEXT NOT NULL, recorded TEXT NOT NULL, source TEXT NOT NULL,
 previous TEXT REFERENCES thesis, buy_date TEXT,buy_price REAL,entry_valuation TEXT,
 rationale TEXT, disagreement TEXT, assumptions TEXT,horizon TEXT,catalysts TEXT,
 risk TEXT,falsifier TEXT,add_if TEXT,trim_if TEXT,sell_if TEXT,next_check TEXT,research_date TEXT);
CREATE TABLE IF NOT EXISTS journal(
 id TEXT PRIMARY KEY NOT NULL, asof TEXT NOT NULL, instrument TEXT NOT NULL,
 action TEXT NOT NULL, source TEXT NOT NULL, known_then TEXT, reasoning TEXT,
 sell_reason TEXT,bias TEXT,review_of TEXT REFERENCES journal,
 process_good INTEGER CHECK(process_good IN (0,1)),outcome_good INTEGER CHECK(outcome_good IN (0,1)),luck TEXT);
CREATE TABLE IF NOT EXISTS nav(
 series TEXT NOT NULL, day TEXT NOT NULL, currency TEXT NOT NULL,
 closing REAL NOT NULL, external_eod REAL NOT NULL, benchmark_total_index REAL, source TEXT NOT NULL,
 PRIMARY KEY(series,currency,day));
CREATE TABLE IF NOT EXISTS exposures(
 snapshot TEXT NOT NULL REFERENCES snapshots, instrument TEXT NOT NULL,
 factor TEXT NOT NULL, sensitivity REAL, evidence TEXT, PRIMARY KEY(snapshot,instrument,factor));
CREATE TABLE IF NOT EXISTS events(
 id TEXT PRIMARY KEY NOT NULL, instrument TEXT NOT NULL, published TEXT NOT NULL,
 source TEXT NOT NULL, category INTEGER CHECK(category BETWEEN 1 AND 4),
 assumption TEXT, cashflow_change TEXT, next_check TEXT);
CREATE VIEW IF NOT EXISTS marks AS
 SELECT p.*,s.asof,s.base,quantity*price AS local_value,
 (price-avg_cost)*quantity AS unrealized,
 CASE WHEN currency=base THEN quantity*price
 WHEN fx_pair=currency||'/'||base AND fx_date=asof THEN quantity*price*fx END AS base_value
 FROM positions p JOIN snapshots s ON s.id=p.snapshot
 WHERE verified_complete=1 AND kind IN ('cash','equity','fund');
CREATE TABLE IF NOT EXISTS research_history(
 source TEXT NOT NULL, category TEXT NOT NULL, symbol TEXT NOT NULL, payload TEXT NOT NULL,
 PRIMARY KEY(source,category,symbol));
CREATE TABLE IF NOT EXISTS planning(
 id TEXT PRIMARY KEY NOT NULL, asof TEXT NOT NULL, currency TEXT NOT NULL,
 reserve REAL, annual_spending REAL, business_net REAL, other_net REAL,
 withdrawals TEXT, constraints_note TEXT, scope TEXT, benchmark TEXT, source TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS comparisons(
 asof TEXT NOT NULL, instrument TEXT NOT NULL, scenario TEXT NOT NULL,
 years INTEGER NOT NULL CHECK(years IN (3,5)), price REAL, price_date TEXT, currency TEXT,
 intrinsic REAL, exit_price REAL, distributions TEXT, dilution TEXT, downside REAL,
 annual_return REAL, break_even REAL, overlap TEXT, switching_cost REAL,
 assumptions TEXT, confidence TEXT, checkpoint TEXT, rank INTEGER, source TEXT NOT NULL,
 PRIMARY KEY(asof,instrument,scenario,years,source));
