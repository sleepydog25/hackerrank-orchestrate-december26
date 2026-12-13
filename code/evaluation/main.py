"""Phase 2 independent raw-SQL audit and sample regression; not the official scorer."""
import argparse
import csv
import hashlib
import json
import re
import sqlite3
import sys
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from main import load_requests
from validation import validate_csv


def signed_units(request, limits):
    """Independently read dated, signed per-ad terms from raw prose/limit rows."""
    values = {}
    dated = re.search(r"published and effective on\s+(\d{4}-\d{2}-\d{2})", request.question, re.I)
    if not dated or dated.group(1) <= request.as_of:
        for amount, ad_id in re.findall(r"\$(\d+(?:\.\d+)?)\s+(?:per qualifying (?:unit|order)\s+)?for\s+(ad_\d+)", request.question, re.I):
            values[ad_id] = Decimal(amount)
    current = {}
    for limit in limits:
        if limit["reported_on"] > request.as_of or limit["effective_on"] > request.as_of:
            continue
        key = (limit["scope_id"], limit["ad_id"])
        if key not in current or (limit["effective_on"], limit["reported_on"]) > (current[key]["effective_on"], current[key]["reported_on"]):
            current[key] = limit
    for limit in current.values():
        match = re.search(r"contribution(?: is)?\s+\$(\d+(?:\.\d+)?)\s+per qualifying (?:order|unit)", limit["reason"], re.I)
        if match and "signed" in limit["reason"].lower():
            values[limit["ad_id"]] = Decimal(match.group(1))
    return values


class RawAudit:
    """Does not import planner, metrics, or EvidenceTools for its raw checks."""
    def __init__(self, dataset):
        self.db = sqlite3.connect(":memory:", uri=True)
        self.db.row_factory = sqlite3.Row
        for name in ("case_scopes", "ads", "delivery_report", "outcome_reports", "secondary_reports", "ad_limits", "ab_tests", "video_segment_metrics"):
            self.db.execute(f"ATTACH DATABASE ? AS {name}", ((Path(dataset) / (name + ".sqlite")).resolve().as_uri() + "?mode=ro",))
        self.db.execute("PRAGMA query_only=ON")

    def rows(self, sql, args=()):
        return [dict(r) for r in self.db.execute(sql, args)]

    def close(self):
        self.db.close()

    def audit(self, request, plan, events):
        errors = []
        def check(condition, message):
            if not condition:
                errors.append(message)
        def close(actual, expected):
            return actual is None if expected is None else actual is not None and abs(Decimal(str(actual)) - Decimal(str(expected))) < Decimal("0.000001")
        check(bool(events), "Missing execution trace")
        check([e['step'] for e in events] == list(range(1, len(events) + 1)), "Nonsequential trace")
        check(all(e["case_id"] == request.case_id for e in events), "Cross-case trace")
        check(not any(e["tool"] == "error" for e in events), "Agent error fallback")
        finals = [e["result"] for e in events if e["tool"] == "final_plan"]
        check(len(finals) == 1, "Missing/duplicate final plan trace")
        if len(finals) == 1:
            check(all(finals[0][key] == value for key, value in plan.items() if key != "unallocated_budget_usd")
                  and Decimal(str(finals[0]["unallocated_budget_usd"])) == Decimal(str(plan["unallocated_budget_usd"])), "Trace/output mismatch")
        # Verify every historical row returned by retrieval, including non-selected funnel evidence.
        for event in events:
            if event["tool"] in {"get_reports", "get_limits", "get_comparisons", "get_segments"}:
                result = event["result"]
                rows = [r for values in result.values() for r in values] if isinstance(result, dict) else result
                for row in rows:
                    check(row["reported_on"] <= request.as_of, "Future publication in trace")
                    check(row.get("effective_on", request.as_of) <= request.as_of, "Future effective limit in trace")
        scope_totals = defaultdict(Decimal)
        funded = {(a["scope"]["scope_id"], a["ad_variant_id"]): Decimal(str(a["allocation_usd"])) for a in plan["allocations_json"]}
        evidence_ids = {r["source_id"] for r in plan["evidence_refs_json"]}
        visible_limits = self.rows("SELECT * FROM ad_limits.ad_limits WHERE reported_on<=? AND effective_on<=?", (request.as_of, request.as_of))
        for metric in plan["decision_metrics_json"]:
            sid, aid = metric["scope"]["scope_id"], metric["ad_variant_id"]
            scopes = self.rows("SELECT * FROM case_scopes.case_scopes WHERE scope_id=?", (sid,))
            check(len(scopes) == 1 and scopes[0]["case_id"] == request.case_id, "Wrong case scope")
            deliveries = self.rows("SELECT * FROM delivery_report.delivery_report WHERE scope_id=? AND ad_id=? AND delivery_date<=? ORDER BY delivery_id", (sid, aid, request.as_of))
            check(sorted(metric["delivery_ids"]) == sorted(d["delivery_id"] for d in deliveries), "Delivery coverage mismatch")
            spend = sum(Decimal(str(d["spend_usd"])) for d in deliveries)
            outcomes, secondary = [], []
            for delivery in deliveries:
                did = delivery["delivery_id"]
                out = self.rows("SELECT * FROM outcome_reports.outcome_reports WHERE delivery_id=? AND event=? AND stage='outcome' AND reported_on<=? ORDER BY reported_on DESC LIMIT 1", (did, request.success_event, request.as_of))
                sec = self.rows("SELECT * FROM secondary_reports.secondary_reports WHERE delivery_id=? AND metric=? AND reported_on<=? ORDER BY reported_on DESC LIMIT 1", (did, request.secondary_metric, request.as_of))
                outcomes.append(out[0] if out else None)
                secondary.append(sec[0] if sec else None)
                for r in out + sec:
                    check(r["report_id"] in metric["source_ids"] and r["report_id"] in evidence_ids, "Missing latest report citation")
            usable_out = outcomes and all(r is not None and r["count"] is not None and not r["settles_on"] and "partial" not in (r["measurement_definition"] or "").lower() for r in outcomes)
            usable_out = usable_out and len({r["measurement_definition"] for r in outcomes}) == 1
            count = sum(r["count"] for r in outcomes) if usable_out else None
            check(close(metric["primary"]["qualifying_outcomes"], count), "Outcome count differs from raw latest snapshots")
            check(close(metric["primary"]["spend_usd"], spend), "Historical spend mismatch")
            expected = None
            if count is not None:
                if request.objective == "cost_per_outcome":
                    expected = spend / count if count else None
                elif request.objective == "max_confirmed_outcomes":
                    expected = count
                else:
                    units = signed_units(request, [lim for lim in visible_limits if lim["scope_id"] == sid and lim["ad_id"] == aid])
                    unit = units.get(aid, request.outcome_value_usd)
                    if unit is not None:
                        # Signed contribution can explicitly include incentive/credit costs.
                        already_net = aid in units and bool(re.search(r"already (?:reflect|include)|net of", request.question, re.I))
                        expected = count * (unit - (0 if already_net else (request.incentive_cost_usd or 0))) - spend
            check(close(metric["primary"]["value"], expected),
                  f"Primary metric arithmetic mismatch {sid}/{aid}: actual={metric['primary']['value']}, expected={expected}, reports={[r['report_id'] for r in outcomes if r]}")
            usable_sec = secondary and all(r is not None and r["numerator"] is not None and r["denominator"] and not r["settles_on"] for r in secondary)
            usable_sec = usable_sec and len({r["window_days"] for r in secondary}) == 1
            if usable_sec:
                from datetime import date
                usable_sec = all((date.fromisoformat(request.as_of) - date.fromisoformat(d["delivery_date"])).days >= r["window_days"] for d, r in zip(deliveries, secondary))
            rate, passed = None, None
            if usable_sec:
                n, d = sum(r["numerator"] for r in secondary), sum(r["denominator"] for r in secondary)
                rate = Decimal(n) * 100 / d
                passed = Decimal(n) * 100 <= request.secondary_limit_pct * d if request.secondary_operator == "<=" else Decimal(n) * 100 >= request.secondary_limit_pct * d
                check(metric["secondary"]["numerator"] == n and metric["secondary"]["denominator"] == d, "Secondary counts mismatch")
            check(close(metric["secondary"]["value"], rate) and metric["secondary"]["meets_limit"] is passed, "Secondary arithmetic/gate mismatch")
            if (sid, aid) not in funded:
                continue
            amount = funded[sid, aid]
            scope_totals[sid] += amount
            check(bool(scopes) and scopes[0]["eligible"] == 1, "Funded ineligible scope")
            ads = self.rows("SELECT * FROM ads.ads WHERE ad_id=?", (aid,))
            check(bool(ads) and ads[0]["ad_source"] == "campaign" and ads[0]["campaign_id"] == request.campaign_id, "Funded peer or different campaign")
            check(passed is True and count is not None and count > 0 and spend > 0, "Funded unconfirmed/unproductive cohort")
            if request.objective == "net_value":
                check(expected is not None and expected > 0, "Funded nonpositive net contribution")
            limits = self.rows("SELECT * FROM ad_limits.ad_limits WHERE scope_id=? AND ad_id=? AND effective_on<=? AND reported_on<=? ORDER BY effective_on DESC, reported_on DESC LIMIT 1", (sid, aid, request.as_of, request.as_of))
            if limits:
                limit = limits[0]
                check(limit["limit_id"] in evidence_ids, "Missing current limit citation")
                if limit["max_spend_usd"] is not None:
                    check(amount <= Decimal(str(limit["max_spend_usd"])), "Ad spend cap exceeded")
                if limit["remaining_capacity"] is not None and count is not None:
                    check(amount * count <= Decimal(limit["remaining_capacity"]) * spend, "Capacity bound exceeded")
        for sid, total in scope_totals.items():
            scope = self.rows("SELECT * FROM case_scopes.case_scopes WHERE scope_id=?", (sid,))[0]
            check(scope["max_spend_usd"] is None or total <= Decimal(str(scope["max_spend_usd"])), "Shared scope cap exceeded")
        return errors


def allocation_map(row):
    allocations = row["allocations_json"]
    if isinstance(allocations, str):
        allocations = json.loads(allocations)
    return {(a["ad_variant_id"], a["scope"]["scope_id"]): Decimal(str(a["allocation_usd"])) for a in allocations}


def compare_sample(plan, expected):
    issues = []
    if allocation_map(plan) != allocation_map(expected) or Decimal(str(plan["unallocated_budget_usd"])) != Decimal(expected["unallocated_budget_usd"]):
        issues.append("Allocation/residual differs from worked sample")
    actual_metrics = {(m["ad_variant_id"], m["scope"]["scope_id"]): m for m in plan["decision_metrics_json"]}
    matched = 0
    for sample in json.loads(expected["decision_metrics_json"]):
        key = sample["ad_variant_id"], sample["scope"]["scope_id"]
        actual = actual_metrics.get(key)
        if actual is None:
            issues.append(f"Missing worked metric {key}")
            continue
        matched += 1
        for kind in ("primary", "secondary"):
            a, b = actual[kind], sample[kind]
            if a["status"] != b["status"]:
                issues.append(f"Status differs {key} {kind}")
            if b["value"] is None:
                equal = a["value"] is None
            else:
                # Official examples round many numbers to two decimal places.
                equal = a["value"] is not None and abs(Decimal(str(a["value"])) - Decimal(str(b["value"]))) <= Decimal("0.00501")
            if not equal:
                issues.append(f"Value differs {key} {kind}")
        if actual["secondary"]["meets_limit"] is not sample["secondary"]["meets_limit"]:
            issues.append(f"Gate differs {key}")
    return issues, matched


def raw_block_options(audit, request, plan):
    """Enumerate independently priced single-block choices from raw records."""
    question_price = re.search(r"\$(\d+(?:\.\d+)?)\s+block\b", request.question, re.I)
    options = []
    for metric in plan["decision_metrics_json"]:
        sid, aid = metric["scope"]["scope_id"], metric["ad_variant_id"]
        scopes = audit.rows("SELECT * FROM case_scopes.case_scopes WHERE scope_id=? AND case_id=? AND eligible=1", (sid, request.case_id))
        ads = audit.rows("SELECT * FROM ads.ads WHERE ad_id=? AND campaign_id=? AND ad_source='campaign'", (aid, request.campaign_id))
        if not scopes or not ads or metric["secondary"]["meets_limit"] is not True:
            continue
        count = metric["primary"]["qualifying_outcomes"]
        spend = Decimal(str(metric["primary"]["spend_usd"]))
        if count is None or count <= 0 or spend <= 0:
            continue
        limits = audit.rows("SELECT * FROM ad_limits.ad_limits WHERE scope_id=? AND ad_id=? AND effective_on<=? AND reported_on<=? ORDER BY effective_on DESC, reported_on DESC LIMIT 1", (sid, aid, request.as_of, request.as_of))
        limit = limits[0] if limits else None
        signed_quote = limit and ("signed indivisible booking" in limit["reason"].lower() or "signed account finance terms" in limit["reason"].lower())
        price = Decimal(str(limit["max_spend_usd"])) if signed_quote and limit["max_spend_usd"] is not None else Decimal(question_price.group(1)) if question_price else None
        if price is None or price <= 0 or price > request.budget_usd:
            continue
        if scopes[0]["max_spend_usd"] is not None and price > Decimal(str(scopes[0]["max_spend_usd"])):
            continue
        if limit and limit["max_spend_usd"] is not None and price > Decimal(str(limit["max_spend_usd"])):
            continue
        projected = int(price * Decimal(count) / spend)
        if limit and limit["remaining_capacity"] is not None and projected > limit["remaining_capacity"]:
            continue
        if request.objective == "net_value":
            unit = signed_units(request, limits).get(aid, request.outcome_value_usd)
            if unit is None:
                continue
            included = aid in signed_units(request, []) and bool(re.search(r"already (?:reflect|include)|net of", request.question, re.I))
            score = Decimal(projected) * (unit - (0 if included else (request.incentive_cost_usd or 0))) - price
        elif request.objective == "max_confirmed_outcomes":
            score = Decimal(projected)
        else:
            score = price / projected if projected else None
        if score is not None and (score > 0 if request.objective != "cost_per_outcome" else projected > 0):
            options.append({"scope_id": sid, "ad_id": aid, "price": price, "score": score,
                            "projected": projected, "source_ids": metric["source_ids"] + ([limit["limit_id"]] if limit else [])})
    return options


def explicit_single_block(question):
    """Recognize booking cardinality, not unrelated 'at most one' event counts."""
    return bool(re.search(
        r"\b(?:one more \$\d+(?:\.\d+)? block|full.budget alternatives|"
        r"just one (?:\w+ )?(?:block|booking|placement|reservation)|"
        r"only one (?:\w+ )?(?:block|booking|placement|reservation)|"
        r"at most one (?:\w+ )?(?:block|booking|placement|reservation))\b",
        question, re.I))


def signed_slot_expectation(request, reason):
    """Independent arithmetic for fully stated per-arm audience schedules."""
    start = re.search(r"test slot is ([A-Z][a-z]+) (\d{1,2})|overlay begins (\d{4}-\d{2}-\d{2})", reason)
    sample = re.search(r"(?:Each arm must book|slot takes) (\d+) (?:distinct eligible recipients|unique eligible people) per arm|Each arm must book (\d+) distinct eligible recipients", reason, re.I)
    available = re.search(r"with (\d+) available per arm", reason, re.I)
    daily = re.search(r"(\d+) assigned per arm per day|assign (\d+) per arm each day", reason, re.I)
    review = re.search(r"Allow (\w+) days after delivery", reason, re.I)
    if not all((start, sample, available, daily, review)):
        return None
    names = {name: i for i, name in enumerate(("January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December"), 1)}
    if start.group(3):
        first = date.fromisoformat(start.group(3))
    else:
        first = date(date.fromisoformat(request.as_of).year, names[start.group(1)], int(start.group(2)))
        if first < date.fromisoformat(request.as_of):
            first = date(first.year + 1, first.month, first.day)
    count = int(next(x for x in sample.groups() if x))
    capacity = int(available.group(1))
    daily_capacity = int(next(x for x in daily.groups() if x))
    review_days = {"one": 1, "two": 2, "three": 3}.get(review.group(1).lower(), None)
    if review_days is None:
        review_days = int(review.group(1)) if review.group(1).isdigit() else None
    if not review_days or daily_capacity <= 0:
        return None
    delivery_days = (count + daily_capacity - 1) // daily_capacity
    result_date = first + timedelta(days=delivery_days + review_days)
    return {"sample_size_per_arm": count, "available_recipients_per_arm": capacity,
            "daily_recipients_per_arm": daily_capacity, "fits_audience": count <= capacity,
            "delivery_days": delivery_days, "review_days": review_days,
            "estimated_result_date": result_date.isoformat()}


def scored_checks(audit, request, plan, events, dataset):
    """Independent raw-record and trace checks; return reproducible findings.

    Unchecked natural-language, causal and media semantics remain review items.
    """
    findings = []
    def fail(category, rule, detail, sources=(), severity="high", steps=()):
        findings.append({"category": category, "severity": severity, "affected_rule": rule,
                         "reproducible_failing_check": detail, "source_ids": sorted(set(sources)),
                         "trace_steps": sorted(set(steps))})
    for error in audit.audit(request, plan, events):
        category = "signed_financial_terms" if error.startswith("Primary metric arithmetic mismatch") and "signed contribution terms" in request.question.lower() else "evidence_integrity" if any(s in error.lower() for s in ("trace", "citation", "future", "delivery", "snapshot")) else "allocation_or_metric"
        sources = re.findall(r"(?:outcome-report|secondary-report|ad-limit)_\d+", error)
        if category == "signed_financial_terms":
            sources.append("request.question")
        fail(category, "raw_sql_audit", error, sources,
             steps=[e["step"] for e in events if e["tool"] in ("calculate_metrics", "request_policy", "allocate", "final_plan")])
    by_tool = defaultdict(list)
    for event in events:
        by_tool[event["tool"]].append(event)
    refs = {r["source_id"] for r in plan["evidence_refs_json"]}
    known = set()
    for table, id_col in (("case_scopes", "scope_id"), ("ads", "ad_id"), ("delivery_report", "delivery_id"),
                          ("outcome_reports", "report_id"), ("secondary_reports", "report_id"),
                          ("ad_limits", "limit_id"), ("ab_tests", "comparison_id"),
                          ("video_segment_metrics", "segment_report_id")):
        known.update(r[0] for r in audit.db.execute(f"SELECT DISTINCT {id_col} FROM {table}.{table}"))
    known.update(p.relative_to(dataset).as_posix() for p in (dataset / "campaign_briefs").glob("*.md"))
    known.update(p.relative_to(dataset).as_posix() for p in (dataset / "media").rglob("*") if p.is_file())
    for ref in refs - known:
        fail("evidence_integrity", "reference_exists", f"Evidence ID {ref} does not exist in raw inputs", [ref])
    # Verify that every claimed visual observation is bound to the exact bytes
    # and observation record. This checks propagation, not visual truth.
    observed = json.loads((Path(__file__).parents[1] / "media_observations.json").read_text(encoding="utf-8"))
    for ref in plan["evidence_refs_json"]:
        sid, detail = ref["source_id"], ref["detail"]
        if not sid.startswith("media/") or "Verified SHA-256 " not in detail:
            continue
        media = dataset / sid
        digest = hashlib.sha256(media.read_bytes()).hexdigest() if media.is_file() else None
        record = observed.get(digest)
        if not record or ("Verified SHA-256 " + digest) not in detail or any(
                marker not in detail for marker in (record["method"], record["observation"], record["limitations"])):
            fail("evidence_integrity", "media_observation_binding",
                 f"Media evidence {sid} is not bound to current bytes, method, facts and limitations", [sid])
    allocations = plan["allocations_json"]
    metric_keys = {(m["scope"]["scope_id"], m["ad_variant_id"]) for m in plan["decision_metrics_json"]}
    keys = [(a["scope"]["scope_id"], a["ad_variant_id"]) for a in allocations]
    if len(keys) != len(set(keys)):
        fail("allocation", "unique_allocation", "Duplicate allocation for same scope/ad", steps=[e["step"] for e in by_tool["allocate"]])
    for sid, aid in keys:
        if (sid, aid) not in metric_keys:
            fail("allocation", "metric_coverage", f"Funded {sid}/{aid} has no corresponding decision metric", [sid, aid])
        active = audit.rows("SELECT * FROM ad_limits.ad_limits WHERE scope_id=? AND ad_id=? AND reported_on<=? AND effective_on<=? ORDER BY effective_on DESC, reported_on DESC LIMIT 1",
                            (sid, aid, request.as_of, request.as_of))
        if active:
            clearance = re.search(r"only cleared render.*?top\s+(\d+)%", active[0]["reason"], re.I)
            if clearance:
                recommendations = " ".join(str(c.get("proposed_change", "")) for c in plan["creative_recommendations_json"]
                                           if c.get("ad_variant_id") == aid).lower()
                if f"top {clearance.group(1)}%" not in recommendations or "caption" not in recommendations:
                    fail("creative_clearance", "signed_render_crop", f"Funded {sid}/{aid} omits signed top {clearance.group(1)}% render and caption requirement",
                         [active[0]["limit_id"], aid])
    # Confirm each retrieved delivery/report/limit row against its source table.
    source_tables = {"get_scopes": ("case_scopes", "scope_id"), "get_deliveries": ("delivery_report", "delivery_id"),
                     "get_limits": ("ad_limits", "limit_id"), "get_segments": ("video_segment_metrics", "segment_report_id")}
    for tool, (table, id_col) in source_tables.items():
        for event in by_tool[tool]:
            for row in event["result"]:
                raw = audit.rows(f"SELECT * FROM {table}.{table} WHERE {id_col}=?", (row[id_col],))
                if len(raw) != 1 or any(row.get(k) != v for k, v in raw[0].items()):
                    fail("evidence_integrity", "raw_trace_identity", f"{tool} row {row[id_col]} differs from SQLite", [row[id_col]], steps=[event["step"]])
                if tool == "get_limits":
                    newest = audit.rows("SELECT limit_id FROM ad_limits.ad_limits WHERE scope_id=? AND ad_id=? AND effective_on<=? AND reported_on<=? ORDER BY effective_on DESC, reported_on DESC LIMIT 1",
                                        (row["scope_id"], row["ad_id"], request.as_of, request.as_of))
                    if not newest or newest[0]["limit_id"] != row["limit_id"]:
                        fail("quote_precedence", "latest_published_effective_limit", f"Selected {row['limit_id']} instead of {newest[0]['limit_id'] if newest else 'none'}", [row["limit_id"]] + ([newest[0]["limit_id"]] if newest else []), steps=[event["step"]])
    # Validate report selection, including omission of any later visible snapshot.
    for event in by_tool["get_reports"]:
        for kind, table, field in (("outcome_reports", "outcome_reports", "event"), ("secondary_reports", "secondary_reports", "metric")):
            for row in event["result"].get(kind, []):
                raw = audit.rows(f"SELECT * FROM {table}.{table} WHERE report_id=?", (row["report_id"],))
                if len(raw) != 1 or raw[0] != row:
                    fail("evidence_integrity", "raw_report_identity", f"Report {row['report_id']} differs from SQLite", [row["report_id"]], steps=[event["step"]])
                later = audit.rows(f"SELECT report_id FROM {table}.{table} WHERE delivery_id=? AND {field}=? AND reported_on<=? AND reported_on>?", (row["delivery_id"], row[field], request.as_of, row["reported_on"]))
                if later:
                    fail("evidence_integrity", "latest_visible_snapshot", f"Selected {row['report_id']} before latest visible {later[0]['report_id']}", [row["report_id"], later[0]["report_id"]], steps=[event["step"]])
    for comparison in plan["comparisons_json"]:
        if comparison.get("status") == "analyzed":
            cid = comparison.get("comparison_id")
            arms = audit.rows("SELECT * FROM ab_tests.ab_tests WHERE comparison_id=? AND reported_on<=?", (cid, request.as_of))
            if len({a["arm_id"] for a in arms}) != 2:
                fail("reasoning", "completed_two_arms", f"Completed comparison {cid} has {len({a['arm_id'] for a in arms})} visible raw arms", [cid])
            if cid not in refs:
                fail("reasoning", "comparison_citation", f"Completed comparison {cid} lacks evidence reference", [cid])
            if set(comparison.get("arms", [])) != {a["arm_id"] for a in arms}:
                fail("reasoning", "completed_arm_identity", f"{cid} output arm IDs differ from raw design", [cid])
            for key, raw_key in (("varied", "changed_element"), ("held_fixed", "held_fixed"), ("assignment_method", "assignment_method")):
                if set(comparison.get(key, [])) != {a[raw_key] for a in arms}:
                    fail("reasoning", "completed_design_identity", f"{cid} {key} differs from raw design", [cid])
            assignment_text = " ".join(a["assignment_method"].lower() for a in arms)
            contaminated = any(term in assignment_text for term in
                               ("no cross-list", "open countertop", "repeat shoppers", "overlap", "not randomized"))
            if contaminated and comparison.get("causal_status") != "contaminated_or_observational":
                fail("reasoning", "contaminated_assignment", f"{cid} has overlapping or unreconciled assignment but claims {comparison.get('causal_status')}", [cid])
            raw_arm_ads = {arm_id: {d["ad_id"] for a in arms if a["arm_id"] == arm_id
                                    for d in audit.rows("SELECT ad_id FROM delivery_report.delivery_report WHERE delivery_id=?", (a["delivery_id"],))}
                           for arm_id in {a["arm_id"] for a in arms}}
            if len(raw_arm_ads) == 2 and all(len(ids) == 1 for ids in raw_arm_ads.values()):
                pair = [audit.rows("SELECT ad_copy, cta, media_path FROM ads.ads WHERE ad_id=?", (next(iter(ids)),))[0]
                        for _, ids in sorted(raw_arm_ads.items())]
                expected_changed = [field for field in ("ad_copy", "cta", "media_path") if pair[0][field] != pair[1][field]]
                if comparison.get("catalog_changed_fields") != expected_changed:
                    fail("reasoning", "catalog_change_identity", f"{cid} catalog changes {comparison.get('catalog_changed_fields')} vs raw {expected_changed}", [cid])
            if any(term in comparison.get("finding", "").lower() for term in ("opening caused", "cta caused", "image caused")):
                fail("reasoning", "unsupported_element_causality", f"{cid} attributes a result to one creative element without isolation proof", [cid])
            for arm in comparison.get("arm_metrics", []):
                raw_ids = {a["delivery_id"] for a in arms if a["arm_id"] == arm["arm_id"]}
                if set(arm["delivery_ids"]) != raw_ids:
                    fail("reasoning", "completed_delivery_identity", f"{cid}/{arm['arm_id']} delivery IDs differ from raw design", [cid] + list(raw_ids))
                    continue
                raw_segments = audit.rows("SELECT * FROM video_segment_metrics.video_segment_metrics WHERE delivery_id IN (" +
                    ",".join("?" for _ in raw_ids) + ") AND reported_on<=? ORDER BY segment_start_ms, segment_end_ms",
                    (*sorted(raw_ids), request.as_of)) if raw_ids else []
                intervals = []
                for segment in raw_segments:
                    start, end = segment["segment_start_ms"] / 1000, segment["segment_end_ms"] / 1000
                    if intervals and start <= intervals[-1][1]:
                        intervals[-1][1] = max(intervals[-1][1], end)
                    else:
                        intervals.append([start, end])
                if arm.get("playback_intervals_original_seconds") != intervals or set(arm.get("segment_source_ids", [])) != {s["segment_report_id"] for s in raw_segments}:
                    fail("reasoning", "original_video_playback_window", f"{cid}/{arm['arm_id']} intervals or segment IDs differ from raw report", [cid] + [s["segment_report_id"] for s in raw_segments])
                if any(s["segment_report_id"] not in refs for s in raw_segments):
                    fail("evidence_integrity", "segment_engagement_citation", f"{cid}/{arm['arm_id']} lacks cited segment engagement source", [cid] + [s["segment_report_id"] for s in raw_segments])
                outs, secs = [], []
                for did in raw_ids:
                    out = audit.rows("SELECT * FROM outcome_reports.outcome_reports WHERE delivery_id=? AND event=? AND stage='outcome' AND reported_on<=? ORDER BY reported_on DESC LIMIT 1", (did, request.success_event, request.as_of))
                    sec = audit.rows("SELECT * FROM secondary_reports.secondary_reports WHERE delivery_id=? AND metric=? AND reported_on<=? ORDER BY reported_on DESC LIMIT 1", (did, request.secondary_metric, request.as_of))
                    outs.append(out[0] if out else None)
                    secs.append(sec[0] if sec else None)
                if outs and all(x and x["count"] is not None and not x["settles_on"] for x in outs) and len({x["measurement_definition"] for x in outs}) == 1:
                    expected_count = sum(x["count"] for x in outs)
                    if arm["primary"]["qualifying_outcomes"] != expected_count:
                        fail("reasoning", "completed_outcome_count", f"{cid}/{arm['arm_id']} qualifying outcomes {arm['primary']['qualifying_outcomes']} vs raw {expected_count}", [cid] + [x["report_id"] for x in outs])
                if secs and all(x and x["numerator"] is not None and x["denominator"] and not x["settles_on"] for x in secs) and len({x["window_days"] for x in secs}) == 1:
                    expected_n, expected_d = sum(x["numerator"] for x in secs), sum(x["denominator"] for x in secs)
                    if arm["secondary"]["numerator"] != expected_n or arm["secondary"]["denominator"] != expected_d:
                        fail("reasoning", "completed_secondary_counts", f"{cid}/{arm['arm_id']} secondary counts differ: raw {expected_n}/{expected_d}", [cid] + [x["report_id"] for x in secs])
            metrics = comparison.get("arm_metrics", [])
            expected_better = None
            if len(metrics) == 2 and all(m["primary"]["status"] == "confirmed" and m["primary"]["value"] is not None
                                         and m["secondary"]["meets_limit"] is True for m in metrics):
                if metrics[0]["primary"]["value"] != metrics[1]["primary"]["value"]:
                    selector = min if request.objective == "cost_per_outcome" else max
                    expected_better = selector(metrics, key=lambda m: m["primary"]["value"])["arm_id"]
            if comparison.get("observed_better_arm") != expected_better:
                fail("reasoning", "completed_arm_conclusion", f"{cid} observed better arm {comparison.get('observed_better_arm')} vs checked {expected_better}", [cid])
        elif comparison.get("status") == "proposed":
            if not comparison.get("arms") or len(comparison["arms"]) != 2:
                fail("reasoning", "proposed_two_arms", "Proposed comparison lacks two explicit arms", steps=[e["step"] for e in by_tool["comparisons"]])
            quote = re.search(r"(?:requires? at least|minimum of)\s+\$(\d+(?:\.\d+)?)\s+of media per arm", request.question, re.I)
            fee = re.search(r"one.time\s+\$(\d+(?:\.\d+)?)\s+(?:setup|readout) fee", request.question, re.I)
            if quote:
                arm_cost = Decimal(quote.group(1))
                one_time = Decimal(fee.group(1)) if fee else Decimal(0)
                total = arm_cost * 2 + one_time
                residual = Decimal(str(plan["unallocated_budget_usd"]))
                checks = {"per_arm_media_usd": arm_cost, "one_time_fee_usd": one_time,
                          "estimated_cost_usd": total, "available_for_test_usd": residual,
                          "budget_headroom_usd": residual - total}
                wrong = {k: (comparison.get(k), str(expected)) for k, expected in checks.items()
                         if comparison.get(k) is None or Decimal(str(comparison[k])) != expected}
                if wrong or comparison.get("fits_budget") is not (total <= residual):
                    fail("test_feasibility", "quoted_two_arm_cost", f"Quoted minimum ${arm_cost} per arm plus ${one_time} fee; expected ${total} vs residual ${residual}; mismatches={wrong}", ["request.question"], steps=[e["step"] for e in by_tool["comparisons"]])
            scope_ids = re.findall(r"scope (scope_\d+)", " ".join(comparison.get("held_fixed", [])))
            if scope_ids and comparison.get("base_ad_variant_id"):
                limits = audit.rows("SELECT * FROM ad_limits.ad_limits WHERE scope_id=? AND ad_id=? AND reported_on<=? AND effective_on<=? ORDER BY effective_on DESC, reported_on DESC LIMIT 1",
                                    (scope_ids[0], comparison["base_ad_variant_id"], request.as_of, request.as_of))
                expectation = signed_slot_expectation(request, limits[0]["reason"]) if limits else None
                if expectation:
                    wrong = {key: (comparison.get(key), value) for key, value in expectation.items() if comparison.get(key) != value}
                    target = re.search(r"\bby ([A-Z][a-z]+) (\d{1,2})", request.question)
                    if target:
                        month = {name: index for index, name in enumerate(("January", "February", "March", "April", "May", "June",
                            "July", "August", "September", "October", "November", "December"), 1)}[target.group(1)]
                        deadline = date(date.fromisoformat(request.as_of).year, month, int(target.group(2)))
                        expected_fit = expectation["estimated_result_date"] <= deadline.isoformat()
                        if comparison.get("fits_deadline") is not expected_fit or comparison.get("requested_result_date") != deadline.isoformat():
                            wrong["result_deadline"] = (comparison.get("fits_deadline"), expected_fit)
                    if wrong:
                        fail("test_feasibility", "signed_slot_schedule", f"Signed slot {limits[0]['limit_id']} schedule differs: {wrong}", [limits[0]["limit_id"]], steps=[e["step"] for e in by_tool["comparisons"]])
                if limits and "slots are mutually exclusive" in limits[0]["reason"].lower():
                    reason = limits[0]["reason"]
                    source = limits[0]["limit_id"]
                    standard = re.search(r"Standard costs \$(\d+) total, needs (\d+) assigned users per arm, has (\d+) available per arm in total, and delivers (\d+) per arm per day", reason)
                    accelerated = re.search(r"Accelerated costs \$(\d+) total, needs (\d+) per arm, can deliver (\d+) per arm per day, and has (\d+) approved unique users per arm", reason)
                    if standard and accelerated:
                        options = []
                        for name, price, count, available, daily in (("standard", int(standard[1]), int(standard[2]), int(standard[3]), int(standard[4])),
                                                                     ("accelerated", int(accelerated[1]), int(accelerated[2]), int(accelerated[4]), int(accelerated[3]))):
                            days = (count + daily - 1) // daily
                            ready = (date.fromisoformat(request.as_of) + timedelta(days=days + 2)).isoformat()
                            budget_ok = Decimal(price) <= Decimal(str(plan["unallocated_budget_usd"]))
                            audience_ok = count <= available
                            deadline_ok = ready <= request.decision_deadline
                            options.append({"slot": name, "total_two_arm_cost_usd": price,
                                "sample_size_per_arm": count, "available_recipients_per_arm": available,
                                "daily_recipients_per_arm": daily, "delivery_days": days, "review_days": 2,
                                "estimated_result_date": ready, "fits_audience": audience_ok,
                                "fits_budget": budget_ok, "fits_deadline": deadline_ok,
                                "feasible": budget_ok and audience_ok and deadline_ok})
                        feasible = [o for o in options if o["feasible"]]
                        chosen = max(feasible, key=lambda o: o["sample_size_per_arm"]) if feasible else None
                        if comparison.get("slot_options") != options or comparison.get("selected_slot") != (chosen["slot"] if chosen else None):
                            fail("test_feasibility", "exclusive_slot_selection", f"{source}: selected {comparison.get('selected_slot')} vs raw feasible {chosen['slot'] if chosen else None}; options={options}", [source])
                        if chosen and (comparison.get("estimated_cost_usd") != chosen["total_two_arm_cost_usd"] or
                                       comparison.get("estimated_result_date") != chosen["estimated_result_date"] or
                                       comparison.get("sample_size_per_arm") != chosen["sample_size_per_arm"]):
                            fail("test_feasibility", "exclusive_slot_cost_timing", f"{source}: selected slot cost/sample/result mismatch", [source])
    for metric in plan["decision_metrics_json"]:
        if (metric["scope"]["scope_id"], metric["ad_variant_id"]) not in keys:
            continue
        analysis = metric.get("requested_analysis", {})
        sensitivity = analysis.get("one_additional_adverse_event")
        sec = metric["secondary"]
        if sensitivity and sec["numerator"] is not None and sec["denominator"]:
            adverse = sec["numerator"] + 1 if request.secondary_operator == "<=" else max(0, sec["numerator"] - 1)
            rate = Decimal(adverse) * 100 / Decimal(sec["denominator"])
            if sensitivity["numerator"] != adverse or abs(Decimal(str(sensitivity["rate_pct"])) - rate) > Decimal("0.000001"):
                fail("reasoning", "adverse_event_sensitivity", f"{metric['scope']['scope_id']}/{metric['ad_variant_id']} expected adverse numerator={adverse} and rate={rate}; got {sensitivity}", metric["source_ids"], steps=[e["step"] for e in by_tool["requested_analysis"]])
    # Enumerate all independently feasible single-block choices for each objective.
    one_block = explicit_single_block(request.question)
    if one_block:
        raw_pairs = {(row["scope_id"], row["ad_id"]) for row in audit.rows(
            "SELECT DISTINCT d.scope_id, d.ad_id FROM delivery_report.delivery_report d "
            "JOIN case_scopes.case_scopes s ON s.scope_id=d.scope_id "
            "JOIN ads.ads a ON a.ad_id=d.ad_id "
            "WHERE s.case_id=? AND s.eligible=1 AND a.campaign_id=? AND a.ad_source='campaign' "
            "AND d.delivery_date<=?", (request.case_id, request.campaign_id, request.as_of))}
        metric_pairs = {(m["scope"]["scope_id"], m["ad_variant_id"]) for m in plan["decision_metrics_json"]}
        missing = raw_pairs - metric_pairs
        if missing:
            fail("optimization_objective", "single_block_candidate_coverage",
                 f"Raw eligible campaign pairs omitted from decision metrics: {sorted(missing)}",
                 [item for pair in sorted(missing) for item in pair])
        options = raw_block_options(audit, request, plan)
        selected = allocations[0] if len(allocations) == 1 else None
        chosen = next((o for o in options if selected and o["scope_id"] == selected["scope"]["scope_id"] and o["ad_id"] == selected["ad_variant_id"] and o["price"] == Decimal(str(selected["allocation_usd"]))), None)
        best = (min(options, key=lambda o: o["score"]) if request.objective == "cost_per_outcome" else max(options, key=lambda o: o["score"])) if options else None
        if len(allocations) > 1 or (selected and chosen is None) or (best and not chosen) or (best and chosen and ((best["score"] < chosen["score"]) if request.objective == "cost_per_outcome" else (best["score"] > chosen["score"]))):
            fail("optimization_objective", "single_block_exact_enumeration", f"Selected {selected['ad_variant_id'] if selected else 'none/multiple'}; independently best {best['ad_id'] if best else 'none'} in {best['scope_id'] if best else 'none'} for {request.objective}; options={len(options)}", (chosen["source_ids"] if chosen else []) + (best["source_ids"] if best else []), steps=[e["step"] for e in by_tool["discrete_policy"]])
    return findings


def semantic_dimensions(request, plan, events, findings):
    """Separate proven checks from applicable semantic work not yet audited."""
    rules = {f["affected_rule"] for f in findings}
    categories = {f["category"] for f in findings}

    def dimension(completed=(), pending=(), applicable=True, failed=False):
        completed, pending = list(completed), list(pending)
        status = "not_applicable" if not applicable else "failed" if failed else "pending" if pending else "checked"
        return {"status": status, "completed_checks": completed, "pending_checks": pending}

    comparisons = plan["comparisons_json"]
    completed = [c for c in comparisons if c.get("status") == "analyzed"]
    proposed = [c for c in comparisons if c.get("status") == "proposed"]
    policy = next((e["result"] for e in events if e["tool"] == "request_policy"), {})
    one_block = explicit_single_block(request.question)
    block_checked = one_block
    media_cited = any(r["source_id"].startswith("media/") and "Verified SHA-256 " in r["detail"]
                      for r in plan["evidence_refs_json"])
    media_asked = bool(re.search(r"\b(?:video|clip|frame|opening|image|visual|creative|carousel|caption|scene|sound)\b",
                                request.question, re.I))
    quoted = bool(re.search(r"(?:requires? at least|minimum of)\s+\$\d+(?:\.\d+)?\s+of media per arm",
                            request.question, re.I))
    return {
        "evidence_validity": dimension(
            ["cutoff and raw trace identity", "source ID existence", "media SHA-256 and observation propagation when cited"],
            failed=bool(categories & {"evidence_integrity", "quote_precedence"})),
        "metric_correctness": dimension(
            ["raw outcome and secondary counts", "review-window gate", "signed-value arithmetic", "funded sensitivity when present"],
            failed=bool(categories & {"signed_financial_terms", "allocation_or_metric"}) or "adverse_event_sensitivity" in rules),
        "allocation_feasibility": dimension(
            ["eligible campaign/scope", "budget residual", "scope and ad caps", "capacity and confirmed evidence"],
            failed=bool(categories & {"allocation", "allocation_or_metric", "quote_precedence"})),
        "objective_optimality": dimension(
            ["independent one-block exact enumeration"] if block_checked else [],
            [] if block_checked else ["mixed continuous/discrete, multiple blocks and global objective optimum"],
            failed=bool(rules & {"single_block_exact_enumeration", "single_block_candidate_coverage"})),
        "comparison_validity": dimension(
            ["visible two-arm IDs, design fields and settled counts", "overlap warning, catalog change identity and observed better arm"] if completed else [],
            ["full assignment reconciliation, delivered payload, held-fixed comparability and isolated causal scope"] if completed else [],
            applicable=bool(completed), failed=bool(categories & {"reasoning"}) and any(r.startswith("completed_") or r in
                {"comparison_citation", "contaminated_assignment", "catalog_change_identity", "unsupported_element_causality"} for r in rules)),
        "test_feasibility": dimension(
            (["two explicit arms"] + (["quoted two-arm minimum and one-time fee"] if quoted else [])) if proposed else [],
            (["alternative price formats and sample size", "parallel/sequential delivery, reporting lag and result deadline"]
             + ([] if quoted else ["two-arm price or explicit unpriced uncertainty"])) if proposed else [],
            applicable=bool(proposed), failed=bool(rules & {"quoted_two_arm_cost", "proposed_two_arms", "signed_slot_schedule",
                "exclusive_slot_selection", "exclusive_slot_cost_timing"})),
        "creative_evidence": dimension(
            ["hash-bound visual observation propagated with source method and limits"] if media_cited else [],
            ["requested visual/audio segment and creative recommendation relevance"] if media_asked or media_cited else [],
            applicable=media_asked or media_cited,
            failed=bool(rules & {"media_observation_binding", "signed_render_crop"})),
        "question_completeness": dimension(
            [], ["all request-specific constraints, peer comparability and rationale remain to be independently reviewed"]),
    }


def scored_main(dataset, output, run_dir):
    dataset, output, run_dir = Path(dataset), Path(output), Path(run_dir)
    requests = load_requests(dataset / "marketing_requests.csv")
    plans = {r["case_id"]: r for r in validate_csv(output, requests)}
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    for path, expected in ((output, manifest["output_sha256"]), (run_dir / "traces.jsonl", manifest["trace_sha256"])):
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Run artifact hash mismatch: " + str(path))
    for relative, digest in manifest["input_hashes"].items():
        if hashlib.sha256((dataset / relative).read_bytes()).hexdigest() != digest:
            raise ValueError("Input changed since run: " + relative)
    for relative, digest in manifest["code_hashes"].items():
        if hashlib.sha256((Path(__file__).parents[1] / relative).read_bytes()).hexdigest() != digest:
            raise ValueError("Code changed since run; regenerate output: " + relative)
    events = defaultdict(list)
    for line in (run_dir / "traces.jsonl").read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        events[event["case_id"]].append(event)
    verdicts, inventory = [], []
    audit = RawAudit(dataset)
    try:
        for request in requests:
            findings = scored_checks(audit, request, plans[request.case_id], events[request.case_id], dataset)
            for finding in findings:
                inventory.append({"case_id": request.case_id, **finding,
                                  "suggested_systemic_fix": {"optimization_objective": "Use objective-specific full-block selection.",
                                     "evidence_integrity": "Correct cutoff, retrieval, and citations at the source.",
                                     "reasoning": "Tie each comparison claim to two visible arms and a valid design.",
                                     "allocation": "Enforce shared eligibility and spend ledgers.",
                                     "allocation_or_metric": "Correct raw metric aggregation or spend constraints.",
                                     "signed_financial_terms": "Parse each ad-specific signed amount, including abbreviated second terms, before ranking.",
                                     "test_feasibility": "Parse quoted per-arm minimum and one-time fee; compare total only to post-rollout residual.",
                                     "creative_clearance": "Tie the funded creative recommendation to the current signed render and caption requirement."}.get(finding["category"], "Investigate source rule and rerun.")})
            relevant = sorted({sid for f in findings for sid in f["source_ids"]} |
                              {sid for m in plans[request.case_id]["decision_metrics_json"] for sid in m["source_ids"]} |
                              {r["source_id"] for r in plans[request.case_id]["evidence_refs_json"] if r["source_id"].startswith("ad-limit_")})
            dimensions = semantic_dimensions(request, plans[request.case_id], events[request.case_id], findings)
            verdicts.append({"case_id": request.case_id, "verdict": "FAIL" if findings else
                             ("PASS" if all(d["status"] in ("checked", "not_applicable") for d in dimensions.values()) else "NEEDS_REVIEW"),
                             "reasons": findings if findings else ["Automated checks passed; question-specific semantics, causal claims, media observations and full test feasibility remain unverified."],
                             "evidence_ids": relevant,
                             "trace_steps": [e["step"] for e in events[request.case_id]],
                             "dimensions": dimensions,
                             "unverified": [name for name, detail in dimensions.items() if detail["status"] == "pending"]})
    finally:
        audit.close()
    (run_dir / "verdicts.json").write_text(json.dumps(verdicts, indent=2) + "\n", encoding="utf-8", newline="\n")
    (run_dir / "failure_inventory.json").write_text(json.dumps(inventory, indent=2) + "\n", encoding="utf-8", newline="\n")
    coverage = {name: {status: sum(v["dimensions"][name]["status"] == status for v in verdicts)
                       for status in ("checked", "pending", "not_applicable", "failed")}
                for name in verdicts[0]["dimensions"]}
    summary = {"run_id": manifest["run_id"], "cases": len(verdicts), "PASS": sum(v["verdict"] == "PASS" for v in verdicts),
               "FAIL": sum(v["verdict"] == "FAIL" for v in verdicts),
               "NEEDS_REVIEW": sum(v["verdict"] == "NEEDS_REVIEW" for v in verdicts),
               "findings": len(inventory), "dimension_coverage": coverage}
    (run_dir / "evaluation_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    lines = ["# Scored independent evaluation", "", f"Run `{manifest['run_id']}`; output SHA-256 `{manifest['output_sha256']}`.", "",
             f"PASS {summary['PASS']}; FAIL {summary['FAIL']}; NEEDS_REVIEW {summary['NEEDS_REVIEW']}. Not an official score.", "",
             "Automated checks use raw request CSV, read-only SQLite and actual traces. NEEDS_REVIEW cases have no proven error but incomplete semantic coverage. Details are in this run's verdicts.json and failure_inventory.json.", "",
             "| Case | Verdict | Reason | Evidence IDs | Trace steps |", "|---|---|---|---|---|"]
    for verdict in verdicts:
        reason = "; ".join(x["reproducible_failing_check"] if isinstance(x, dict) else x for x in verdict["reasons"]).replace("|", "/")
        lines.append(f"| {verdict['case_id']} | {verdict['verdict']} | {reason} | {', '.join(verdict['evidence_ids'])} | {len(verdict['trace_steps'])} ({min(verdict['trace_steps']) if verdict['trace_steps'] else '-'}–{max(verdict['trace_steps']) if verdict['trace_steps'] else '-'}) |")
    (Path(__file__).parent / "evaluation.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary))
    return 0


def main(dataset, output, run_dir):
    dataset, run_dir = Path(dataset), Path(run_dir)
    requests = load_requests(dataset / "sample_marketing_requests.csv")
    plans = {r["case_id"]: r for r in validate_csv(output, requests)}
    with (dataset / "sample_output.csv").open(encoding="utf-8", newline="") as stream:
        samples = {r["case_id"]: r for r in csv.DictReader(stream)}
    events = defaultdict(list)
    with (run_dir / "traces.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            event = json.loads(line)
            events[event["case_id"]].append(event)
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    if hashlib.sha256(Path(output).read_bytes()).hexdigest() != manifest["output_sha256"] or hashlib.sha256((run_dir / "traces.jsonl").read_bytes()).hexdigest() != manifest["trace_sha256"]:
        raise ValueError("Run artifact hash mismatch")
    for relative, digest in manifest["input_hashes"].items():
        if hashlib.sha256((dataset / relative).read_bytes()).hexdigest() != digest:
            raise ValueError("Input changed since run: " + relative)
    for relative, digest in manifest["code_hashes"].items():
        if hashlib.sha256((Path(__file__).parents[1] / relative).read_bytes()).hexdigest() != digest:
            raise ValueError("Code changed since run; regenerate output: " + relative)
    verdicts, matched_metrics = [], 0
    audit = RawAudit(dataset)
    try:
        for request in requests:
            plan, sample = plans[request.case_id], samples[request.case_id]
            errors = audit.audit(request, plan, events[request.case_id])
            differences, matched = compare_sample(plan, sample)
            matched_metrics += matched
            expected_tests = sum(c["status"] == "proposed" for c in json.loads(sample["comparisons_json"]))
            expected_completed = {c["comparison_id"] for c in json.loads(sample["comparisons_json"]) if c["status"] == "analyzed"}
            actual_completed = {c["comparison_id"] for c in plan["comparisons_json"] if c["status"] == "analyzed"}
            limitations = ["Additional requested analysis and rationale need semantic review; visual content not inspected."]
            if expected_tests:
                limitations.append(f"Worked example has {expected_tests} proposed test(s); MVP does not generate proposed tests.")
            if expected_completed - actual_completed:
                limitations.append("Missing worked completed comparison: " + ", ".join(sorted(expected_completed - actual_completed)))
            verdicts.append({"case_id": request.case_id, "core_verdict": "PASS" if not errors and not differences else "FAIL",
                             "semantic_verdict": "NEEDS_REVIEW", "raw_audit_errors": errors,
                             "sample_differences": differences, "limitations": limitations,
                             "trace_steps": len(events[request.case_id]), "worked_metrics_checked": matched})
    finally:
        audit.close()
    passed = sum(v["core_verdict"] == "PASS" for v in verdicts)
    lines = ["# Phase 2 sample regression report", "", f"Run: `{manifest['run_id']}`. Output SHA-256: `{manifest['output_sha256']}`.", "",
             f"Core checks: **{passed}/{len(verdicts)} pass**; **{matched_metrics} worked-example candidate metrics checked**. All 37 cases remain NEEDS_REVIEW for complete semantic correctness. This is not an official score or a scored-run evaluator.", "",
             "Checks: exact allocation/residual mapping (order ignored); worked metric values within 0.00501 rounding tolerance, statuses and gates; independent raw-SQL latest reports, outcome/secondary arithmetic, campaign/scope eligibility, shared/ad/capacity limits, trace sequence and cutoff, final-plan/CSV identity, and run hashes.", "",
             "Independent audit is an MVP and shares schema parsing only with the agent. It does not establish optimality for arbitrary natural-language constraints, creative causality, all evidence-reference correctness, or test feasibility. Basic comparisons report both arms but need design-validity and multi-cohort semantic review.", "",
             "| Case | Core | Full semantics | Worked metrics | Trace steps | Remaining review / differences |", "|---|---|---|---:|---:|---|"]
    for v in verdicts:
        details = " ".join(v["raw_audit_errors"] + v["sample_differences"] + v["limitations"]).replace("|", "/")
        lines.append(f"| {v['case_id']} | {v['core_verdict']} | {v['semantic_verdict']} | {v['worked_metrics_checked']} | {v['trace_steps']} | {details} |")
    (Path(__file__).parent / "sample_regression.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    (run_dir / "verdicts.json").write_text(json.dumps(verdicts, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"core_pass": passed, "cases": len(verdicts), "worked_metrics_checked": matched_metrics,
                      "semantic_review_required": len(verdicts)}))
    for verdict in verdicts:
        if verdict["core_verdict"] == "FAIL":
            print(json.dumps(verdict))
    return 0 if passed == len(verdicts) else 1


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("sample", "scored"), default="sample")
    parser.add_argument("--dataset", type=Path, default=root / "dataset")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--run-dir", type=Path)
    args = parser.parse_args()
    if args.mode == "scored":
        directory = args.run_dir or Path(__file__).parent / "phase4_baseline"
        raise SystemExit(scored_main(args.dataset, args.output or directory / "output.csv", directory))
    raise SystemExit(main(args.dataset, args.output or root / "sample-generated.csv",
                          args.run_dir or Path(__file__).parent / "sample_run"))
