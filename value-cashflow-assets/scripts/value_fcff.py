#!/usr/bin/env python3
"""Deterministic Damodaran-style FCFF valuation from a JSON input file."""

from __future__ import annotations

import argparse
import copy
import datetime
import json
import math
import sys
from pathlib import Path
from typing import Any


class ModelError(ValueError):
    pass


MODEL_VERSION = "2.0.0"
BRIDGE_KEYS = ("cash", "cross_holdings", "debt", "minority_interest", "other_claims", "option_value")


def required_number(mapping: dict[str, Any], key: str) -> float:
    if key not in mapping:
        raise ModelError(f"missing required number: {key}")
    return as_number(mapping[key], key)


def bridge_values(base: dict[str, Any]) -> dict[str, float]:
    values = {key: get_number(base, key) for key in BRIDGE_KEYS}
    for key, value in values.items():
        if value < 0:
            raise ModelError(f"{key} must be a non-negative asset/claim amount, not a signed bridge entry")
    return values


def bridge_sum(values: dict[str, float]) -> float:
    return values["cash"] + values["cross_holdings"] - sum(values[k] for k in BRIDGE_KEYS[2:])


def reject_unknown(mapping: dict[str, Any], allowed: set[str], label: str) -> None:
    unknown = set(mapping) - allowed - {"notes"}
    if unknown:
        raise ModelError(f"unknown {label} fields: {', '.join(sorted(unknown))}")


def solve_bisection(value_function, target: float, low: float, high: float, tolerance: float = 1e-7) -> dict[str, float]:
    """Solve a continuous monotonic valuation driver, with bracket/residual checks."""
    target, low, high = (as_number(v, "reverse solver input") for v in (target, low, high))
    tolerance = as_number(tolerance, "reverse solver tolerance")
    if low >= high or tolerance <= 0:
        raise ModelError("reverse solver needs low < high and positive tolerance")
    def residual(x):
        return as_number(value_function(x), "reverse valuation") - target
    left, right = residual(low), residual(high)
    for x, error in ((low, left), (high, right)):
        if abs(error) <= tolerance:
            return {"driver": x, "value": target + error, "residual": error}
    if (left > 0) == (right > 0):
        raise ModelError("target is not bracketed; no solution established within the supplied driver bounds")
    for _ in range(100):
        mid = (low + high) / 2
        error = residual(mid)
        if abs(error) <= tolerance:
            return {"driver": mid, "value": target + error, "residual": error}
        if (error > 0) == (left > 0):
            low, left = mid, error
        else:
            high = mid
    raise ModelError("reverse solver did not converge to the required value residual")


def as_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ModelError(f"{label} must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise ModelError(f"{label} must be finite")
    return number


def get_number(mapping: dict[str, Any], key: str, default: float = 0.0) -> float:
    return as_number(mapping.get(key, default), key)


def expand(value: Any, years: int, label: str) -> list[float]:
    if isinstance(value, list):
        if len(value) != years:
            raise ModelError(f"{label} must contain {years} values")
        return [as_number(item, f"{label}[{index}]") for index, item in enumerate(value)]
    scalar = as_number(value, label)
    return [scalar] * years


def after_tax_ebit(ebit: float, tax_rate: float, nol: float, utilization: float = 1.0) -> tuple[float, float, float]:
    if ebit <= 0:
        return ebit, nol - ebit, 0.0
    used = min(nol, ebit * utilization)
    taxable_ebit = ebit - used
    taxes = taxable_ebit * tax_rate
    return ebit - taxes, nol - used, taxes


def clean(value: Any) -> Any:
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ModelError("calculation overflowed or produced a non-finite result")
        return round(value, 10)
    if isinstance(value, list):
        return [clean(item) for item in value]
    if isinstance(value, dict):
        return {key: clean(item) for key, item in value.items()}
    return value


def value_scenario(data: dict[str, Any], scenario: dict[str, Any], include_sensitivity: bool = True) -> dict[str, Any]:
    reject_unknown(scenario, {"name", "forecast", "terminal", "failure"}, "scenario")
    base = data.get("base")
    if not isinstance(base, dict):
        raise ModelError("base must be an object")
    forecast = scenario.get("forecast")
    terminal = scenario.get("terminal")
    if not isinstance(forecast, dict) or not isinstance(terminal, dict):
        raise ModelError("each scenario requires forecast and terminal objects")
    reject_unknown(base, set(BRIDGE_KEYS) | {"revenue", "shares", "nol_carryforward"}, "base")
    reject_unknown(forecast, {"revenue_growth", "ebit_margin", "tax_rate", "sales_to_capital", "cost_of_capital", "minimum_reinvestment", "reinvestment_lag_years", "nol_utilization_limit", "capital_release_fraction"}, "forecast")
    reject_unknown(terminal, {"growth", "cost_of_capital", "return_on_invested_capital"}, "terminal")

    growth_raw = forecast.get("revenue_growth")
    if not isinstance(growth_raw, list) or not growth_raw:
        raise ModelError("forecast.revenue_growth must be a non-empty array")
    years = len(growth_raw)
    if years > 30:
        raise ModelError("forecast horizon cannot exceed 30 years")

    growth = expand(growth_raw, years, "revenue_growth")
    margins = expand(forecast.get("ebit_margin"), years, "ebit_margin")
    tax_rates = expand(forecast.get("tax_rate"), years, "tax_rate")
    sales_to_capital = expand(forecast.get("sales_to_capital"), years, "sales_to_capital")
    costs_of_capital = expand(forecast.get("cost_of_capital"), years, "cost_of_capital")
    nol_limits = expand(forecast.get("nol_utilization_limit", 1.0), years, "nol_utilization_limit")
    release = get_number(forecast, "capital_release_fraction", 1.0)
    if not 0 <= release <= 1:
        raise ModelError("capital_release_fraction must be between 0 and 1")
    minimum_reinvestment_raw = forecast.get("minimum_reinvestment")
    minimum_reinvestment = (
        expand(minimum_reinvestment_raw, years, "minimum_reinvestment")
        if minimum_reinvestment_raw is not None
        else [float("-inf")] * years
    )
    lag = as_number(forecast.get("reinvestment_lag_years", 1), "reinvestment_lag_years")
    if lag not in (0, 1):
        raise ModelError("reinvestment_lag_years must be 0 or 1")

    for index, rate in enumerate(growth):
        if rate <= -1:
            raise ModelError(f"revenue_growth[{index}] must be greater than -1")
    for index, rate in enumerate(tax_rates):
        if not 0 <= rate <= 1:
            raise ModelError(f"tax_rate[{index}] must be between 0 and 1")
    if any(not 0 <= limit <= 1 for limit in nol_limits):
        raise ModelError("nol_utilization_limit must be between 0 and 1")
    for index, ratio in enumerate(sales_to_capital):
        if ratio <= 0:
            raise ModelError(f"sales_to_capital[{index}] must be positive")
    for index, rate in enumerate(costs_of_capital):
        if rate <= -1:
            raise ModelError(f"cost_of_capital[{index}] must be greater than -1")
    for index, amount in enumerate(minimum_reinvestment):
        if amount != float("-inf") and amount < 0:
            raise ModelError(f"minimum_reinvestment[{index}] cannot be negative")

    base_revenue = required_number(base, "revenue")
    shares = required_number(base, "shares")
    if base_revenue < 0:
        raise ModelError("base.revenue cannot be negative")
    if shares <= 0:
        raise ModelError("base.shares must be positive")

    terminal_growth = required_number(terminal, "growth")
    terminal_wacc = required_number(terminal, "cost_of_capital")
    stable_roic = get_number(terminal, "return_on_invested_capital", terminal_wacc)
    if terminal_growth <= -1:
        raise ModelError("terminal.growth must be greater than -1")
    if terminal_wacc <= terminal_growth:
        raise ModelError("terminal.cost_of_capital must exceed terminal.growth")
    if terminal_wacc <= 0 or stable_roic <= 0:
        raise ModelError("terminal WACC and ROIC must be positive")
    if margins[-1] <= 0:
        raise ModelError("a perpetual operating business needs positive terminal EBIT; use a finite-life model instead")
    if margins[-1] > 1:
        raise ModelError("terminal EBIT margin cannot exceed 100%; check units and consolidation scope")
    if terminal_growth > stable_roic:
        raise ModelError("terminal growth requires more than 100% reinvestment; use a transition/finite model")

    failure = scenario.get("failure", {})
    if not isinstance(failure, dict):
        raise ModelError("failure must be an object")
    reject_unknown(failure, {"probability", "proceeds", "proceeds_basis", "year", "discount_rate", "equity_bridge"}, "failure")
    failure_probability = get_number(failure, "probability")
    failure_proceeds = get_number(failure, "proceeds")
    if not 0 <= failure_probability <= 1:
        raise ModelError("failure.probability must be between 0 and 1")
    if failure_proceeds < 0:
        raise ModelError("failure.proceeds cannot be negative")
    proceeds_basis = failure.get("proceeds_basis", "present_value")
    if proceeds_basis not in ("present_value", "future_value"):
        raise ModelError("failure.proceeds_basis must be present_value or future_value")
    if proceeds_basis == "future_value":
        recovery_year = required_number(failure, "year")
        recovery_rate = required_number(failure, "discount_rate")
        if recovery_year < 0 or recovery_rate <= -1:
            raise ModelError("failure year must be non-negative and discount_rate greater than -1")
        failure_proceeds /= (1 + recovery_rate) ** recovery_year

    revenues = [base_revenue]
    for rate in growth:
        revenues.append(revenues[-1] * (1 + rate))
    terminal_revenue = revenues[-1] * (1 + terminal_growth)

    cumulative_discount = 1.0
    explicit_pv = 0.0
    nol = get_number(base, "nol_carryforward")
    if nol < 0:
        raise ModelError("base.nol_carryforward cannot be negative")
    rows: list[dict[str, Any]] = []

    for index in range(years):
        year = index + 1
        revenue = revenues[year]
        ebit = revenue * margins[index]
        nopat, nol, taxes = after_tax_ebit(ebit, tax_rates[index], nol, nol_limits[index])
        if lag == 1:
            next_revenue = revenues[year + 1] if year < years else terminal_revenue
            growth_reinvestment = (next_revenue - revenue) / sales_to_capital[index]
        else:
            growth_reinvestment = (revenue - revenues[year - 1]) / sales_to_capital[index]
        if growth_reinvestment < 0:
            growth_reinvestment *= release
        reinvestment_floor = minimum_reinvestment[index]
        reinvestment = max(growth_reinvestment, reinvestment_floor)
        fcff = nopat - reinvestment
        cumulative_discount *= 1 + costs_of_capital[index]
        present_value = fcff / cumulative_discount
        explicit_pv += present_value
        rows.append(
            {
                "year": year,
                "revenue": revenue,
                "revenue_growth": growth[index],
                "ebit_margin": margins[index],
                "ebit": ebit,
                "tax_rate": tax_rates[index],
                "cash_taxes": taxes,
                "nopat": nopat,
                "nol_carryforward": nol,
                "sales_to_capital": sales_to_capital[index],
                "growth_reinvestment": growth_reinvestment,
                "minimum_reinvestment": None if reinvestment_floor == float("-inf") else reinvestment_floor,
                "reinvestment": reinvestment,
                "fcff": fcff,
                "cost_of_capital": costs_of_capital[index],
                "cumulative_discount_factor": cumulative_discount,
                "present_value": present_value,
            }
        )

    terminal_ebit = terminal_revenue * margins[-1]
    terminal_nopat = terminal_ebit * (1 - tax_rates[-1]) if terminal_ebit > 0 else terminal_ebit
    stable_reinvestment_rate = terminal_growth / stable_roic if terminal_growth > 0 else 0.0
    terminal_reinvestment = terminal_nopat * stable_reinvestment_rate
    terminal_fcff = terminal_nopat - terminal_reinvestment
    terminal_value = terminal_fcff / (terminal_wacc - terminal_growth)
    terminal_pv = terminal_value / cumulative_discount
    going_concern_value = explicit_pv + terminal_pv
    adjusted_operating_value = (
        going_concern_value * (1 - failure_probability) + failure_proceeds * failure_probability
    )

    values = bridge_values(base)
    cash, cross_holdings, debt, minority_interest, other_claims, option_value = (values[k] for k in BRIDGE_KEYS)
    bridge_net = bridge_sum(values)
    failure_bridge = failure.get("equity_bridge", values)
    if not isinstance(failure_bridge, dict):
        raise ModelError("failure.equity_bridge must be an object with present-value assets and claims")
    reject_unknown(failure_bridge, set(BRIDGE_KEYS), "failure.equity_bridge")
    if "equity_bridge" in failure and not set(BRIDGE_KEYS).issubset(failure_bridge):
        raise ModelError("failure.equity_bridge must explicitly provide all six bridge fields")
    failure_values = bridge_values(failure_bridge)
    failure_bridge_net = bridge_sum(failure_values)
    expected_bridge = {key: (1 - failure_probability) * values[key] + failure_probability * failure_values[key] for key in BRIDGE_KEYS}
    raw_going_equity = going_concern_value + bridge_net
    raw_failure_equity = failure_proceeds + failure_bridge_net
    raw_equity_value = (1 - failure_probability) * raw_going_equity + failure_probability * raw_failure_equity
    common_equity_value = (1 - failure_probability) * max(0, raw_going_equity) + failure_probability * max(0, raw_failure_equity)
    value_per_share = common_equity_value / shares
    terminal_share = terminal_pv / going_concern_value if going_concern_value else 0.0

    warnings: list[str] = []
    riskfree_rate = required_number(data, "riskfree_rate")
    if terminal_growth > riskfree_rate:
        warnings.append("Terminal growth exceeds the valuation-currency riskfree rate.")
    if stable_reinvestment_rate > 1:
        warnings.append("Stable growth requires reinvestment above 100% of terminal NOPAT.")
    if terminal_share > 0.85:
        warnings.append("More than 85% of going-concern operating value comes from terminal value.")
    if raw_equity_value < 0:
        warnings.append("Expected raw equity is negative; limited liability is applied separately in each outcome.")
    if failure_probability > 0:
        warnings.append("Failure is a two-state approximation, not a financing/solvency model; do not probability-haircut the going-concern forecast again.")
        if "equity_bridge" not in failure:
            warnings.append("Failure reuses the going-concern balance-sheet bridge; supply a recovery-state bridge if cash/claims change.")
        if "proceeds_basis" not in failure:
            warnings.append("Legacy failure proceeds interpreted as present value. Explicitly label recovery timing.")
    if any(r["growth_reinvestment"] < 0 for r in rows) and "capital_release_fraction" not in forecast:
        warnings.append("Decline assumes full capital release. Verify realizable disposals or set capital_release_fraction to zero.")
    if terminal_growth < 0:
        warnings.append("Negative terminal growth uses zero net reinvestment, not perpetual asset-sale proceeds; validate with a finite runoff model.")
    if any(r <= 0 for r in costs_of_capital):
        warnings.append("Non-positive explicit nominal WACC needs special justification.")
    if nol > 0:
        warnings.append("NOL remains at the terminal date; the perpetual cashflow uses the marginal tax rate conservatively.")
    if abs(margins[-1]) > 1:
        warnings.append("Terminal EBIT margin exceeds 100% in absolute value.")
    if stable_roic - terminal_wacc > 0.05:
        warnings.append("Stable ROIC exceeds stable WACC by more than 5 percentage points; document the durable moat.")

    sensitivity_wacc = [terminal_wacc + delta for delta in (-0.01, -0.005, 0.0, 0.005, 0.01)]
    sensitivity_growth = [terminal_growth + delta for delta in (-0.01, -0.005, 0.0, 0.005, 0.01)]
    sensitivity_rows = []
    if include_sensitivity:
        for test_growth in sensitivity_growth:
            cell_values = []
            for test_wacc in sensitivity_wacc:
                test_scenario = copy.deepcopy(scenario)
                test_scenario["terminal"].update(growth=test_growth, cost_of_capital=test_wacc)
                try:
                    cell = value_scenario(data, test_scenario, False)["equity_bridge"]["value_per_share"]
                except ModelError:
                    cell = None
                cell_values.append(cell)
            sensitivity_rows.append({"terminal_growth": test_growth, "value_per_share": cell_values})

    result = {
        "name": str(scenario.get("name", "Scenario")),
        "forecast": rows,
        "terminal": {
            "revenue": terminal_revenue,
            "ebit": terminal_ebit,
            "nopat": terminal_nopat,
            "growth": terminal_growth,
            "cost_of_capital": terminal_wacc,
            "return_on_invested_capital": stable_roic,
            "reinvestment_rate": stable_reinvestment_rate,
            "reinvestment": terminal_reinvestment,
            "fcff": terminal_fcff,
            "terminal_value": terminal_value,
            "present_value": terminal_pv,
            "share_of_going_concern_value": terminal_share,
        },
        "operating_value": {
            "explicit_fcff_present_value": explicit_pv,
            "going_concern": going_concern_value,
            "failure_probability": failure_probability,
            "failure_proceeds": failure_proceeds,
            "probability_adjusted": adjusted_operating_value,
        },
        "equity_bridge": {
            "operating_value": adjusted_operating_value,
            "cash": expected_bridge["cash"],
            "cross_holdings": expected_bridge["cross_holdings"],
            "debt": -expected_bridge["debt"],
            "minority_interest": -expected_bridge["minority_interest"],
            "other_claims": -expected_bridge["other_claims"],
            "option_value": -expected_bridge["option_value"],
            "component_basis": "probability-weighted present-value assets and claims",
            "going_concern_bridge": values,
            "failure_bridge": failure_values,
            "raw_equity_value": raw_equity_value,
            "going_concern_raw_equity": raw_going_equity,
            "failure_raw_equity": raw_failure_equity,
            "failure_bridge_net": failure_bridge_net,
            "limited_liability_adjustment": common_equity_value - raw_equity_value,
            "common_equity_value": common_equity_value,
            "shares": shares,
            "value_per_share": value_per_share,
        },
        "sensitivity": {
            "scope": "terminal WACC and growth; explicit WACC path fixed; lagged reinvestment recomputed",
            "terminal_cost_of_capital": sensitivity_wacc,
            "rows": sensitivity_rows,
        },
        "diagnostics": warnings,
    }
    current_price = data.get("current_price")
    if current_price is not None:
        price = as_number(current_price, "current_price")
        if price <= 0:
            raise ModelError("current_price must be positive")
        result["market_comparison"] = {
            "current_price": price,
            "value_to_price": value_per_share / price,
            "upside_downside": value_per_share / price - 1,
        }
    return result


def run(data: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ModelError("input root must be a JSON object")
    reject_unknown(data, {"company", "valuation_date", "currency", "units", "base", "riskfree_rate", "scenarios", "sources", "current_price"}, "root")
    required_labels = ("company", "valuation_date", "currency", "units")
    missing = [label for label in required_labels if not data.get(label)]
    if missing:
        raise ModelError(f"missing required labels: {', '.join(missing)}")
    if any(not isinstance(data[label], str) for label in required_labels):
        raise ModelError("company, valuation_date, currency and units must be strings")
    try:
        parsed_date = datetime.date.fromisoformat(data["valuation_date"])
        if parsed_date.isoformat() != data["valuation_date"]:
            raise ValueError("noncanonical date")
    except ValueError as exc:
        raise ModelError("valuation_date must be YYYY-MM-DD") from exc
    required_number(data, "riskfree_rate")
    scenarios = data.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        raise ModelError("scenarios must be a non-empty array")
    results = []
    for index, scenario in enumerate(scenarios):
        if not isinstance(scenario, dict):
            raise ModelError(f"scenarios[{index}] must be an object")
        results.append(value_scenario(data, scenario))
    return {
        "model": "Damodaran-style FCFF",
        "model_version": MODEL_VERSION,
        "company": data["company"],
        "valuation_date": data["valuation_date"],
        "currency": data["currency"],
        "units": data["units"],
        "sources": data.get("sources", []),
        "scenario_results": results,
    }


def scenario_by_name(data: dict[str, Any], name: str) -> dict[str, Any]:
    for scenario in data["scenarios"]:
        if str(scenario.get("name", "")).lower() == name.lower():
            return scenario
    raise ModelError(f"scenario not found: {name}")


def driver_value(scenario: dict[str, Any], driver: str) -> float:
    if driver == "terminal.growth":
        return required_number(scenario["terminal"], "growth")
    if driver == "ebit_margin":
        margin = scenario["forecast"]["ebit_margin"]
        return as_number(margin[-1] if isinstance(margin, list) else margin, "ebit_margin")
    if driver == "revenue_growth":
        return as_number(scenario["forecast"]["revenue_growth"][0], "revenue_growth")
    raise ModelError("driver must be terminal.growth, ebit_margin, or revenue_growth")


def set_driver(scenario: dict[str, Any], driver: str, value: float) -> None:
    if driver == "terminal.growth":
        scenario["terminal"]["growth"] = value
        return
    if driver == "ebit_margin":
        margin = scenario["forecast"]["ebit_margin"]
        scenario["forecast"]["ebit_margin"] = [value] * len(margin) if isinstance(margin, list) else value
        return
    if driver == "revenue_growth":
        growth = list(scenario["forecast"]["revenue_growth"])
        shift = value - growth[0]
        scenario["forecast"]["revenue_growth"] = [rate + shift for rate in growth]
        return
    raise ModelError("driver must be terminal.growth, ebit_margin, or revenue_growth")


def reverse(data: dict[str, Any], price: float, driver: str, scenario_name: str, low: float, high: float) -> dict[str, Any]:
    if price <= 0:
        raise ModelError("reverse price must be positive")
    trial = copy.deepcopy(data)

    def value_at(candidate: float) -> float:
        current = copy.deepcopy(trial)
        set_driver(scenario_by_name(current, scenario_name), driver, candidate)
        result = run(current)
        for scenario in result["scenario_results"]:
            if str(scenario.get("name", "")).lower() == scenario_name.lower():
                return float(scenario["equity_bridge"]["value_per_share"])
        raise ModelError(f"scenario not found: {scenario_name}")

    solved = solve_bisection(value_at, price, low, high, tolerance=1e-4)
    recovered = value_at(solved["driver"])
    return {
        "price": price,
        "scenario": scenario_name,
        "driver": driver,
        "implied": solved["driver"],
        "recovered_price": recovered,
        "residual": recovered - price,
        "base_driver": driver_value(scenario_by_name(data, scenario_name), driver),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Path to the valuation JSON file")
    parser.add_argument("--compact", action="store_true", help="Print compact JSON")
    parser.add_argument("--reverse", type=float, help="Solve a driver that reprices the model to this share price")
    parser.add_argument("--driver", default="revenue_growth", help="terminal.growth, ebit_margin, or revenue_growth")
    parser.add_argument("--scenario", default="Base", help="Scenario name used by --reverse")
    parser.add_argument("--low", type=float, default=None, help="Lower bound for the reverse driver")
    parser.add_argument("--high", type=float, default=None, help="Upper bound for the reverse driver")
    args = parser.parse_args()
    try:
        data = json.loads(args.input.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ModelError("input root must be a JSON object")
        output = clean(run(data))
        if args.reverse is not None:
            defaults = {
                "terminal.growth": (-0.01, 0.04),
                "ebit_margin": (0.05, 0.40),
                "revenue_growth": (-0.05, 0.20),
            }
            low, high = defaults.get(args.driver, (-0.2, 0.2))
            output["reverse"] = clean(reverse(
                data,
                args.reverse,
                args.driver,
                args.scenario,
                args.low if args.low is not None else low,
                args.high if args.high is not None else high,
            ))
        json.dump(output, sys.stdout, indent=None if args.compact else 2, ensure_ascii=True)
        sys.stdout.write("\n")
        return 0
    except (OSError, json.JSONDecodeError, ModelError, OverflowError, ZeroDivisionError) as exc:
        print(f"valuation error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
