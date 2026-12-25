#!/usr/bin/env python3
"""Value explicit dated FCFF, FCFE or dividend branches; no drug-sales multiples."""

from __future__ import annotations

import argparse
import datetime
import json
import math
import sys
from pathlib import Path

from value_fcff import ModelError, as_number, bridge_values, bridge_sum, clean, reject_unknown


def run(data):
    if not isinstance(data, dict):
        raise ModelError("input must be an object")
    reject_unknown(data, {"company", "valuation_date", "currency", "units", "cashflow_basis", "shares", "scenarios", "sources"}, "root")
    for key in ("company", "valuation_date", "currency", "units", "cashflow_basis"):
        if not isinstance(data.get(key), str) or not data[key]:
            raise ModelError(f"{key} is required")
    try:
        parsed_date = datetime.date.fromisoformat(data["valuation_date"])
        if parsed_date.isoformat() != data["valuation_date"]:
            raise ValueError("noncanonical date")
    except ValueError as exc:
        raise ModelError("valuation_date must be YYYY-MM-DD") from exc
    basis = data["cashflow_basis"]
    if basis not in ("fcff", "fcfe", "dividends"):
        raise ModelError("cashflow_basis must be fcff, fcfe or dividends")
    shares = as_number(data.get("shares"), "shares")
    if shares <= 0:
        raise ModelError("shares must be positive and use the money unit scale")
    scenarios = data.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        raise ModelError("scenarios must be a nonempty array")
    results = []
    for scenario in scenarios:
        if not isinstance(scenario, dict):
            raise ModelError("scenario must be an object")
        reject_unknown(scenario, {"name", "branches"}, "scenario")
        branches = scenario.get("branches")
        if not isinstance(branches, list) or not branches:
            raise ModelError("each scenario needs one or more branches")
        branch_results = []
        for branch in branches:
            if not isinstance(branch, dict):
                raise ModelError("branch must be an object")
            reject_unknown(branch, {"name", "probability", "wacc", "cost_of_equity", "cashflows", "terminal", "equity_bridge", "adjustment_explanation"}, "branch")
            probability = as_number(branch.get("probability"), "branch.probability")
            if not 0 <= probability <= 1:
                raise ModelError("branch probability must be between zero and one")
            rate_key = "wacc" if basis == "fcff" else "cost_of_equity"
            wrong_key = "cost_of_equity" if basis == "fcff" else "wacc"
            if wrong_key in branch:
                raise ModelError(f"{basis} must use {rate_key}, not {wrong_key}")
            rate = as_number(branch.get(rate_key), rate_key)
            if rate <= -1:
                raise ModelError("discount rate must be greater than -1")
            raw_flows = branch.get("cashflows")
            if not isinstance(raw_flows, list) or not raw_flows:
                raise ModelError("cashflows must be a nonempty array")
            rows, previous = [], -1
            for row in raw_flows:
                if not isinstance(row, dict):
                    raise ModelError("each cashflow must be an object")
                reject_unknown(row, {"time", "amount", "source"}, "cashflow")
                time = as_number(row.get("time"), "cashflow.time")
                amount = as_number(row.get("amount"), "cashflow.amount")
                if time < 0 or time <= previous or time > 100:
                    raise ModelError("times must increase strictly, be nonnegative, and not exceed 100 years")
                if basis == "dividends" and amount < 0:
                    raise ModelError("negative shareholder distributions require FCFE, not a dividend-only model")
                previous = time
                discount = (1 + rate) ** time
                rows.append({"time": time, "cashflow": amount, "discount_factor": discount, "present_value": amount / discount})
            terminal = branch.get("terminal")
            terminal_pv = 0.0
            if terminal is not None:
                if not isinstance(terminal, dict):
                    raise ModelError("terminal must be an object or null")
                reject_unknown(terminal, {"next_cashflow", "growth", "discount_rate", "reinvestment_explanation"}, "terminal")
                next_cf = as_number(terminal.get("next_cashflow"), "terminal.next_cashflow")
                growth = as_number(terminal.get("growth"), "terminal.growth")
                stable_rate = as_number(terminal.get("discount_rate"), "terminal.discount_rate")
                if next_cf <= 0 or growth <= -1 or stable_rate <= max(0, growth):
                    raise ModelError("perpetuity requires positive cashflow, growth > -1 and a positive discount rate above growth")
                if not terminal.get("reinvestment_explanation"):
                    raise ModelError("explain how next_cashflow already funds terminal reinvestment or regulatory capital")
                terminal_pv = next_cf / (stable_rate - growth) / rows[-1]["discount_factor"]
            raw_bridge = branch.get("equity_bridge", {})
            if not isinstance(raw_bridge, dict):
                raise ModelError("equity_bridge must be an object")
            reject_unknown(raw_bridge, {"cash", "cross_holdings", "debt", "minority_interest", "other_claims", "option_value"}, "equity_bridge")
            bridge = bridge_values(raw_bridge)
            if basis != "fcff" and any(bridge[k] for k in ("cash", "cross_holdings", "debt", "minority_interest")):
                if not branch.get("adjustment_explanation"):
                    raise ModelError("equity cashflows already include financing; explain any extra cash/debt/holding adjustment to avoid double counting")
            cashflow_value = sum(r["present_value"] for r in rows) + terminal_pv
            raw_equity = cashflow_value + bridge_sum(bridge)
            branch_results.append({
                "name": branch.get("name", "Branch"), "probability": probability,
                "forecast": rows, "terminal_present_value": terminal_pv,
                "terminal_share": terminal_pv / cashflow_value if cashflow_value else 0,
                "cashflow_value": cashflow_value, "equity_bridge": bridge,
                "raw_equity_value": raw_equity, "common_equity_value": max(0, raw_equity),
                "value_per_share": max(0, raw_equity) / shares,
            })
        total_probability = sum(b["probability"] for b in branch_results)
        if not math.isclose(total_probability, 1.0, abs_tol=1e-9):
            raise ModelError("branch probabilities within each scenario must sum to one; do not normalize silently")
        expected = sum(b["probability"] * b["common_equity_value"] for b in branch_results)
        raw = sum(b["probability"] * b["raw_equity_value"] for b in branch_results)
        warnings = ["Branch probabilities are joint mutually exclusive outcomes, not independent per-drug probabilities. Cashflows must already include taxes, development costs and reinvestment.",
                    "The payoff floor is not a funding model or a guarantee of survival. Verify dated liquidity, debt maturity and new-investor claims before using the result."]
        if any(b["terminal_share"] > .85 for b in branch_results):
            warnings.append("At least one branch derives over 85% of cashflow value from its perpetuity.")
        results.append({"name": scenario.get("name", "Scenario"), "branches": branch_results,
                        "expected_raw_equity_value": raw, "common_equity_value": expected,
                        "value_per_share": expected / shares, "diagnostics": warnings})
    return clean({"model": "Explicit cashflow / decision-tree", "model_version": "2.0.0",
                  "company": data["company"], "valuation_date": data["valuation_date"],
                  "currency": data["currency"], "units": data["units"], "cashflow_basis": basis,
                  "shares": shares, "sources": data.get("sources", []), "scenario_results": results})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        result = run(json.loads(args.input.read_text(encoding="utf-8")))
        json.dump(result, sys.stdout, indent=2, allow_nan=False)
        print()
        return 0
    except (OSError, ValueError, OverflowError, ZeroDivisionError) as exc:
        print(f"valuation error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
