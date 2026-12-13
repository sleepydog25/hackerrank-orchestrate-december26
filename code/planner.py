"""Continuous-spend MVP: exact scope/ad ledgers and conservative evidence gates."""
from collections import defaultdict
from decimal import Decimal
from models import cents, dec, number
from metrics import calculate


def effective_cap(scope, limit, cpa, budget, spend=None, outcomes=None):
    bounds = [dec(budget)]
    if scope["max_spend_usd"] is not None:
        bounds.append(dec(scope["max_spend_usd"]))
    if limit:
        if limit["max_spend_usd"] is not None:
            bounds.append(dec(limit["max_spend_usd"]))
        if limit["remaining_capacity"] is not None:
            # Conservative linear forecast bound, not a guaranteed fulfillment forecast.
            capacity = dec(limit["remaining_capacity"])
            bound = capacity * dec(spend) / dec(outcomes) if spend is not None and outcomes else capacity * cpa if cpa is not None else Decimal(0)
            bounds.append(bound)
    return cents(min(bounds))


def build_candidates(request, scopes, deliveries, ads, reports, limits):
    scopes = {s["scope_id"]: s for s in scopes}
    ads = {a["ad_id"]: a for a in ads}
    limits = {(r["scope_id"], r["ad_id"]): r for r in limits}
    groups = defaultdict(list)
    for delivery in deliveries:
        groups[delivery["scope_id"], delivery["ad_id"]].append(delivery)
    result = []
    for (sid, aid), group in sorted(groups.items()):
        scope, ad, limit = scopes[sid], ads.get(aid), limits.get((sid, aid))
        ids = {d["delivery_id"] for d in group}
        metric = calculate(request, group,
                           [r for r in reports["outcome_reports"] if r["delivery_id"] in ids],
                           [r for r in reports["secondary_reports"] if r["delivery_id"] in ids])
        cap = effective_cap(scope, limit, metric["cpa"], request.budget_usd,
                            metric["primary"]["spend_usd"], metric["primary"]["qualifying_outcomes"])
        reasons = []
        if scope["case_id"] != request.case_id or scope["eligible"] != 1:
            reasons.append("Scope is not eligible for this request")
        if not ad or ad["ad_source"] != "campaign" or ad["campaign_id"] != request.campaign_id:
            reasons.append("Ad is not a matching client campaign ad")
        if metric["primary"]["status"] != "confirmed":
            reasons.append("Primary metric is " + metric["primary"]["status"])
        if metric["secondary"]["meets_limit"] is not True:
            reasons.append("Secondary gate failed or is not confirmed")
        if metric["score"] is None or metric["score"] <= 0:
            reasons.append("No supported positive marginal benefit")
        if cap <= 0:
            reasons.append("No current spend/capacity/budget headroom")
        result.append({"ad_variant_id": aid, "scope": {"scope_id": sid}, "scope_record": scope,
                       "limit": limit, "metric": metric, "cap": cap, "exclusions": reasons})
    return result


def allocate(request, candidates):
    remaining = request.budget_usd
    scope_spend = defaultdict(Decimal)
    allocations, steps = [], []
    ranked = sorted((c for c in candidates if not c["exclusions"]),
                    key=lambda c: (-c["metric"]["score"], c["scope"]["scope_id"], c["ad_variant_id"]))
    for candidate in ranked:
        sid = candidate["scope"]["scope_id"]
        scope_cap = candidate["scope_record"]["max_spend_usd"]
        headroom = dec(scope_cap) - scope_spend[sid] if scope_cap is not None else remaining
        amount = cents(min(remaining, headroom, candidate["cap"]))
        if amount <= 0:
            continue
        before = remaining
        allocations.append({"ad_variant_id": candidate["ad_variant_id"], "scope": {"scope_id": sid},
                            "allocation_usd": number(amount)})
        remaining -= amount
        scope_spend[sid] += amount
        steps.append({"ad_variant_id": candidate["ad_variant_id"], "scope_id": sid,
                      "score": number(candidate["metric"]["score"]), "allocated_usd": number(amount),
                      "budget_before_usd": number(before), "budget_after_usd": number(remaining),
                      "scope_total_usd": number(scope_spend[sid])})
    return allocations, remaining, steps


def decision_metrics(candidates):
    return [{"ad_variant_id": c["ad_variant_id"], "scope": c["scope"],
             "primary": c["metric"]["primary"], "secondary": c["metric"]["secondary"],
             "delivery_ids": c["metric"]["delivery_ids"], "source_ids": c["metric"]["source_ids"],
             "effective_cap_usd": number(c["cap"]), "exclusion_reasons": c["exclusions"]}
            for c in candidates]
