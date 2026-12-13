"""Output schema and budget invariants, independently of ranking policy."""
import csv
import json
import math
from collections import defaultdict
from models import dec

HEADER = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json",
          "creative_recommendations_json", "comparisons_json", "evidence_refs_json", "rationale"]
STATUSES = {"confirmed", "pending", "unavailable", "partial_window", "projected"}


def _finite(value):
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Non-finite output number")
    if isinstance(value, dict):
        for v in value.values():
            _finite(v)
    elif isinstance(value, list):
        for v in value:
            _finite(v)


def validate_plan(plan, request):
    if set(plan) != set(HEADER) or plan["case_id"] != request.case_id:
        raise ValueError("Output keys or case ID do not match")
    _finite(plan)
    for key in HEADER:
        if key.endswith("_json") and (not isinstance(plan[key], list) or not all(isinstance(x, dict) for x in plan[key])):
            raise ValueError(key + " must be an array of objects")
    if not isinstance(plan["rationale"], str) or not plan["rationale"].strip():
        raise ValueError("Rationale missing")
    seen, spent = set(), dec(0)
    metrics = {}
    for metric in plan["decision_metrics_json"]:
        key = metric["ad_variant_id"], metric["scope"]["scope_id"]
        if key in metrics:
            raise ValueError("Duplicate decision metric")
        metrics[key] = metric
        for kind in ("primary", "secondary"):
            m = metric[kind]
            if not {"name", "value", "unit", "status"} <= m.keys() or m["status"] not in STATUSES:
                raise ValueError("Invalid metric schema/status")
            if m["value"] is not None and (isinstance(m["value"], bool) or not isinstance(m["value"], (int, float))):
                raise ValueError("Metric value must be numeric or null")
        secondary = metric["secondary"]
        if secondary["operator"] != request.secondary_operator or dec(secondary["limit"]) != request.secondary_limit_pct:
            raise ValueError("Incorrect secondary constraint")
        if secondary["meets_limit"] is not None and type(secondary["meets_limit"]) is not bool:
            raise ValueError("Invalid gate type")
    for allocation in plan["allocations_json"]:
        key = allocation["ad_variant_id"], allocation["scope"]["scope_id"]
        amount = dec(allocation["allocation_usd"])
        if key in seen or amount <= 0 or amount * 100 != (amount * 100).to_integral_value():
            raise ValueError("Duplicate or invalid allocation")
        seen.add(key)
        spent += amount
        metric = metrics.get(key)
        if not metric or metric["primary"]["status"] != "confirmed" or metric["secondary"]["status"] != "confirmed" or metric["secondary"]["meets_limit"] is not True:
            raise ValueError("Unsupported funded metric")
    residual = dec(plan["unallocated_budget_usd"])
    if residual < 0 or spent + residual != request.budget_usd:
        raise ValueError("Budget does not reconcile")
    for reference in plan["evidence_refs_json"]:
        if not reference.get("source_id") or not reference.get("detail"):
            raise ValueError("Invalid evidence reference")
    for recommendation in plan["creative_recommendations_json"]:
        if not {"ad_variant_id", "element", "proposed_change"} <= recommendation.keys():
            raise ValueError("Invalid creative recommendation")
    for comparison in plan["comparisons_json"]:
        if comparison.get("status") not in {"analyzed", "proposed"}:
            raise ValueError("Invalid comparison status")
        for field in ("arms", "varied", "held_fixed"):
            if not isinstance(comparison.get(field), list) or not all(isinstance(v, str) for v in comparison[field]):
                raise ValueError("Invalid comparison lists")
        if comparison["status"] == "analyzed" and (not comparison.get("comparison_id") or not comparison.get("finding")):
            raise ValueError("Incomplete analyzed comparison")
        if comparison["status"] == "proposed" and (comparison.get("comparison_id") is not None or not comparison.get("decision_rule")):
            raise ValueError("Incomplete proposed comparison")
    return {"structure": "pass", "budget": "pass", "allocations": len(seen)}


def validate_csv(path, requests):
    with open(path, encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != HEADER:
            raise ValueError("CSV header differs from contract")
        rows = list(reader)
    expected = {r.case_id: r for r in requests}
    if len(expected) != len(requests) or len(rows) != len(expected) or {r["case_id"] for r in rows} != set(expected):
        raise ValueError("Case coverage or uniqueness failed")
    for row in rows:
        for key in HEADER:
            if key.endswith("_json"):
                if "\n" in row[key] or "\r" in row[key]:
                    raise ValueError("JSON cell must be one line")
                row[key] = json.loads(row[key])
        validate_plan(row, expected[row["case_id"]])
    if b"\r" in open(path, "rb").read():
        raise ValueError("CSV is not LF-only")
    return rows
