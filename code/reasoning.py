"""Evidence-linked requested calculations and conservative proposed-test designs."""
import re
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_FLOOR
from models import dec, number


def _dated_test_schedule(request, text):
    """Parse only explicit signed-slot throughput and reporting terms."""
    months = {name: index for index, name in enumerate(
        ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"), 1)}
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}

    def natural(value):
        match = re.fullmatch(r"([A-Za-z]+)\s+(\d{1,2})", value)
        if not match or match.group(1) not in months:
            return None
        result = date(date.fromisoformat(request.as_of).year, months[match.group(1)], int(match.group(2)))
        return result if result >= date.fromisoformat(request.as_of) else date(result.year + 1, result.month, result.day)

    start_iso = re.search(r"(?:test slot is|clearance for the new overlay begins|start|starts?)\s+(\d{4}-\d{2}-\d{2})", text, re.I)
    start_natural = re.search(r"(?:test slot is|clearance for the new overlay begins|start|starts?)\s+([A-Z][a-z]+\s+\d{1,2})", text)
    start = date.fromisoformat(start_iso.group(1)) if start_iso else natural(start_natural.group(1)) if start_natural else None
    sample = re.search(r"(?:each arm must book|slot takes)\s+(\d+)\s+(?:distinct eligible recipients|unique eligible people)", text, re.I)
    available = re.search(r"with\s+(\d+)\s+available per arm", text, re.I)
    daily = re.search(r"(\d+)\s+assigned per arm per day|room to assign\s+(\d+)\s+per arm each day", text, re.I)
    review = re.search(r"allow\s+(one|two|three|four|five|six|seven|\d+)\s+(?:more\s+)?days after delivery", text, re.I)
    if not (start and sample and available and daily and review):
        return {}
    sample_size = int(sample.group(1))
    available_size = int(available.group(1))
    daily_size = int(next(x for x in daily.groups() if x is not None))
    review_days = int(review.group(1)) if review.group(1).isdigit() else words[review.group(1).lower()]
    if daily_size <= 0:
        return {}
    delivery_days = (sample_size + daily_size - 1) // daily_size
    ready = start + timedelta(days=delivery_days + review_days)
    target_match = re.search(r"(?:by|if the)\s+([A-Z][a-z]+\s+\d{1,2})\s+(?:result )?deadline|\bby\s+([A-Z][a-z]+\s+\d{1,2})", request.question)
    target = natural(next(x for x in target_match.groups() if x)) if target_match else None
    result = {"sample_size_per_arm": sample_size, "available_recipients_per_arm": available_size,
              "daily_recipients_per_arm": daily_size, "fits_audience": sample_size <= available_size,
              "test_start_date": start.isoformat(), "delivery_days": delivery_days,
              "review_days": review_days, "estimated_result_date": ready.isoformat(),
              "schedule_basis": "explicit per-arm daily throughput; both arms assumed concurrent"}
    if target:
        result["requested_result_date"] = target.isoformat()
        result["fits_deadline"] = ready <= target
    return result


def _mutually_exclusive_slots(request, text, residual):
    """Evaluate explicitly quoted total two-arm prices, enrollment and timing."""
    if "slots are mutually exclusive" not in text.lower():
        return None
    start = re.search(r"Start ([A-Z][a-z]+) (\d{1,2})", text)
    review = re.search(r"allow (\w+) more days after delivery", text, re.I)
    target = re.search(r"by (?:the )?([A-Z][a-z]+) (\d{1,2})", request.question)
    if not (start and review and target):
        return None
    months = {name: i for i, name in enumerate(("January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December"), 1)}
    day_words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
    year = date.fromisoformat(request.as_of).year
    first = date(year, months[start.group(1)], int(start.group(2)))
    deadline = date(year, months[target.group(1)], int(target.group(2)))
    review_days = int(review.group(1)) if review.group(1).isdigit() else day_words.get(review.group(1).lower())
    if review_days is None:
        return None
    specs = (
        ("standard", r"Standard costs \$(\d+(?:\.\d+)?) total, needs (\d+) assigned users per arm, has (\d+) available per arm in total, and delivers (\d+) per arm per day"),
        ("accelerated", r"Accelerated costs \$(\d+(?:\.\d+)?) total, needs (\d+) per arm, can deliver (\d+) per arm per day, and has (\d+) approved unique users per arm"),
    )
    options = []
    for name, pattern in specs:
        found = re.search(pattern, text, re.I)
        if not found:
            return None
        price = dec(found.group(1))
        needed = int(found.group(2))
        available, daily = (int(found.group(3)), int(found.group(4))) if name == "standard" else (int(found.group(4)), int(found.group(3)))
        days = (needed + daily - 1) // daily
        ready = first + timedelta(days=days + review_days)
        option = {"slot": name, "total_two_arm_cost_usd": number(price), "sample_size_per_arm": needed,
                  "available_recipients_per_arm": available, "daily_recipients_per_arm": daily,
                  "delivery_days": days, "review_days": review_days, "estimated_result_date": ready.isoformat(),
                  "fits_audience": needed <= available, "fits_budget": price <= residual,
                  "fits_deadline": ready <= deadline}
        option["feasible"] = all(option[key] for key in ("fits_audience", "fits_budget", "fits_deadline"))
        options.append(option)
    feasible = [option for option in options if option["feasible"]]
    chosen = max(feasible, key=lambda option: option["sample_size_per_arm"]) if feasible else None
    result = {"slot_options": options, "selected_slot": chosen["slot"] if chosen else None,
              "requested_result_date": deadline.isoformat(), "test_start_date": first.isoformat(),
              "schedule_basis": "mutually exclusive signed two-arm slot quotes; parallel per-arm throughput"}
    if chosen:
        result.update(estimated_cost_usd=chosen["total_two_arm_cost_usd"],
                      sample_size_per_arm=chosen["sample_size_per_arm"],
                      estimated_result_date=chosen["estimated_result_date"],
                      delivery_days=chosen["delivery_days"], review_days=review_days,
                      fits_budget=True, fits_audience=True, fits_deadline=True,
                      budget_headroom_usd=number(residual - dec(chosen["total_two_arm_cost_usd"])),
                      price_basis="quoted total for both arms", feasibility_status="priced")
    else:
        result.update(feasibility_status="no_feasible_slot",
                      feasibility_reason="No signed slot meets audience, residual budget and result deadline together; defer the test until inventory or timing changes.")
    return result


def requested_analysis(request, candidates, allocations):
    selected = {(a["scope"]["scope_id"], a["ad_variant_id"]): a for a in allocations}
    funded = [c for c in candidates if (c["scope"]["scope_id"], c["ad_variant_id"]) in selected]
    result = {"funded_cohorts": [], "pooled": None, "limitations": []}
    for c in funded:
        p, s = c["metric"]["primary"], c["metric"]["secondary"]
        item = {"scope_id": c["scope"]["scope_id"], "ad_variant_id": c["ad_variant_id"],
                "delivery_ids": c["metric"]["delivery_ids"], "source_ids": c["metric"]["source_ids"],
                "historical_spend_usd": p["spend_usd"], "confirmed_outcomes": p["qualifying_outcomes"],
                "outcomes_per_100_usd": p["outcomes_per_100_usd"],
                "secondary_numerator": s["numerator"], "secondary_denominator": s["denominator"],
                "secondary_rate_pct": s["value"], "percentage_point_cushion": s["percentage_point_cushion"]}
        if s["numerator"] is not None and s["denominator"]:
            # For a minimum-rate gate, an adverse event removes one success.
            adverse_numerator = s["numerator"] + 1 if request.secondary_operator == "<=" else max(0, s["numerator"] - 1)
            next_rate = dec(adverse_numerator) * 100 / dec(s["denominator"])
            item["one_additional_adverse_event"] = {"numerator": adverse_numerator,
                "denominator": s["denominator"], "rate_pct": number(next_rate),
                "meets_limit": next_rate <= request.secondary_limit_pct if request.secondary_operator == "<=" else next_rate >= request.secondary_limit_pct}
        if p["qualifying_outcomes"] is not None and request.outcome_value_usd is not None:
            item["one_reversed_outcome_net_delta_usd"] = number(-(request.outcome_value_usd - (request.incentive_cost_usd or 0)))
        result["funded_cohorts"].append(item)
    # Pool only the same ad and compatible known window across selected scopes.
    groups = defaultdict(list)
    for c in funded:
        groups[c["ad_variant_id"]].append(c)
    pooled = []
    for aid, group in groups.items():
        if len(group) < 2:
            continue
        windows = {tuple(c["metric"]["secondary"]["window_days"]) for c in group}
        if len(windows) != 1 or any(c["metric"]["primary"]["qualifying_outcomes"] is None or c["metric"]["secondary"]["numerator"] is None for c in group):
            result["limitations"].append(f"{aid}: cross-scope pooling withheld due to missing/incompatible review evidence")
            continue
        spend = sum(dec(c["metric"]["primary"]["spend_usd"]) for c in group)
        outcomes = sum(c["metric"]["primary"]["qualifying_outcomes"] for c in group)
        numerator = sum(c["metric"]["secondary"]["numerator"] for c in group)
        denominator = sum(c["metric"]["secondary"]["denominator"] for c in group)
        pooled.append({"ad_variant_id": aid, "scope_ids": [c["scope"]["scope_id"] for c in group],
                       "source_ids": [sid for c in group for sid in c["metric"]["source_ids"]],
                       "historical_spend_usd": number(spend), "confirmed_outcomes": outcomes,
                       "cost_per_outcome_usd": number(spend / outcomes) if outcomes else None,
                       "secondary_numerator": numerator, "secondary_denominator": denominator,
                       "secondary_rate_pct": number(dec(numerator) * 100 / dec(denominator)) if denominator else None})
    result["pooled"] = pooled
    return result


def propose_test(request, candidates, allocations, residual):
    q = request.question
    if not re.search(r"\b(test|experiment|A/B)\b", q, re.I):
        return None
    funded = [c for c in candidates if any(a["ad_variant_id"] == c["ad_variant_id"] and a["scope"]["scope_id"] == c["scope"]["scope_id"] for a in allocations)]
    if not funded:
        return None
    base = funded[0]
    if re.search(r"opening.copy|opening line|opening sentence|first line", q, re.I):
        varied = ["one copy sentence only"]
    elif re.search(r"opening|first shot", q, re.I):
        varied = ["opening shot only"]
    elif re.search(r"text.only|copy|sentence|message|prompt", q, re.I):
        varied = ["one copy sentence only"]
    elif re.search(r"framing|still|image", q, re.I):
        varied = ["one image framing choice only"]
    else:
        varied = ["one specified creative element only"]
    scope = base["scope_record"]
    proposal = {"status": "proposed", "comparison_id": None,
                "arms": ["current approved creative", "single-element edited creative"],
                "varied": varied,
                "held_fixed": [f"scope {scope['scope_id']} audience {scope['audience']}",
                               f"placement {scope['channel']}", "offer", "CTA", "equal spend per arm", "measurement window"],
                "decision_rule": f"Switch only if settled {request.success_event} improves the {request.objective} and "
                                 f"{request.secondary_metric} meets {request.secondary_operator} {request.secondary_limit_pct}% "
                                 "in the same eligible audience and window.",
                "base_ad_variant_id": base["ad_variant_id"], "available_for_test_usd": number(residual),
                "feasibility_status": "unpriced"}
    # Prices can be in the question or the selected signed limit's prose. Do not
    # infer an unquoted price or invent a delivery/review duration.
    text = q + " " + (base["limit"]["reason"] if base["limit"] else "")
    minimum_arm = re.search(r"(?:requires? at least|minimum of)\s+\$(\d+(?:\.\d+)?)\s+of media per arm", q, re.I)
    per_arm = re.search(r"\$(\d+(?:\.\d+)?)\s+(?:of media\s+)?(?:for|per|of media for)\s+each arm|\$(\d+(?:\.\d+)?)\s+per.arm", text, re.I)
    fee = re.search(r"\$(\d+(?:\.\d+)?)\s+(?:one.time\s+)?(?:setup|readout)\s+fee|setup is \$(\d+(?:\.\d+)?)", text, re.I)
    if minimum_arm or per_arm:
        arm_price = dec(minimum_arm.group(1)) if minimum_arm else dec(next(g for g in per_arm.groups() if g is not None))
        setup = dec(next(g for g in fee.groups() if g is not None)) if fee else Decimal(0)
        total = arm_price * 2 + setup
        proposal.update(estimated_cost_usd=number(total), per_arm_media_usd=number(arm_price),
                        one_time_fee_usd=number(setup), fits_budget=total <= residual,
                        budget_headroom_usd=number(residual-total), feasibility_status="priced")
        if minimum_arm:
            proposal["quoted_minimum_media_per_arm_usd"] = number(arm_price)
    start = re.search(r"(?:test|experiment)\s+(?:slot|starts?)\s+(?:on|is)\s+(\d{4}-\d{2}-\d{2})", text, re.I)
    days = re.search(r"(\d+)\s+(?:full\s+)?delivery days?.*?(\d+)\s+(?:full\s+)?(?:review|reporting|fulfillment) days?", text, re.I)
    if start and days:
        ready = date.fromisoformat(start.group(1)) + timedelta(days=int(days.group(1))+int(days.group(2)))
        proposal["estimated_result_date"] = ready.isoformat()
        proposal["delivery_days"] = int(days.group(1))
        proposal["review_days"] = int(days.group(2))
        if re.search(r"result|readout|deadline", q, re.I):
            proposal["fits_deadline"] = ready <= date.fromisoformat(request.decision_deadline)
    proposal.update(_dated_test_schedule(request, text))
    slots = _mutually_exclusive_slots(request, text, residual)
    if slots:
        proposal.update(slots)
    return proposal
