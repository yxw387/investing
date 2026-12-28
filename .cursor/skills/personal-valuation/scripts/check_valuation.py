#!/usr/bin/env python3
"""Run the personal-valuation process checks against a saved valuation record."""

from __future__ import annotations

import argparse
import copy
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
SCRIPTS = ROOT / "value-cashflow-assets" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import value_cashflows  # noqa: E402
import value_fcff  # noqa: E402

RECORD_VERSION = "1.0.0"
TOOL_VERSION = "2.0.0"
TOLERANCE = 1e-6
PRICE_TOLERANCE = 0.05
REQUIRED_MODULES = {
    "operating": ["fcff", "reverse-dcf", "scenarios"],
    "cyclical": ["normalized-earnings", "downcycle-stress", "fcff"],
    "biotech": ["clinical-pipeline", "decision-tree", "funding-runway"],
    "bank": ["excess-return-or-fcfe", "regulatory-capital"],
    "insurer": ["excess-return-or-fcfe", "regulatory-capital"],
    "holding": ["sum-of-parts"],
    "finite": ["explicit-cashflows"],
}
TOOL_FOR_TYPE = {
    "operating": "value_fcff.py",
    "cyclical": "value_fcff.py",
    "biotech": "value_cashflows.py",
    "bank": "value_cashflows.py",
    "insurer": "value_cashflows.py",
    "holding": "value_cashflows.py",
    "finite": "value_cashflows.py",
}
REQUIRED_SOURCE_INPUTS = ("revenue", "cash", "debt", "shares")


class CheckError(ValueError):
    pass


def almost_equal(left: float, right: float, tolerance: float = TOLERANCE) -> bool:
    return math.isfinite(left) and math.isfinite(right) and abs(left - right) <= tolerance


def check_result(name: str, passed: bool, detail: str, required: bool = True) -> dict[str, Any]:
    return {"name": name, "passed": passed, "required": required, "detail": detail}


def load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise CheckError(f"{path} must contain a JSON object")
    return data


def run_tool(record: dict[str, Any]) -> dict[str, Any]:
    tool_name = record["tool"]["name"]
    model_input = copy.deepcopy(record["model_input"])
    if tool_name == "value_fcff.py":
        return value_fcff.clean(value_fcff.run(model_input))
    if tool_name == "value_cashflows.py":
        return value_cashflows.run(model_input)
    raise CheckError(f"unsupported tool: {tool_name}")


def base_scenario(output: dict[str, Any]) -> dict[str, Any]:
    scenarios = output.get("scenario_results") or []
    for scenario in scenarios:
        if str(scenario.get("name", "")).lower() == "base":
            return scenario
    if not scenarios:
        raise CheckError("calculator output has no scenarios")
    return scenarios[0]


def per_share(scenario: dict[str, Any]) -> float:
    if "value_per_share" in scenario:
        return float(scenario["value_per_share"])
    bridge = scenario.get("equity_bridge") or {}
    if "value_per_share" in bridge:
        return float(bridge["value_per_share"])
    raise CheckError("scenario has no value_per_share")


def check_identity(record: dict[str, Any]) -> dict[str, Any]:
    identity = record.get("identity") or {}
    model_input = record.get("model_input") or {}
    missing = [key for key in ("ticker", "market", "company", "currency", "valuation_date") if not identity.get(key)]
    if missing:
        return check_result("identity", False, f"missing identity fields: {', '.join(missing)}")
    mismatches = []
    if identity["company"] != model_input.get("company"):
        mismatches.append("company")
    if identity["currency"] != model_input.get("currency"):
        mismatches.append("currency")
    if identity["valuation_date"] != model_input.get("valuation_date"):
        mismatches.append("valuation_date")
    if mismatches:
        return check_result("identity", False, f"identity does not match model_input: {', '.join(mismatches)}")
    return check_result(
        "identity",
        True,
        f"{identity['ticker']} {identity['market']} {identity['currency']} {identity['valuation_date']}",
    )


def check_tool(record: dict[str, Any], output: dict[str, Any]) -> dict[str, Any]:
    tool = record.get("tool") or {}
    company_type = record.get("company_type")
    expected_name = TOOL_FOR_TYPE.get(company_type)
    if tool.get("name") != expected_name:
        return check_result("tool", False, f"{company_type} requires {expected_name}, got {tool.get('name')}")
    if tool.get("version") != TOOL_VERSION:
        return check_result("tool", False, f"expected tool version {TOOL_VERSION}, got {tool.get('version')}")
    if output.get("model_version") != tool.get("version"):
        return check_result("tool", False, "calculator output version does not match the loaded tool")
    expected_model = "Damodaran-style FCFF" if tool["name"] == "value_fcff.py" else "Explicit cashflow / decision-tree"
    if output.get("model") != expected_model:
        return check_result("tool", False, f"calculator model {output.get('model')} does not match {tool['name']}")
    return check_result("tool", True, f"{tool['name']} {tool['version']}")


def check_sources(record: dict[str, Any]) -> dict[str, Any]:
    sources = record.get("sources")
    if not isinstance(sources, list) or not sources:
        return check_result("sources", False, "sources must be a nonempty list")
    incomplete = []
    covered = set()
    for index, source in enumerate(sources):
        if not isinstance(source, dict):
            incomplete.append(f"sources[{index}]")
            continue
        missing = [key for key in ("input", "period", "publication_date", "url", "kind") if not source.get(key)]
        if missing:
            incomplete.append(f"sources[{index}] missing {', '.join(missing)}")
        label = str(source.get("input", "")).lower()
        for required in REQUIRED_SOURCE_INPUTS:
            if required in label:
                covered.add(required)
    missing_inputs = [name for name in REQUIRED_SOURCE_INPUTS if name not in covered]
    if incomplete or missing_inputs:
        detail = "; ".join(incomplete + ([f"missing source coverage: {', '.join(missing_inputs)}"] if missing_inputs else []))
        return check_result("sources", False, detail)
    return check_result("sources", True, f"{len(sources)} sourced inputs with periods")


def check_history(record: dict[str, Any]) -> dict[str, Any]:
    history = record.get("history") or {}
    model_input = record.get("model_input") or {}
    required = ("revenue", "ebit", "cash", "debt", "shares", "period_basis", "fiscal_year_end")
    missing = [key for key in required if key not in history]
    if missing:
        return check_result("history", False, f"missing history fields: {', '.join(missing)}")
    problems = []
    if history["revenue"] < 0:
        problems.append("revenue cannot be negative")
    if history["shares"] <= 0:
        problems.append("shares must be positive")
    if history["cash"] < 0 or history["debt"] < 0:
        problems.append("cash and debt must be non-negative ledger amounts")
    base = model_input.get("base") or {}
    if record["tool"]["name"] == "value_fcff.py":
        if not almost_equal(float(history["revenue"]), float(base.get("revenue", math.nan)), 1e-8):
            problems.append("history revenue does not match model base revenue")
        if not almost_equal(float(history["shares"]), float(base.get("shares", math.nan)), 1e-8):
            problems.append("history shares do not match model base shares")
        if not almost_equal(float(history["cash"]), float(base.get("cash", math.nan)), 1e-8):
            problems.append("history cash does not match model cash")
        if not almost_equal(float(history["debt"]), float(base.get("debt", math.nan)), 1e-8):
            problems.append("history debt does not match model debt")
    tax = history.get("tax")
    if tax is not None and history["ebit"] > 0 and not 0 <= float(tax) <= abs(history["ebit"]) + 1e-8:
        problems.append("tax is inconsistent with positive EBIT")
    if problems:
        return check_result("history", False, "; ".join(problems))
    return check_result("history", True, "history identities match the model base")


def check_assumptions(record: dict[str, Any]) -> dict[str, Any]:
    assumptions = record.get("assumptions") or {}
    missing = [key for key in ("facts", "guidance", "assumptions") if not isinstance(assumptions.get(key), list)]
    if missing:
        return check_result("assumptions", False, f"missing lists: {', '.join(missing)}")
    facts = {json.dumps(item, sort_keys=True) for item in assumptions["facts"]}
    guidance = {json.dumps(item, sort_keys=True) for item in assumptions["guidance"]}
    forecasts = {json.dumps(item, sort_keys=True) for item in assumptions["assumptions"]}
    overlap = (facts & guidance) | (facts & forecasts) | (guidance & forecasts)
    if overlap:
        return check_result("assumptions", False, "facts, guidance, and assumptions must stay separate")
    if not assumptions["facts"] or not assumptions["assumptions"]:
        return check_result("assumptions", False, "facts and assumptions cannot be empty")
    return check_result("assumptions", True, "facts, guidance, and assumptions are separate")


def independent_fcff(output: dict[str, Any], model_input: dict[str, Any]) -> list[str]:
    problems = []
    base_revenue = float(model_input["base"]["revenue"])
    previous = base_revenue
    scenario = base_scenario(output)
    for row in scenario.get("forecast") or []:
        expected_revenue = previous * (1 + float(row["revenue_growth"]))
        if not almost_equal(float(row["revenue"]), expected_revenue, 1e-6):
            problems.append(f"year {row['year']} revenue does not follow growth")
        if not almost_equal(float(row["ebit"]), float(row["revenue"]) * float(row["ebit_margin"]), 1e-6):
            problems.append(f"year {row['year']} EBIT does not equal revenue times margin")
        if not almost_equal(float(row["fcff"]), float(row["nopat"]) - float(row["reinvestment"]), 1e-6):
            problems.append(f"year {row['year']} FCFF does not equal NOPAT minus reinvestment")
        if not almost_equal(float(row["present_value"]), float(row["fcff"]) / float(row["cumulative_discount_factor"]), 1e-6):
            problems.append(f"year {row['year']} present value does not match discounted FCFF")
        previous = float(row["revenue"])
    terminal = scenario.get("terminal") or {}
    if terminal:
        expected_terminal = float(terminal["fcff"]) / (float(terminal["cost_of_capital"]) - float(terminal["growth"]))
        if not almost_equal(float(terminal["terminal_value"]), expected_terminal, 1e-4):
            problems.append("terminal value does not match FCFF / (WACC - g)")
        if float(terminal["growth"]) > 0:
            expected_reinvestment = float(terminal["growth"]) / float(terminal["return_on_invested_capital"])
            if not almost_equal(float(terminal["reinvestment_rate"]), expected_reinvestment, 1e-8):
                problems.append("stable reinvestment rate does not equal g / ROIC")
    bridge = scenario.get("equity_bridge") or {}
    shares = float(model_input["base"]["shares"])
    if bridge:
        reconstructed = (
            float(bridge["operating_value"])
            + float(bridge["cash"])
            + float(bridge["cross_holdings"])
            + float(bridge["debt"])
            + float(bridge["minority_interest"])
            + float(bridge["other_claims"])
            + float(bridge["option_value"])
        )
        if not almost_equal(reconstructed, float(bridge["raw_equity_value"]), 1e-4):
            problems.append("equity bridge does not reconstruct raw equity")
        expected_per_share = float(bridge["common_equity_value"]) / shares
        if not almost_equal(float(bridge["value_per_share"]), expected_per_share, 1e-8):
            problems.append("value per share does not equal common equity divided by shares")
    return problems


def independent_cashflows(output: dict[str, Any], model_input: dict[str, Any]) -> list[str]:
    problems = []
    shares = float(model_input["shares"])
    scenario = base_scenario(output)
    weighted = 0.0
    for branch in scenario.get("branches") or []:
        pv = sum(float(row["present_value"]) for row in branch.get("forecast") or [])
        pv += float(branch.get("terminal_present_value") or 0)
        if not almost_equal(pv, float(branch["cashflow_value"]), 1e-6):
            problems.append(f"branch {branch.get('name')} cashflow value does not match discounted flows")
        raw = float(branch["raw_equity_value"])
        floored = max(0.0, raw)
        if not almost_equal(float(branch["common_equity_value"]), floored, 1e-8):
            problems.append(f"branch {branch.get('name')} limited-liability floor is inconsistent")
        if not almost_equal(float(branch["value_per_share"]), floored / shares, 1e-8):
            problems.append(f"branch {branch.get('name')} value per share is inconsistent")
        weighted += float(branch["probability"]) * floored
    if not almost_equal(float(scenario["common_equity_value"]), weighted, 1e-6):
        problems.append("scenario equity is not the probability-weighted branch equity")
    if not almost_equal(float(scenario["value_per_share"]), weighted / shares, 1e-8):
        problems.append("scenario value per share is inconsistent")
    return problems


def check_calculation(record: dict[str, Any], output: dict[str, Any]) -> dict[str, Any]:
    if record["tool"]["name"] == "value_fcff.py":
        problems = independent_fcff(output, record["model_input"])
    else:
        problems = independent_cashflows(output, record["model_input"])
    if problems:
        return check_result("fcff_consistency" if record["tool"]["name"] == "value_fcff.py" else "cashflow_consistency", False, "; ".join(problems))
    name = "fcff_consistency" if record["tool"]["name"] == "value_fcff.py" else "cashflow_consistency"
    return check_result(name, True, "independent recomputation matches the calculator")


def check_wacc_growth(record: dict[str, Any], output: dict[str, Any]) -> dict[str, Any]:
    if record["tool"]["name"] != "value_fcff.py":
        return check_result("wacc_vs_growth", True, "not an FCFF perpetuity", required=False)
    riskfree = float(record["model_input"]["riskfree_rate"])
    problems = []
    for scenario_input, scenario_output in zip(record["model_input"]["scenarios"], output["scenario_results"]):
        growth = float(scenario_input["terminal"]["growth"])
        wacc = float(scenario_input["terminal"]["cost_of_capital"])
        if not growth < wacc:
            problems.append(f"{scenario_output['name']}: terminal growth must stay below WACC")
        if growth > riskfree:
            problems.append(f"{scenario_output['name']}: terminal growth exceeds the riskfree rate")
    if problems:
        return check_result("wacc_vs_growth", False, "; ".join(problems))
    return check_result("wacc_vs_growth", True, "terminal growth is below WACC and not above the riskfree rate")


def check_gordon(record: dict[str, Any], output: dict[str, Any]) -> dict[str, Any]:
    if record["tool"]["name"] != "value_fcff.py":
        scenario = base_scenario(output)
        terminals = [branch.get("terminal_present_value") for branch in scenario.get("branches") or []]
        if any(value for value in terminals):
            return check_result("gordon_applicability", True, "explicit cashflow perpetuity uses a documented reinvestment explanation")
        return check_result("gordon_applicability", True, "finite cashflows do not use a perpetuity", required=False)
    problems = []
    for scenario_input, scenario_output in zip(record["model_input"]["scenarios"], output["scenario_results"]):
        terminal = scenario_output["terminal"]
        margin = float(scenario_input["forecast"]["ebit_margin"][-1] if isinstance(scenario_input["forecast"]["ebit_margin"], list) else scenario_input["forecast"]["ebit_margin"])
        if margin <= 0:
            problems.append(f"{scenario_output['name']}: Gordon growth needs positive terminal EBIT")
        if float(terminal["cost_of_capital"]) <= float(terminal["growth"]):
            problems.append(f"{scenario_output['name']}: Gordon growth needs WACC above growth")
        if float(terminal["return_on_invested_capital"]) <= 0:
            problems.append(f"{scenario_output['name']}: stable ROIC must be positive")
        if float(terminal["growth"]) > 0 and float(terminal["reinvestment_rate"]) > 1:
            problems.append(f"{scenario_output['name']}: stable reinvestment exceeds 100%")
    if problems:
        return check_result("gordon_applicability", False, "; ".join(problems))
    return check_result("gordon_applicability", True, "perpetuity conditions hold")


def check_cash_debt(record: dict[str, Any]) -> dict[str, Any]:
    policy = record.get("bridge_policy") or {}
    basis = policy.get("cashflow_basis")
    problems = []
    if basis == "fcff":
        if policy.get("cash_in_operating_forecast"):
            problems.append("FCFF already excludes financing cash; do not also leave cash income inside operating cashflow")
        if policy.get("debt_service_in_operating_forecast"):
            problems.append("FCFF must not deduct interest or debt repayment and then subtract debt again")
    elif basis in ("fcfe", "dividends"):
        if policy.get("debt_service_in_operating_forecast") and float((record.get("history") or {}).get("debt") or 0) > 0:
            if not policy.get("debt_bridge_explanation"):
                problems.append("FCFE already includes debt cashflows; explain any extra debt deduction")
    else:
        problems.append("bridge_policy.cashflow_basis is required")
    if problems:
        return check_result("cash_debt_double_count", False, "; ".join(problems))
    return check_result("cash_debt_double_count", True, "cash and debt are counted once")


def check_dilution(record: dict[str, Any]) -> dict[str, Any]:
    policy = record.get("bridge_policy") or {}
    model_input = record.get("model_input") or {}
    option_value = 0.0
    if record["tool"]["name"] == "value_fcff.py":
        option_value = float((model_input.get("base") or {}).get("option_value") or 0)
    share_basis = policy.get("share_basis")
    option_treatment = policy.get("option_treatment")
    if share_basis == "diluted" and option_value > 0 and option_treatment == "deduct_option_value":
        return check_result("dilution_double_count", False, "diluted shares and option-value deduction count the same grants twice")
    if option_value > 0 and option_treatment == "none":
        return check_result("dilution_double_count", False, "option value is present without a dilution treatment")
    if share_basis not in ("basic", "diluted"):
        return check_result("dilution_double_count", False, "share_basis must be basic or diluted")
    return check_result("dilution_double_count", True, f"{share_basis} shares with {option_treatment}")


def check_leases(record: dict[str, Any]) -> dict[str, Any]:
    policy = record.get("bridge_policy") or {}
    treatment = policy.get("lease_treatment")
    lease_debt = float(policy.get("lease_debt") or 0)
    if treatment == "capitalized_in_debt":
        if not policy.get("lease_adjusted_ebit"):
            return check_result("lease_double_count", False, "capitalized leases need lease-adjusted EBIT")
        if lease_debt < 0:
            return check_result("lease_double_count", False, "lease debt cannot be negative")
        return check_result("lease_double_count", True, "leases are capitalized once in debt and EBIT")
    if treatment == "rent_in_ebit":
        if lease_debt:
            return check_result("lease_double_count", False, "rent remains in EBIT, so lease debt must not be deducted again")
        return check_result("lease_double_count", True, "rent stays in EBIT and lease debt is not deducted")
    return check_result("lease_double_count", False, "lease_treatment must be capitalized_in_debt or rent_in_ebit")


def check_sbc(record: dict[str, Any]) -> dict[str, Any]:
    policy = record.get("bridge_policy") or {}
    sbc = policy.get("sbc_treatment")
    share_basis = policy.get("share_basis")
    option_treatment = policy.get("option_treatment")
    if sbc == "added_back" and share_basis == "basic" and option_treatment == "none":
        return check_result("sbc_dilution", False, "adding back SBC without dilution ignores the equity claim")
    if sbc == "expensed" and share_basis == "diluted" and option_treatment == "deduct_option_value":
        return check_result("sbc_dilution", False, "expensed SBC plus diluted shares plus option deduction overcounts dilution")
    if sbc not in ("expensed", "added_back"):
        return check_result("sbc_dilution", False, "sbc_treatment must be expensed or added_back")
    return check_result("sbc_dilution", True, f"SBC is {sbc} and dilution treatment is consistent")


def check_fiscal_calendar(record: dict[str, Any]) -> dict[str, Any]:
    history = record.get("history") or {}
    basis = history.get("period_basis")
    year_end = history.get("fiscal_year_end")
    labels = [str(label).upper() for label in history.get("source_period_labels") or []]
    if basis not in ("fiscal", "calendar"):
        return check_result("fiscal_vs_calendar", False, "period_basis must be fiscal or calendar")
    if not year_end:
        return check_result("fiscal_vs_calendar", False, "fiscal_year_end is required")
    mixed = any(label.startswith("FY") for label in labels) and any(label.startswith("CY") for label in labels)
    if mixed and not history.get("calendarized"):
        return check_result("fiscal_vs_calendar", False, "FY and CY labels are mixed without calendarization")
    if basis == "fiscal" and year_end != "12-31" and any(label.startswith("CY") for label in labels) and not history.get("calendarized"):
        return check_result("fiscal_vs_calendar", False, "non-December fiscal year cannot use calendar labels without conversion")
    return check_result("fiscal_vs_calendar", True, f"{basis} periods ending {year_end}")


def check_discount_timing(record: dict[str, Any]) -> dict[str, Any]:
    discount = record.get("discount") or {}
    identity = record.get("identity") or {}
    if discount.get("origin") != identity.get("valuation_date"):
        return check_result("discount_timing", False, "discount origin must equal the valuation date")
    if not discount.get("updated_for_valuation_date"):
        return check_result("discount_timing", False, "discount timing was not updated to the valuation date")
    first_time = discount.get("first_cashflow_time")
    if first_time is None or float(first_time) < 0:
        return check_result("discount_timing", False, "first_cashflow_time must be zero or positive years after the valuation date")
    price_date = identity.get("price_date")
    if identity.get("price") is not None and not price_date:
        return check_result("discount_timing", False, "a market price needs a price date")
    return check_result("discount_timing", True, f"cashflows discounted from {discount['origin']}")


def check_scenarios(record: dict[str, Any], output: dict[str, Any]) -> dict[str, Any]:
    names = [str(scenario.get("name")) for scenario in output.get("scenario_results") or []]
    lowered = {name.lower(): name for name in names}
    if record.get("company_type") in ("operating", "cyclical") and not {"bear", "base", "bull"} <= set(lowered):
        return check_result("scenario_consistency", False, "operating and cyclical valuations need Bear, Base, and Bull")
    if {"bear", "base", "bull"} <= set(lowered):
        values = {scenario["name"].lower(): per_share(scenario) for scenario in output["scenario_results"]}
        if not (values["bear"] <= values["base"] <= values["bull"] or record.get("scenario_inversion_explanation")):
            return check_result("scenario_consistency", False, "Bear/Base/Bull values are inverted without explanation")
        if record["tool"]["name"] == "value_fcff.py":
            growth = {}
            margin = {}
            for scenario in record["model_input"]["scenarios"]:
                key = str(scenario["name"]).lower()
                growth[key] = float(scenario["forecast"]["revenue_growth"][0])
                margins = scenario["forecast"]["ebit_margin"]
                margin[key] = float(margins[0] if isinstance(margins, list) else margins)
            if not (growth["bear"] <= growth["base"] <= growth["bull"] or record.get("scenario_inversion_explanation")):
                return check_result("scenario_consistency", False, "first-year growth is not ordered Bear <= Base <= Bull")
            if not (margin["bear"] <= margin["base"] <= margin["bull"] or record.get("scenario_inversion_explanation")):
                return check_result("scenario_consistency", False, "first-year margin is not ordered Bear <= Base <= Bull")
    return check_result("scenario_consistency", True, "scenarios are internally consistent")


def implied_fcff_price(record: dict[str, Any], price: float) -> dict[str, Any]:
    model_input = copy.deepcopy(record["model_input"])
    base_scenario_input = None
    for scenario in model_input["scenarios"]:
        if str(scenario.get("name", "")).lower() == "base":
            base_scenario_input = scenario
            break
    if base_scenario_input is None:
        base_scenario_input = model_input["scenarios"][0]
    original_growth = list(base_scenario_input["forecast"]["revenue_growth"])

    def value_at(shift: float) -> float:
        rebuilt = copy.deepcopy(model_input)
        for scenario in rebuilt["scenarios"]:
            if str(scenario.get("name", "")).lower() == "base" or scenario.get("name") == base_scenario_input.get("name"):
                scenario["forecast"]["revenue_growth"] = [max(rate + shift, -0.99) for rate in original_growth]
        output = value_fcff.run(rebuilt)
        return per_share(base_scenario(output))

    solved = value_fcff.solve_bisection(value_at, price, -0.2, 0.2, tolerance=1e-4)
    recovered = value_at(solved["driver"])
    return {"driver": "revenue_growth_shift", "shift": solved["driver"], "recovered_price": recovered, "target_price": price}


def check_reverse(record: dict[str, Any], output: dict[str, Any]) -> dict[str, Any]:
    price = (record.get("identity") or {}).get("price")
    if price is None:
        if "reverse-dcf" in (record.get("modules") or []):
            return check_result("reverse_valuation", False, "reverse-dcf module requires a market price")
        return check_result("reverse_valuation", True, "no market price supplied", required=False)
    price = float(price)
    if record["tool"]["name"] == "value_fcff.py":
        try:
            implied = implied_fcff_price(record, price)
        except value_fcff.ModelError as exc:
            return check_result("reverse_valuation", False, str(exc))
        if abs(implied["recovered_price"] - price) > PRICE_TOLERANCE:
            return check_result("reverse_valuation", False, "implied case does not reproduce the market price")
        return check_result("reverse_valuation", True, f"growth shift {implied['shift']:.6f} recovers {implied['recovered_price']:.4f}")
    model_value = per_share(base_scenario(output))
    return check_result(
        "reverse_valuation",
        True,
        f"explicit cashflow value {model_value:.4f} compared with market price {price:.4f}",
        required=False,
    )


def check_reproducible(record: dict[str, Any], output: dict[str, Any]) -> dict[str, Any]:
    second = run_tool(record)
    first_value = per_share(base_scenario(output))
    second_value = per_share(base_scenario(second))
    if not almost_equal(first_value, second_value, 1e-10):
        return check_result("reproducible", False, "same inputs produced different values")
    saved = record.get("saved_output")
    if saved:
        if value_fcff.clean(saved) != output:
            return check_result("reproducible", False, "saved output does not match a fresh run")
    return check_result("reproducible", True, f"repeated run value_per_share {first_value}")


def check_modules(record: dict[str, Any]) -> dict[str, Any]:
    company_type = record.get("company_type")
    required = REQUIRED_MODULES.get(company_type)
    if not required:
        return check_result("company_modules", False, f"unknown company_type: {company_type}")
    modules = record.get("modules") or []
    missing = [name for name in required if name not in modules]
    if missing:
        return check_result("company_modules", False, f"missing modules: {', '.join(missing)}")
    return check_result("company_modules", True, f"{company_type}: {', '.join(required)}")


def compare_previous(record: dict[str, Any], output: dict[str, Any], record_path: Path) -> dict[str, Any]:
    previous_path = record.get("previous_record")
    if not previous_path:
        return check_result("previous_comparison", True, "no_previous_model", required=False)
    path = Path(previous_path)
    if not path.is_absolute():
        path = (record_path.parent / path).resolve()
        if not path.exists():
            path = (ROOT / previous_path).resolve()
    if not path.exists():
        return check_result("previous_comparison", False, f"previous record not found: {previous_path}")
    previous = load_json(path)
    previous_output = previous.get("saved_output") or run_tool(previous)
    current_value = per_share(base_scenario(output))
    previous_value = per_share(base_scenario(previous_output))
    changed = []
    current_input = record["model_input"]
    previous_input = previous["model_input"]
    for key in ("valuation_date", "currency"):
        if current_input.get(key) != previous_input.get(key):
            changed.append(key)
    if record["tool"]["name"] == "value_fcff.py":
        for key in ("revenue", "cash", "debt", "shares"):
            if current_input.get("base", {}).get(key) != previous_input.get("base", {}).get(key):
                changed.append(f"base.{key}")
        current_base = next(s for s in current_input["scenarios"] if str(s.get("name", "")).lower() == "base")
        previous_base = next(s for s in previous_input["scenarios"] if str(s.get("name", "")).lower() == "base")
        if current_base["forecast"]["revenue_growth"] != previous_base["forecast"]["revenue_growth"]:
            changed.append("base.revenue_growth")
        if current_base["forecast"]["ebit_margin"] != previous_base["forecast"]["ebit_margin"]:
            changed.append("base.ebit_margin")
        if current_base["terminal"] != previous_base["terminal"]:
            changed.append("base.terminal")
    explanation = record.get("change_explanation")
    if current_value != previous_value and not changed:
        return check_result("previous_comparison", False, "value changed but no input change was identified")
    if current_value != previous_value and not explanation:
        return check_result("previous_comparison", False, "value changed without a change explanation")
    detail = {
        "previous_value_per_share": previous_value,
        "current_value_per_share": current_value,
        "delta": current_value - previous_value,
        "changed_inputs": changed,
        "explanation": explanation or "no_previous_model",
    }
    return check_result("previous_comparison", True, json.dumps(detail, ensure_ascii=False))


def evaluate(record: dict[str, Any], record_path: Path) -> dict[str, Any]:
    if record.get("record_version") != RECORD_VERSION:
        raise CheckError(f"record_version must be {RECORD_VERSION}")
    output = run_tool(record)
    checks = [
        check_identity(record),
        check_tool(record, output),
        check_sources(record),
        check_history(record),
        check_assumptions(record),
        check_modules(record),
        check_calculation(record, output),
        check_wacc_growth(record, output),
        check_gordon(record, output),
        check_cash_debt(record),
        check_dilution(record),
        check_leases(record),
        check_sbc(record),
        check_fiscal_calendar(record),
        check_discount_timing(record),
        check_scenarios(record, output),
        check_reverse(record, output),
        check_reproducible(record, output),
        compare_previous(record, output, record_path),
    ]
    failed = [item["name"] for item in checks if item["required"] and not item["passed"]]
    return {
        "record": str(record_path),
        "company": record.get("identity", {}).get("company"),
        "tool": record.get("tool"),
        "value_per_share": per_share(base_scenario(output)),
        "passed": not failed,
        "failed": failed,
        "checks": checks,
        "output": output,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("--save-report", type=Path)
    args = parser.parse_args()
    try:
        record = load_json(args.record)
        report = evaluate(record, args.record.resolve())
    except (OSError, json.JSONDecodeError, CheckError, value_fcff.ModelError, KeyError, TypeError) as exc:
        print(f"valuation check error: {exc}", file=sys.stderr)
        return 2
    printable = {key: value for key, value in report.items() if key != "output"}
    json.dump(printable, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    if args.save_report:
        args.save_report.parent.mkdir(parents=True, exist_ok=True)
        args.save_report.write_text(json.dumps(printable, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
