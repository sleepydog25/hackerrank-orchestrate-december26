"""Basic completed-design reporting. No inferred visual observations or causal claims."""
from collections import defaultdict
from metrics import calculate


def analyze(request, records, deliveries, reports, ads=(), scopes=(), allocations=(), segments=()):
    designs = defaultdict(list)
    by_id = {d["delivery_id"]: d for d in deliveries}
    by_ad = {a["ad_id"]: a for a in ads}
    by_scope = {s["scope_id"]: s for s in scopes}
    funded_ids = {a["ad_variant_id"] for a in allocations}
    for row in records:
        designs[row["comparison_id"]].append(row)
    result, limitations = [], []
    for comparison_id, design in sorted(designs.items()):
        arms = defaultdict(list)
        for row in design:
            arms[row["arm_id"]].append(row["delivery_id"])
        if len(arms) < 2 or any(did not in by_id for ids in arms.values() for did in ids):
            limitations.append(f"{comparison_id}: incomplete visible design or out-of-scope arm; no finding asserted")
            continue
        arm_metrics, findings = [], []
        for arm_id, ids in sorted(arms.items()):
            metric = calculate(request, [by_id[did] for did in ids],
                               [r for r in reports["outcome_reports"] if r["delivery_id"] in ids],
                               [r for r in reports["secondary_reports"] if r["delivery_id"] in ids])
            p, s = metric["primary"], metric["secondary"]
            arm_segments = sorted((segment for segment in segments if segment["delivery_id"] in ids),
                                  key=lambda segment: (segment["segment_start_ms"], segment["segment_end_ms"]))
            intervals = []
            for segment in arm_segments:
                start, end = segment["segment_start_ms"] / 1000, segment["segment_end_ms"] / 1000
                if intervals and start <= intervals[-1][1]:
                    intervals[-1][1] = max(intervals[-1][1], end)
                else:
                    intervals.append([start, end])
            arm_metrics.append({"arm_id": arm_id, "delivery_ids": ids, "primary": p, "secondary": s,
                                "source_ids": metric["source_ids"],
                                "playback_intervals_original_seconds": intervals,
                                "segment_source_ids": [s["segment_report_id"] for s in arm_segments],
                                "segment_engagement": {"playbacks_at_start": arm_segments[0]["playbacks_at_start"],
                                                       "playbacks_at_end": arm_segments[-1]["playbacks_at_end"],
                                                       "cta_clicks": sum(s["cta_clicks"] for s in arm_segments)} if arm_segments else None})
            findings.append(f"{arm_id}: spend ${p['spend_usd']:g}; qualifying outcomes {p['qualifying_outcomes']}; "
                            f"{p['name']}={p['value']} ({p['status']}); {s['name']}={s['value']}% "
                            f"({s['numerator']}/{s['denominator']}, {s['status']}); meets limit={s['meets_limit']}."
                            + (f" Segment records cover original-video intervals {intervals}; engagement counts are not visual content evidence."
                               if intervals else ""))
        arm_names = sorted(arms)
        arm_ads = {arm: {by_id[did]["ad_id"] for did in arms[arm]} for arm in arm_names}
        changed_fields = []
        if len(arm_names) == 2 and all(len(arm_ads[arm]) == 1 for arm in arm_names):
            a, b = (by_ad.get(next(iter(arm_ads[arm]))) for arm in arm_names)
            if a and b:
                for field in ("ad_copy", "cta", "media_path"):
                    if a[field] != b[field]:
                        changed_fields.append(field)
        compared_scope_fields = ("country", "region", "audience", "platform", "channel", "device", "os", "language", "age_band")
        mismatched_fields = []
        for field in compared_scope_fields:
            arm_values = [{by_scope[by_id[did]["scope_id"]][field] for did in arms[arm] if by_id[did]["scope_id"] in by_scope}
                          for arm in arm_names]
            if len(arm_values) == 2 and (len(arm_values[0]) != 1 or arm_values[0] != arm_values[1]):
                mismatched_fields.append(field)
        assignment = " ".join(str(r["assignment_method"]) for r in design).lower()
        contaminated = any(x in assignment for x in ("no cross-list", "open countertop", "repeat shoppers", "overlap", "not randomized"))
        randomized = not contaminated and ("random" in assignment or "mutually exclusive" in assignment)
        definitions = {r["measurement_definition"] for r in reports["outcome_reports"]
                       if r["delivery_id"] in {did for ids in arms.values() for did in ids} and r["event"] == request.success_event}
        windows = {r["window_days"] for r in reports["secondary_reports"]
                   if r["delivery_id"] in {did for ids in arms.values() for did in ids} and r["metric"] == request.secondary_metric}
        compatible_measurement = len(definitions) == 1 and len(windows) == 1
        if contaminated:
            causal_status = "contaminated_or_observational"
        elif randomized and not mismatched_fields and compatible_measurement:
            causal_status = "randomized_full_ad_comparison"
        else:
            causal_status = "causal_identification_unverified"
        winner = None
        if len(arm_metrics) == 2 and all(m["primary"]["status"] == "confirmed" and m["secondary"]["meets_limit"] is True
                                         and m["primary"]["value"] is not None for m in arm_metrics):
            a, b = arm_metrics
            if a["primary"]["value"] != b["primary"]["value"]:
                better = min if request.objective == "cost_per_outcome" else max
                winner = better(arm_metrics, key=lambda m: m["primary"]["value"])["arm_id"]
        interpretation = (f"{winner} has the better observed {request.objective} and both arms meet the secondary gate. "
                          if winner else "The observed arms do not establish a settled, gate-passing winner. ")
        if causal_status == "contaminated_or_observational":
            interpretation += "Assignment overlap or incomplete cross-list reconciliation prevents causal credit."
        elif causal_status == "randomized_full_ad_comparison":
            interpretation += "Randomized assignment supports a full delivered-ad comparison; an individual element remains unproven without a payload isolation audit."
        else:
            interpretation += "Assignment or measurement comparability is insufficient for a causal claim."
        decision_impact = (f"Funded ad IDs {sorted(funded_ids & arm_ads[winner])} occur in the observed better arm."
                           if winner and funded_ids & arm_ads[winner] else
                           "The observed better arm is not a funded ad in this plan." if winner else
                           "No completed-arm winner is used to justify additional spend.")
        result.append({"status": "analyzed", "comparison_id": comparison_id, "arms": arm_names,
                       "varied": sorted({r["changed_element"] for r in design}),
                       "held_fixed": sorted({r["held_fixed"] for r in design}),
                       "assignment_method": sorted({r["assignment_method"] for r in design}),
                       "catalog_changed_fields": changed_fields,
                       "scope_mismatches": mismatched_fields,
                       "measurement_compatible": compatible_measurement,
                       "causal_status": causal_status,
                       "observed_better_arm": winner,
                       "interpretation": interpretation,
                       "decision_impact": decision_impact,
                       "arm_metrics": arm_metrics,
                       "finding": " ".join(findings) + " " + interpretation + " " + decision_impact
                       + " no individual creative element is credited with causation."})
    return result, limitations
