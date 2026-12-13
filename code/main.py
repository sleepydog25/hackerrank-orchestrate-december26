"""Programmatic plan_case API and reproducible sample/scored batch CLI."""
import argparse
import csv
import hashlib
import json
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from comparisons import analyze
from decision_policy import analyze_terms, allocate_discrete
from reasoning import requested_analysis, propose_test
from models import Request, number
from planner import allocate, build_candidates, decision_metrics
from tools import EvidenceTools
from tracing import Trace, fingerprint
from validation import HEADER, validate_csv, validate_plan

ROOT = Path(__file__).resolve().parent.parent


def plan_case(request, tools, trace=None):
    """Return one contract row (JSON fields are native arrays).

    Malformed requests raise before processing. Evidence/decision failures produce
    an explicitly withheld plan with the original budget, never invented funding.
    """
    request = request if isinstance(request, Request) else Request.from_row(request)
    trace = trace or Trace("api", request.case_id)
    previous_trace = tools.trace
    tools.trace = trace
    try:
        trace("request", {"as_of": request.as_of}, {"case_id": request.case_id, "campaign_id": request.campaign_id,
              "question": request.question, "objective": request.objective, "budget_usd": number(request.budget_usd),
              "success_event": request.success_event, "secondary_metric": request.secondary_metric,
              "secondary_operator": request.secondary_operator, "secondary_limit_pct": number(request.secondary_limit_pct)})
        brief = tools.get_brief(request.campaign_id)
        scopes = tools.get_scopes(request.case_id)
        if not scopes:
            raise ValueError("No scopes for request")
        deliveries = tools.get_deliveries([s["scope_id"] for s in scopes], request.as_of)
        ids = [d["delivery_id"] for d in deliveries]
        reports = tools.get_reports(ids, request.as_of)
        limits = tools.get_limits([s["scope_id"] for s in scopes], request.as_of)
        ads = tools.inspect_creative([d["ad_id"] for d in deliveries])
        designs = tools.get_comparisons(ids, request.as_of)
        segments = tools.get_segments(ids, request.as_of)
        candidates = build_candidates(request, scopes, deliveries, ads, reports, limits)
        policy = analyze_terms(request, candidates)
        trace("request_policy", {"as_of": request.as_of}, policy)
        metrics = decision_metrics(candidates)
        trace("calculate_metrics", {"success_event": request.success_event, "as_of": request.as_of}, metrics)
        if policy["discrete"]:
            allocations, residual, steps, policy_result = allocate_discrete(request, candidates)
            trace("discrete_policy", {}, policy_result)
        else:
            allocations, residual, steps = allocate(request, candidates)
        trace("allocate", {"policy": "continuous positive marginal benefit, stable scope/ad tie break"}, steps)
        comparisons, limitations = analyze(request, designs, deliveries, reports, ads, scopes, allocations, segments)
        analysis = requested_analysis(request, candidates, allocations)
        proposed = propose_test(request, candidates, allocations, residual)
        if proposed:
            comparisons.append(proposed)
        trace("requested_analysis", {}, analysis)
        limitations.extend([
            "MVP: additional natural-language constraints and requested sensitivity calculations require semantic review.",
            "Proposed-test price and timing, peer benchmarking and uninspected media remain subject to question-specific review.",
        ])
        trace("comparisons", {"as_of": request.as_of}, {"comparisons": comparisons, "limitations": limitations})
        funded_ads = {a["ad_variant_id"] for a in allocations}
        creative = [{"ad_variant_id": ad["ad_id"], "element": "existing copy and CTA",
                     "proposed_change": "Retain the observed copy and CTA for the supported placement. Inspect any unobserved visual before making a visual claim.",
                     "reference": {"ad_copy": ad["ad_copy"], "cta": ad["cta"]}, "source_id": ad["ad_id"]}
                    for ad in ads if ad["ad_id"] in funded_ads]
        for ad in ads:
            if ad["ad_id"] not in funded_ads:
                continue
            for media in ad["media_files"]:
                if "verified_observation" in media:
                    creative.append({"ad_variant_id": ad["ad_id"], "element": "inspected media frames" if media["path"].lower().endswith(".mp4") else "inspected still image",
                                     "proposed_change": "Keep this observed visual as a reference for a controlled single-element image test; compare settled qualifying outcomes and the secondary gate before changing spend.",
                                     "reference": media["path"] + ": " + media["verified_observation"]["observation"],
                                     "source_id": ad["ad_id"]})
        clearance_requirements = []
        for candidate in candidates:
            if not any(a["ad_variant_id"] == candidate["ad_variant_id"] and
                       a["scope"]["scope_id"] == candidate["scope"]["scope_id"] for a in allocations):
                continue
            limit = candidate.get("limit")
            reason = limit["reason"] if limit else ""
            crop = re.search(r"only cleared render.*?top\s+(\d+)%", reason, re.I)
            if crop:
                caption = re.search(r"supplied\s+([A-Za-z]+)\s+caption", reason, re.I)
                caption_name = (caption.group(1) + " ") if caption else ""
                instruction = (f"Before go-live, use only the top {crop.group(1)}% of the original image height; "
                               f"keep the supplied {caption_name}caption and CTA unchanged; exclude artwork that shows another store address. "
                               "Fund only the signed cleared render.")
                creative.append({"ad_variant_id": candidate["ad_variant_id"], "element": "signed image render and caption",
                                 "proposed_change": instruction, "reference": reason,
                                 "source_id": limit["limit_id"]})
                clearance_requirements.append(instruction)
        evidence = {}
        def cite(source_id, detail):
            evidence[source_id] = {"source_id": source_id, "detail": detail}
        cite(brief["source_id"], "Shared campaign brief retrieved; request budget, event and quality gate govern this decision.")
        for scope in scopes:
            cite(scope["scope_id"], f"{scope['region']}; audience={scope['audience']}; channel={scope['channel']}; "
                 f"eligible={scope['eligible']}; shared cap={scope['max_spend_usd']} USD.")
        for ad in ads:
            cite(ad["ad_id"], f"Catalog source={ad['ad_source']}, campaign={ad['campaign_id']}; copy={ad['ad_copy']}; CTA={ad['cta']}. " + ad["inspection"])
            for media in ad["media_files"]:
                if "verified_observation" in media:
                    observation = media["verified_observation"]
                    cite(media["path"], "Verified SHA-256 " + media["sha256"] + "; method=" + observation["method"]
                         + "; bounds=" + str(observation["bounds"]) + "; observed=" + observation["observation"]
                         + "; limitations=" + observation["limitations"])
        for d in deliveries:
            cite(d["delivery_id"], f"Observed {d['ad_id']} in {d['scope_id']} on {d['delivery_date']}; spend={d['spend_usd']} USD.")
        for segment in segments:
            cite(segment["segment_report_id"],
                 f"Engagement only for delivery {segment['delivery_id']} original-video interval "
                 f"{segment['segment_start_ms'] / 1000:g}–{segment['segment_end_ms'] / 1000:g}s: "
                 f"playbacks {segment['playbacks_at_start']} to {segment['playbacks_at_end']}, "
                 f"CTA clicks {segment['cta_clicks']}; not proof of visual or audio content.")
        used_ids = {sid for m in metrics for sid in m["source_ids"]}
        for report in reports["outcome_reports"]:
            if report["report_id"] in used_ids:
                cite(report["report_id"], f"Latest visible {report['event']}: count={report['count']}; published={report['reported_on']}; "
                     f"expected settlement={report['settles_on']}; definition={report['measurement_definition']}.")
        for report in reports["secondary_reports"]:
            if report["report_id"] in used_ids:
                cite(report["report_id"], f"Latest visible {report['metric']}: {report['numerator']}/{report['denominator']}; "
                     f"window={report['window_days']} days; published={report['reported_on']}; expected settlement={report['settles_on']}.")
        for limit in limits:
            cite(limit["limit_id"], f"Current {limit['scope_id']}/{limit['ad_id']} cap={limit['max_spend_usd']} USD; "
                 f"capacity={limit['remaining_capacity']}; effective={limit['effective_on']}; published={limit['reported_on']}; {limit['reason']}")
        for comparison in comparisons:
            if comparison["status"] == "analyzed":
                cite(comparison["comparison_id"], "Visible completed arm design; both-arm counts and metric statuses reported in comparisons.")
        trace("creative_review", {}, {"verified": "catalog copy/CTA and hash-matched observations only", "segment_records_retrieved": len(segments),
                                     "visual_claims": [], "recommendations": creative})
        rollout = "; ".join(f"{a['ad_variant_id']} in {a['scope']['scope_id']}: ${a['allocation_usd']:g}" for a in allocations) or "no supported rollout"
        excluded = sum(bool(c["exclusions"]) for c in candidates)
        rationale = (f"At {request.as_of}, optimize {request.objective} using {request.success_event}. "
                     f"Book {rollout}. Funded cohorts have confirmed {request.secondary_metric} {request.secondary_operator} "
                     f"{request.secondary_limit_pct}% and stay within scope/ad/capacity limits. "
                     f"Leave ${residual} of ${request.budget_usd} unallocated; {excluded} candidates excluded by evidence, eligibility, benefit or headroom. "
                     "Pending reports are not treated as zero. Allocation assumes continuous spend at historical efficiency. "
                     "Additional question-specific calculations and creative/test feasibility remain for semantic review.")
        if analysis["funded_cohorts"]:
            rationale += " Funded-cohort sensitivity and compatible pooled figures are reported in decision metrics."
        if proposed:
            rationale += f" A controlled future test is proposed; quoted feasibility is {proposed['feasibility_status']}."
            if proposed.get("selected_slot"):
                rationale += (f" The {proposed['selected_slot']} two-arm slot costs ${proposed['estimated_cost_usd']:g} total, "
                              f"requires {proposed['sample_size_per_arm']} per arm and reports by {proposed['estimated_result_date']}.")
            elif proposed.get("feasibility_status") == "no_feasible_slot":
                rationale += " No signed slot meets the audience and result-date constraints; hold the trial until inventory or timing changes."
        if clearance_requirements:
            rationale += " Go-live is conditional on the signed creative clearance: " + " ".join(clearance_requirements)
        for metric in metrics:
            extra = next((x for x in analysis["funded_cohorts"] if x["scope_id"] == metric["scope"]["scope_id"] and x["ad_variant_id"] == metric["ad_variant_id"]), None)
            if extra:
                metric["requested_analysis"] = extra
        if analysis["pooled"]:
            rationale += " Compatible selected cohorts pool by summed outcomes, spend and review counts: " + "; ".join(
                f"{p['ad_variant_id']} {p['confirmed_outcomes']} outcomes/${p['historical_spend_usd']:g}, "
                f"secondary {p['secondary_numerator']}/{p['secondary_denominator']}" for p in analysis["pooled"]) + "."
        plan = dict(zip(HEADER, [request.case_id, allocations, number(residual), metrics, creative, comparisons,
                                list(evidence.values()), rationale]))
        validation = validate_plan(plan, request)
        trace("validation", {}, validation)
        trace("final_plan", {}, plan)
        trace("usage", {}, {"model_calls": 0, "input_tokens": 0, "output_tokens": 0, "estimated_cost_usd": 0})
        return plan
    except (ValueError, KeyError, TypeError, ArithmeticError, sqlite3.Error) as exc:
        trace("error", {}, {"type": type(exc).__name__, "message": str(exc), "action": "withhold all spend"})
        plan = dict(zip(HEADER, [request.case_id, [], number(request.budget_usd), [], [], [], [],
                                "All spending withheld because evidence or validation failed: " + str(exc)]))
        trace("validation", {}, validate_plan(plan, request))
        trace("final_plan", {}, plan)
        trace("usage", {}, {"model_calls": 0, "input_tokens": 0, "output_tokens": 0, "estimated_cost_usd": 0})
        return plan
    finally:
        tools.trace = previous_trace


def load_requests(path):
    with open(path, encoding="utf-8", newline="") as stream:
        return [Request.from_row(row) for row in csv.DictReader(stream)]


def run(dataset, mode, output, run_dir):
    dataset, output, run_dir = Path(dataset).resolve(), Path(output).resolve(), Path(run_dir).resolve()
    if output.is_relative_to(dataset) or run_dir.is_relative_to(dataset):
        raise ValueError("Outputs must not modify the dataset")
    if mode == "sample" and output == ROOT / "output.csv":
        raise ValueError("Sample mode must not write submission output.csv")
    requests_path = dataset / ("sample_marketing_requests.csv" if mode == "sample" else "marketing_requests.csv")
    requests = load_requests(requests_path)
    if len({r.case_id for r in requests}) != len(requests):
        raise ValueError("Duplicate input case IDs")
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    run_dir.mkdir(parents=True, exist_ok=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    # Bind every supplied input/media byte, but do not read sample answers during planning.
    input_hashes = fingerprint([p for p in dataset.rglob("*") if p.is_file() and p.name != "sample_output.csv"], dataset)
    source_root = Path(__file__).parent
    code_hashes = fingerprint([*source_root.rglob("*.py"), source_root / "media_observations.json"], source_root)
    errors = 0
    with EvidenceTools(dataset) as tools, (run_dir / "traces.jsonl").open("w", encoding="utf-8", newline="\n") as tracefile, output.open("w", encoding="utf-8", newline="") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=HEADER, lineterminator="\n")
        writer.writeheader()
        for request in requests:
            trace = Trace(run_id, request.case_id, tracefile)
            plan = plan_case(request, tools, trace)
            errors += any(e["tool"] == "error" for e in trace.events)
            writer.writerow({key: json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
                             if key.endswith("_json") else value for key, value in plan.items()})
    validate_csv(output, requests)
    manifest = {"run_id": run_id, "mode": mode, "request_count": len(requests), "error_cases": errors,
                "python_version": sys.version, "input_hashes": input_hashes, "code_hashes": code_hashes,
                "output_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
                "trace_sha256": hashlib.sha256((run_dir / "traces.jsonl").read_bytes()).hexdigest(),
                "usage": {"providers": [], "models": [], "model_calls": 0, "input_tokens": 0, "output_tokens": 0,
                          "total_tokens": 0, "average_tokens_per_request": 0, "estimated_cost_usd": 0,
                          "estimated_cost_per_request_usd": 0},
                "usage_scope": "Runtime only; development assistant usage is not measured by this program."}
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: manifest[k] for k in ("run_id", "mode", "request_count", "error_cases", "output_sha256")}))
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=ROOT / "dataset")
    parser.add_argument("--mode", choices=("sample", "scored"), default="sample")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--run-dir", type=Path)
    args = parser.parse_args()
    run(args.dataset, args.mode, args.output or ROOT / ("sample-generated.csv" if args.mode == "sample" else "output.csv"),
        args.run_dir or Path(__file__).parent / "evaluation" / (args.mode + "_run"))
