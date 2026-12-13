"""Narrow, evidence-backed booking rules from structured requests and signed text.

Only explicit forms are recognized. Ambiguous prose leaves the conservative core
unchanged or withholds unsupported discrete spending.
"""
import re
from decimal import Decimal, ROUND_FLOOR
from models import dec, number

AD_TERM = re.compile(r"\$(\d+(?:\.\d+)?)\s+(?:per qualifying (?:unit|order)\s+)?for\s+(ad_\d+)", re.I)
LIMIT_TERM = re.compile(r"contribution(?: is)?\s+\$(\d+(?:\.\d+)?)\s+per qualifying (?:order|unit)", re.I)
MIN_OUTCOMES = re.compile(r"(?:at least|minimum of)\s+(\d+)\s+(?:confirmed|qualifying|retained|fulfilled)\s+(?:outcomes?|orders?|units?|households?)", re.I)


def analyze_terms(request, candidates):
    terms = {aid: dec(value) for value, aid in AD_TERM.findall(request.question)}
    dated = re.search(r"published and effective on\s+(\d{4}-\d{2}-\d{2})", request.question, re.I)
    if dated and dated.group(1) > request.as_of:
        terms = {}
    minimum = MIN_OUTCOMES.search(request.question)
    minimum = int(minimum.group(1)) if minimum else None
    discrete = bool(re.search(r"\b(no partial blocks?|no partial placement|indivisible booking|full.budget alternatives|complete blocks?)\b", request.question, re.I))
    if any(c["limit"] and re.search(r"signed indivisible booking|no partial placement", c["limit"]["reason"], re.I) for c in candidates):
        discrete = True
    for c in candidates:
        limit = c["limit"]
        signed = LIMIT_TERM.search(limit["reason"]) if limit and "signed" in limit["reason"].lower() else None
        c["unit_contribution"] = dec(signed.group(1)) if signed else terms.get(c["ad_variant_id"], request.outcome_value_usd)
        c["unit_contribution_source"] = limit["limit_id"] if signed else ("request.question" if c["ad_variant_id"] in terms else "request.outcome_value_usd")
        if request.objective == "net_value" and c["unit_contribution"] is not None:
            p = c["metric"]["primary"]
            count, spend = p["qualifying_outcomes"], dec(p["spend_usd"])
            if count is not None and spend > 0:
                net = dec(count) * (c["unit_contribution"] - (request.incentive_cost_usd or 0)) - spend
                c["metric"]["score"] = net / spend
                p["value"] = number(net)
                p["status"] = "confirmed"
                p["net_contribution_per_ad_dollar"] = number(net / spend)
                p["unit_contribution_usd"] = number(c["unit_contribution"])
                p["unit_contribution_source"] = c["unit_contribution_source"]
                c["exclusions"] = [e for e in c["exclusions"] if e not in ("Primary metric is unavailable", "No supported positive marginal benefit")]
                if c["metric"]["score"] <= 0:
                    c["exclusions"].append("No supported positive marginal benefit")
        if minimum is not None and (c["metric"]["primary"]["qualifying_outcomes"] or 0) < minimum:
            c["exclusions"].append(f"Fewer than {minimum} confirmed qualifying outcomes")
    return {"discrete": discrete, "minimum_confirmed_outcomes": minimum, "question_ad_terms": {k: number(v) for k,v in terms.items()},
            "question_term_effective_on": dated.group(1) if dated else None}


def allocate_discrete(request, candidates):
    """Choose at most one complete signed block; compare floor-projected outcomes/net."""
    options = []
    question_block = re.search(r"\$(\d+(?:\.\d+)?)\s+block\b", request.question, re.I)
    for c in candidates:
        limit = c["limit"]
        if c["exclusions"]:
            continue
        reason = limit["reason"].lower() if limit else ""
        signed_quote = "signed indivisible booking" in reason or "signed account finance terms" in reason
        if not signed_quote and not question_block:
            continue
        price = dec(limit["max_spend_usd"]) if signed_quote and limit["max_spend_usd"] is not None else dec(question_block.group(1)) if question_block else None
        if price is None:
            continue
        if price <= 0 or price > request.budget_usd or price > c["cap"]:
            continue
        historical = c["metric"]["primary"]
        count, spend = historical["qualifying_outcomes"], dec(historical["spend_usd"])
        if count is None or spend <= 0:
            continue
        projected = int((price * dec(count) / spend).to_integral_value(rounding=ROUND_FLOOR))
        if request.objective == "net_value":
            unit = c["unit_contribution"]
            if unit is None:
                continue
            score = dec(projected) * (unit - (request.incentive_cost_usd or 0)) - price
        else:
            score = dec(projected)
        if score > 0:
            options.append((score, projected, -price, c["scope"]["scope_id"], c["ad_variant_id"], c, price))
    if not options:
        return [], request.budget_usd, [], {"policy": "single_complete_block", "options": 0}
    winner = max(options)
    score, projected, _, sid, aid, c, price = winner
    allocation = {"ad_variant_id": aid, "scope": {"scope_id": sid}, "allocation_usd": number(price),
                  "projected_qualifying_outcomes": projected, "projection_status": "projected"}
    if request.objective == "net_value":
        allocation["projected_net_value_usd"] = number(score)
    step = {"ad_variant_id": aid, "scope_id": sid, "allocated_usd": number(price),
            "projected_qualifying_outcomes": projected, "objective_score": number(score),
            "budget_before_usd": number(request.budget_usd), "budget_after_usd": number(request.budget_usd-price),
            "source_id": c["limit"]["limit_id"] if c["limit"] else "request.question"}
    return [allocation], request.budget_usd - price, [step], {"policy": "single_complete_block", "options": len(options)}
