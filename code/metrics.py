"""Deterministic same-delivery metrics, explicit uncertainty, and exact quality gates."""
from datetime import date
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from models import dec, number


def meets(numerator, denominator, operator, limit):
    if operator not in {"<=", ">="}:
        raise ValueError("Unsupported operator")
    if numerator is None or denominator is None or denominator <= 0:
        return None
    left, right = dec(numerator) * 100, dec(limit) * dec(denominator)
    return left <= right if operator == "<=" else left >= right


def report_status(report, field, cutoff, delivery=None):
    if report is None:
        return "unavailable"
    if report[field] is None:
        return "pending" if report.get("settles_on") else "unavailable"
    if "partial" in (report.get("measurement_definition") or "").lower():
        return "partial_window"
    if report.get("settles_on") and report["settles_on"] > cutoff:
        return "pending"
    if field == "numerator":
        if not report.get("denominator"):
            return "unavailable"
        if delivery and (date.fromisoformat(cutoff) - date.fromisoformat(delivery["delivery_date"])).days < report["window_days"]:
            return "partial_window"
    return "confirmed"


def combined_status(statuses):
    for status in ("unavailable", "pending", "partial_window"):
        if status in statuses:
            return status
    return "confirmed" if statuses else "unavailable"


def calculate(request, deliveries, outcomes, secondary):
    """Pool distinct deliveries only; callers select latest snapshots first.

    Mixed measurement definitions or review windows are conservatively withheld.
    A count stays null if any member is missing/pending, avoiding partial-cohort CPA.
    """
    if len({d["delivery_id"] for d in deliveries}) != len(deliveries):
        raise ValueError("Duplicate delivery in aggregate")
    out = {r["delivery_id"]: r for r in outcomes if r["event"] == request.success_event and r["stage"] == "outcome"}
    sec = {r["delivery_id"]: r for r in secondary if r["metric"] == request.secondary_metric}
    if len(out) != sum(r["event"] == request.success_event and r["stage"] == "outcome" for r in outcomes):
        raise ValueError("Unselected outcome snapshots")
    if len(sec) != sum(r["metric"] == request.secondary_metric for r in secondary):
        raise ValueError("Unselected secondary snapshots")
    spend = sum((dec(d["spend_usd"]) for d in deliveries), Decimal(0))
    os = combined_status([report_status(out.get(d["delivery_id"]), "count", request.as_of, d) for d in deliveries])
    ss = combined_status([report_status(sec.get(d["delivery_id"]), "numerator", request.as_of, d) for d in deliveries])
    definitions = {out[d["delivery_id"]].get("measurement_definition") for d in deliveries if d["delivery_id"] in out}
    windows = {sec[d["delivery_id"]]["window_days"] for d in deliveries if d["delivery_id"] in sec}
    if len(definitions) > 1:
        os = "unavailable"
    if len(windows) > 1:
        ss = "unavailable"
    count = sum(out[d["delivery_id"]]["count"] for d in deliveries) if os == "confirmed" else None
    numerator = sum(sec[d["delivery_id"]]["numerator"] for d in deliveries) if ss == "confirmed" else None
    denominators = [sec.get(d["delivery_id"], {}).get("denominator") for d in deliveries]
    denominator = sum(denominators) if denominators and all(v is not None for v in denominators) else None
    rate = dec(numerator) * 100 / dec(denominator) if numerator is not None and denominator else None
    passed = meets(numerator, denominator, request.secondary_operator, request.secondary_limit_pct) if ss == "confirmed" else None
    cpa = spend / dec(count) if count else None
    efficiency = dec(count) / spend if count is not None and spend > 0 else None
    unit_value = request.outcome_value_usd
    net = dec(count) * (unit_value - (request.incentive_cost_usd or 0)) - spend if count is not None and unit_value is not None else None
    value = {"cost_per_outcome": cpa, "max_confirmed_outcomes": count, "net_value": net}[request.objective]
    primary_status = os if value is not None else ("unavailable" if os == "confirmed" else os)
    primary = {"name": request.objective, "value": number(value),
               "unit": "outcomes" if request.objective == "max_confirmed_outcomes" else "USD",
               "status": primary_status, "spend_usd": number(spend), "qualifying_outcomes": count,
               "qualifying_outcomes_status": os, "success_event": request.success_event,
               "cost_per_outcome_usd": number(cpa), "outcomes_per_100_usd": number(efficiency * 100) if efficiency is not None else None,
               "net_contribution_per_ad_dollar": number(net / spend) if net is not None and spend > 0 else None}
    sm = {"name": request.secondary_metric, "value": number(rate), "unit": "percent", "status": ss,
          "operator": request.secondary_operator, "limit": number(request.secondary_limit_pct), "meets_limit": passed,
          "numerator": numerator, "denominator": denominator, "window_days": sorted(windows),
          "percentage_point_cushion": number(request.secondary_limit_pct - rate if request.secondary_operator == "<=" else rate - request.secondary_limit_pct) if rate is not None else None}
    if denominator and ss == "confirmed":
        threshold = request.secondary_limit_pct * dec(denominator) / 100
        sm["maximum_numerator" if request.secondary_operator == "<=" else "minimum_numerator"] = int(threshold.to_integral_value(rounding=ROUND_FLOOR if request.secondary_operator == "<=" else ROUND_CEILING))
    ids = [d["delivery_id"] for d in deliveries]
    refs = [r["report_id"] for r in (*out.values(), *sec.values()) if r["delivery_id"] in ids]
    score = net / spend if request.objective == "net_value" and net is not None and spend > 0 else efficiency if request.objective != "net_value" else None
    return {"primary": primary, "secondary": sm, "delivery_ids": ids, "source_ids": refs,
            "score": score, "cpa": cpa, "efficiency": efficiency}
