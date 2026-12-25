"""Cross-sectional alpha ranking after classification and valuation.

The score is a research triage, not a forecast or a trade instruction.
It prefers cash yields versus a hurdle rate, reverse-DCF growth gaps,
and peer-relative cheapness over raw DCF upside. Low discount rates,
terminal-heavy models, and peak-cycle cash yields are penalised.
"""
import csv, math
from datetime import date
from pathlib import Path

O = Path(__file__).resolve().parent
W = O.parent / "work"
FIELDS = (
    "alpha alpha_score alpha_rank alpha_bucket alpha_reason cycle_trap wacc_floored "
    "hurdle fcf_spread earn_yield earn_spread rel_value value_gap expected_return "
    "excess_return implied_g growth_gap implied_note recent_filing"
).split()


def num(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
    return value if math.isfinite(value) else None


def clip(value, lo, hi):
    return max(lo, min(hi, value))


def percentile(values, x, higher=True):
    usable = [v for v in values if v is not None]
    if x is None or len(usable) < 5:
        return None
    rank = sum(v < x for v in usable) + 0.5 * sum(v == x for v in usable)
    pct = rank / len(usable)
    return pct if higher else 1 - pct


def hurdle_rate(row):
    rf = num(row.get("rf"))
    wacc = num(row.get("wacc"))
    ke = num(row.get("ke"))
    model_w = num((row.get("model") or {}).get("w"))
    floor = (rf + 0.03) if rf is not None else 0.07
    if row.get("sector") in ("Financials", "Financial Services", "Finance") or row.get("bank"):
        base = ke if ke is not None else 0.09
    else:
        base = model_w if model_w is not None else wacc if wacc is not None else ke if ke is not None else 0.09
    return max(base, floor, 0.06)


def recent_filing(row, days=45):
    asof = row.get("date")
    events = row.get("events") or []
    if not asof or not events:
        return False
    try:
        end = date.fromisoformat(asof)
    except ValueError:
        return False
    for event in events:
        try:
            filed = date.fromisoformat(event.get("date", ""))
        except ValueError:
            continue
        if 0 <= (end - filed).days <= days:
            return True
    return False


def peer_key(row):
    industry = (row.get("industry") or "").strip()
    if industry:
        return row.get("market"), "industry", industry
    return row.get("market"), "sector", row.get("sector") or ""


def relative_cheapness(rows):
    groups = {}
    for row in rows:
        groups.setdefault(peer_key(row), []).append(row)
        groups.setdefault((row.get("market"), "sector", row.get("sector") or ""), []).append(row)
    for row in rows:
        peers = groups.get(peer_key(row), [])
        if len(peers) < 5:
            peers = groups.get((row.get("market"), "sector", row.get("sector") or ""), [])
        fcf = percentile([num(p.get("fcf_yield")) for p in peers], num(row.get("fcf_yield")), True)
        pe = num(row.get("pe"))
        pe_pct = percentile(
            [num(p.get("pe")) for p in peers if (num(p.get("pe")) or 0) > 0],
            pe if pe and pe > 0 else None,
            False,
        )
        parts = [v for v in (fcf, pe_pct) if v is not None]
        row["rel_value"] = sum(parts) / len(parts) if parts else None


def cash_metrics(row):
    hurdle = hurdle_rate(row)
    fcf = num(row.get("fcf_yield"))
    pe = num(row.get("pe"))
    earn = 1 / pe if pe and pe > 0 else None
    financial = row.get("sector") in ("Financials", "Financial Services", "Finance") or row.get("bank")
    fcf_spread = None if financial or fcf is None else fcf - hurdle
    earn_spread = None if earn is None else earn - hurdle
    growth = num(row.get("sales_growth_5y"))
    if growth is None:
        growth = num((row.get("model") or {}).get("historical"))
    expected = None if fcf is None else fcf + clip(growth or 0, -0.02, 0.08)
    row.update(
        hurdle=hurdle,
        fcf_spread=fcf_spread,
        earn_yield=earn,
        earn_spread=earn_spread,
        expected_return=expected,
        excess_return=None if expected is None else expected - hurdle,
        wacc_floored=bool(row.get("wacc_floored")),
        recent_filing=recent_filing(row),
    )


def value_gap(row):
    mos = num(row.get("mos"))
    blue = num(row.get("blue_mos"))
    gap = mos if mos is not None else blue
    if gap is None:
        return None
    if (num(row.get("terminal_weight")) or 0) > 0.85:
        gap *= 0.5
    if row.get("wacc_floored"):
        gap *= 0.6
    return gap


def cycle_trap(row):
    if row.get("cycle") != "high":
        return False
    margin = num(row.get("op_margin"))
    mid = num(row.get("median_margin"))
    fcf = num(row.get("fcf_yield"))
    peak_margin = margin is not None and mid is not None and mid > 0 and margin >= mid
    rich_cash = fcf is not None and fcf >= 0.08
    return bool(peak_margin or rich_cash)


def score_row(row):
    parts = {}
    spread = num(row.get("fcf_spread"))
    earn_spread = num(row.get("earn_spread"))
    cash = spread if spread is not None else earn_spread
    if cash is not None:
        parts["现金收益率差"] = clip(cash / 0.08, 0, 1) * 28
    gap = num(row.get("value_gap"))
    if gap is not None:
        parts["估值缺口"] = clip(gap / 0.30, 0, 1) * 18
    growth_gap = num(row.get("growth_gap"))
    if growth_gap is not None:
        gap = growth_gap * (0.5 if row.get("wacc_floored") else 1)
        parts["隐含增长差"] = clip(gap / 0.08, 0, 1) * 16
    rel = num(row.get("rel_value"))
    if rel is not None:
        parts["同行相对便宜"] = clip(rel, 0, 1) * 12
    quality = 0
    cap_spread = num(row.get("spread") if not row.get("bank") else row.get("equity_spread"))
    if cap_spread is not None:
        quality += clip(cap_spread / 0.10, 0, 1) * 8
    if num(row.get("score")) is not None:
        quality += clip(num(row.get("score")) / 100, 0, 1) * 6
    fcf_years = num(row.get("fcf_years")) or 0
    if fcf_years:
        quality += clip((num(row.get("positive_fcf")) or 0) / fcf_years, 0, 1) * 4
    parts["质量"] = quality
    catalyst = 0
    dd = num(row.get("dd52"))
    if dd is not None:
        catalyst += clip(-dd / 0.30, 0, 1) * 8
    if row.get("group") == "困境反转":
        ratio = num(row.get("margin_ratio"))
        catalyst += 6 if ratio is None else clip(1 - ratio, 0, 0.5) / 0.5 * 6
    if row.get("recent_filing"):
        catalyst += 2
    r30, r90 = num(row.get("r30")), num(row.get("r90"))
    if r30 is not None and r90 is not None and r90 <= -0.15 and r30 > r90:
        catalyst += 2
    parts["催化"] = min(16, catalyst)
    penalty = 0
    reasons = []
    if row.get("cycle_trap"):
        penalty += 18
        reasons.append("高周期且利润或现金收益率偏高，先按中周期利润复核")
    if row.get("wacc_floored"):
        penalty += 8
        reasons.append("折现率贴近永续增速，DCF 上行需打折看")
    if (num(row.get("terminal_weight")) or 0) > 0.85:
        penalty += 6
        reasons.append("终值占比超过 85%")
    leverage = num(row.get("debt_equity"))
    if leverage is not None and leverage > 1.5:
        penalty += 5
        reasons.append("杠杆偏高")
    if row.get("group") == "待核验" and not row.get("blue_qualified"):
        penalty += 8
    score = clip(sum(parts.values()) - penalty, 0, 100)
    return round(score, 1), {k: round(v, 1) for k, v in parts.items()}, reasons


def bucket(row):
    if row.get("cycle_trap"):
        return "周期陷阱观察"
    if row.get("group") == "困境反转" and (
        (num(row.get("fcf_spread")) or -1) >= 0 or (num(row.get("value_gap")) or -1) >= 0.10
    ):
        return "困境反转"
    if row.get("blue_discount"):
        return "蓝筹折价"
    if row.get("quality_pool") and (
        (num(row.get("value_gap")) or -1) >= 0.10
        or (num(row.get("fcf_spread")) or -1) >= 0.02
        or (num(row.get("growth_gap")) or -1) >= 0.03
    ):
        return "错价复利"
    if (num(row.get("fcf_spread")) or -1) >= 0.03 and (num(row.get("spread")) or -1) > 0.05 and row.get("cycle") != "high":
        return "现金便宜"
    if (num(row.get("rel_value")) or 0) >= 0.75 and (num(row.get("score")) or 0) >= 70:
        return "同行便宜"
    return ""


def thesis(row, penalties):
    bits = []
    if row.get("alpha_bucket"):
        bits.append(row["alpha_bucket"])
    if num(row.get("fcf_spread")) is not None:
        bits.append(f"FCF 收益率相对门槛 {row['fcf_spread']*100:.1f} 个百分点")
    if num(row.get("growth_gap")) is not None:
        bits.append(f"历史增速高于隐含增速 {row['growth_gap']*100:.1f} 个百分点")
    if num(row.get("value_gap")) is not None:
        bits.append(f"折价后估值缺口 {row['value_gap']*100:.1f}%")
    if num(row.get("rel_value")) is not None:
        bits.append(f"同行便宜分位 {row['rel_value']*100:.0f}%")
    bits.extend(penalties)
    if row.get("implied_note"):
        bits.append(row["implied_note"])
    return "；".join(bits) if bits else "证据不足，仅保留观察"


def eligible(row):
    if row.get("cycle_trap"):
        return False
    quality = row.get("quality_pool") or row.get("group") == "困境反转"
    blue = row.get("blue_qualified") and row.get("blue_discount") and (
        (num(row.get("spread")) or num(row.get("equity_spread")) or -1) > 0
    )
    cash = (num(row.get("fcf_spread")) or -1) >= 0.015 or (num(row.get("earn_spread")) or -1) >= 0.02
    value = (num(row.get("value_gap")) or -1) >= 0.10 and (num(row.get("rel_value")) or 0) >= 0.55
    growth = (
        (num(row.get("growth_gap")) or -1) >= 0.025
        and not row.get("wacc_floored")
        and (cash or (num(row.get("fcf_yield")) or 0) >= (num(row.get("hurdle")) or 1) or (num(row.get("rel_value")) or 0) >= 0.50)
    )
    peer = (num(row.get("rel_value")) or 0) >= 0.75
    if row.get("wacc_floored") and not cash:
        value = False
        peer = peer and (num(row.get("fcf_yield")) or 0) >= 0.04
    cheap = cash or value or growth or peer
    return bool((quality or blue) and cheap and (num(row.get("alpha_score")) or 0) >= 50)


def enrich(data):
    for row in data:
        cash_metrics(row)
        row["cycle_trap"] = cycle_trap(row)
        row["value_gap"] = value_gap(row)
        row.setdefault("implied_g", None)
        row.setdefault("growth_gap", None)
        row.setdefault("implied_note", "")
    relative_cheapness(data)
    for row in data:
        score, parts, penalties = score_row(row)
        row["alpha_score"] = score
        row["alpha_parts"] = parts
        row["alpha_bucket"] = bucket(row)
        row["alpha"] = eligible(row)
        row["alpha_reason"] = thesis(row, penalties)
    ranked = sorted((r for r in data if r["alpha"]), key=lambda r: (-r["alpha_score"], r["symbol"]))
    for i, row in enumerate(ranked, 1):
        row["alpha_rank"] = i
    for row in data:
        row.setdefault("alpha_rank", None)
        row.setdefault("alpha", False)
    write_csv(data)
    print(
        "捡垃圾",
        sum(r["alpha"] for r in data),
        {k: sum(r.get("alpha_bucket") == k for r in data) for k in ("错价复利", "困境反转", "现金便宜", "蓝筹折价", "同行便宜", "周期陷阱观察")},
    )
    return data


def write_csv(data):
    path = W / "捡垃圾.csv"
    fields = (
        "alpha_rank alpha date market currency symbol name group alpha_bucket alpha_score price "
        "fcf_yield hurdle fcf_spread earn_yield expected_return excess_return rel_value "
        "dcf mos value_gap implied_g growth_gap terminal_weight wacc_floored cycle_trap "
        "dd52 r30 spread score blue_base blue_mos recent_filing alpha_reason"
    ).split()
    rows = sorted(data, key=lambda r: (r.get("alpha_rank") is None, r.get("alpha_rank") or 10**6, -r["alpha_score"], r["symbol"]))
    labels = {
        "alpha_rank": "排名",
        "alpha": "捡垃圾",
        "alpha_bucket": "路径",
        "alpha_score": "捡垃圾分",
        "alpha_reason": "理由",
    }
    with path.open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out)
        writer.writerow([labels.get(field, field) for field in fields])
        for row in rows:
            writer.writerow([row.get(field, "") for field in fields])


if __name__ == "__main__":
    raise SystemExit("Run through outputs/run.py so classification and valuation are available")
