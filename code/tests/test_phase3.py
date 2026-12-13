"""Contract focused tests for signed terms and discrete bookings."""
import sys
import unittest
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from decision_policy import analyze_terms, allocate_discrete
from main import load_requests, plan_case
from tools import EvidenceTools, validate_media_observations
from tracing import Trace
from reasoning import requested_analysis, propose_test, _dated_test_schedule
from evaluation.main import RawAudit, explicit_single_block, raw_block_options, scored_checks, semantic_dimensions

ROOT = Path(__file__).resolve().parents[2]


class SignedBookingTests(unittest.TestCase):
    def test_one_misroute_is_not_a_single_booking(self):
        requests = {r.case_id: r for r in load_requests(ROOT / "dataset/marketing_requests.csv")}
        self.assertFalse(explicit_single_block(requests["case_642"].question))
        self.assertFalse(explicit_single_block(requests["case_643"].question))
        self.assertTrue(explicit_single_block(requests["case_36"].question))

    def test_explicit_one_block_objective_audit_catches_suboptimal_choice(self):
        request = next(r for r in load_requests(ROOT / "dataset/marketing_requests.csv") if r.case_id == "case_36")
        trace = Trace("regression", request.case_id)
        with EvidenceTools(ROOT / "dataset") as tools:
            plan = plan_case(request, tools, trace)
        events = trace.events
        audit = RawAudit(ROOT / "dataset")
        try:
            options = raw_block_options(audit, request, plan)
            self.assertEqual({option["ad_id"] for option in options}, {"ad_09", "ad_11"})
            self.assertGreater(next(o["score"] for o in options if o["ad_id"] == "ad_09"),
                               next(o["score"] for o in options if o["ad_id"] == "ad_11"))
            self.assertFalse(scored_checks(audit, request, plan, events, ROOT / "dataset"))
            self.assertEqual(semantic_dimensions(request, plan, events, [])["objective_optimality"]["status"], "checked")
            wrong = deepcopy(plan)
            wrong["allocations_json"][0]["ad_variant_id"] = "ad_11"
            findings = scored_checks(audit, request, wrong, events, ROOT / "dataset")
            self.assertIn("single_block_exact_enumeration", {f["affected_rule"] for f in findings})
        finally:
            audit.close()

    def test_complete_signed_block_on_real_data(self):
        requests = {r.case_id: r for r in load_requests(ROOT / "dataset/marketing_requests.csv")}
        with EvidenceTools(ROOT / "dataset") as tools:
            for cid in ("case_54", "case_59", "case_63", "case_145"):
                with self.subTest(case=cid):
                    plan = plan_case(requests[cid], tools)
                    self.assertEqual(len(plan["allocations_json"]), 1)
                    allocation = plan["allocations_json"][0]
                    self.assertEqual(allocation["projection_status"], "projected")
                    self.assertGreater(allocation["projected_qualifying_outcomes"], 0)

    def test_signed_ad_terms_are_not_generic_unit_value(self):
        request = next(r for r in load_requests(ROOT / "dataset/marketing_requests.csv") if r.case_id == "case_36")
        with EvidenceTools(ROOT / "dataset") as tools:
            plan = plan_case(request, tools)
        self.assertEqual(len(plan["allocations_json"]), 1)
        self.assertEqual(plan["allocations_json"][0]["allocation_usd"], 125)
        self.assertTrue(any(m["primary"].get("unit_contribution_source") == "request.question" for m in plan["decision_metrics_json"]))

    def test_abbreviated_second_signed_term_is_counted(self):
        requests = {r.case_id: r for r in load_requests(ROOT / "dataset/marketing_requests.csv")}
        for cid, second_ad in (("case_36", "ad_11"), ("case_44", "ad_51"),
                               ("case_158", "ad_124"), ("case_296", "ad_124"),
                               ("case_532", "ad_11"), ("case_569", "ad_51")):
            with self.subTest(case=cid), EvidenceTools(ROOT / "dataset") as tools:
                plan = plan_case(requests[cid], tools)
                metric = next(m for m in plan["decision_metrics_json"] if m["ad_variant_id"] == second_ad)
                self.assertEqual(metric["primary"]["unit_contribution_usd"], 25)
                self.assertEqual(metric["primary"]["unit_contribution_source"], "request.question")
                self.assertEqual(metric["primary"]["status"], "confirmed")
                self.assertIsNotNone(metric["primary"]["value"])

    def test_future_question_terms_not_used(self):
        request = next(r for r in load_requests(ROOT / "dataset/marketing_requests.csv") if r.case_id == "case_36")
        request = replace(request, as_of="2026-12-14")
        with EvidenceTools(ROOT / "dataset") as tools:
            plan = plan_case(request, tools)
        self.assertEqual(plan["allocations_json"], [])

    def test_no_partial_block_if_unaffordable(self):
        request = next(r for r in load_requests(ROOT / "dataset/marketing_requests.csv") if r.case_id == "case_54")
        request = replace(request, budget_usd=Decimal("50"))
        with EvidenceTools(ROOT / "dataset") as tools:
            plan = plan_case(request, tools)
        self.assertEqual(plan["allocations_json"], [])
        self.assertEqual(plan["unallocated_budget_usd"], 50)

    def test_minimum_confirmed_outcomes(self):
        req = next(r for r in load_requests(ROOT / "dataset/marketing_requests.csv") if r.case_id == "case_54")
        req = replace(req, question=req.question + " Require at least 1000 confirmed outcomes.")
        with EvidenceTools(ROOT / "dataset") as tools:
            plan = plan_case(req, tools)
        self.assertEqual(plan["allocations_json"], [])
        self.assertTrue(any("Fewer than 1000" in reason for m in plan["decision_metrics_json"] for reason in m["exclusion_reasons"]))


class ReasoningTests(unittest.TestCase):
    def test_minimum_rate_adverse_event_loses_one_success(self):
        request = next(r for r in load_requests(ROOT / "dataset/marketing_requests.csv") if r.case_id == "case_76")
        self.assertEqual(request.secondary_operator, ">=")
        with EvidenceTools(ROOT / "dataset") as tools:
            plan = plan_case(request, tools)
        funded = {(a["scope"]["scope_id"], a["ad_variant_id"]) for a in plan["allocations_json"]}
        metric = next(m for m in plan["decision_metrics_json"] if (m["scope"]["scope_id"], m["ad_variant_id"]) in funded)
        sensitivity = metric["requested_analysis"]["one_additional_adverse_event"]
        self.assertEqual(sensitivity["numerator"], metric["secondary"]["numerator"] - 1)
        self.assertLess(sensitivity["rate_pct"], metric["secondary"]["value"])

    def test_sample_sensitivity_and_compatible_pooling(self):
        requests = {r.case_id: r for r in load_requests(ROOT / "dataset/sample_marketing_requests.csv")}
        with EvidenceTools(ROOT / "dataset") as tools:
            plan = plan_case(requests["case_08"], tools)
            funded = next(m for m in plan["decision_metrics_json"] if m["ad_variant_id"] == plan["allocations_json"][0]["ad_variant_id"] and m["scope"] == plan["allocations_json"][0]["scope"])
            self.assertIn("one_additional_adverse_event", funded["requested_analysis"])
            pooled = plan_case(requests["case_06"], tools)
            self.assertIn("Compatible selected cohorts pool", pooled["rationale"])

    def test_proposed_test_is_separate_from_rollout(self):
        req = next(r for r in load_requests(ROOT / "dataset/sample_marketing_requests.csv") if r.case_id == "case_636")
        with EvidenceTools(ROOT / "dataset") as tools:
            plan = plan_case(req, tools)
        tests = [c for c in plan["comparisons_json"] if c["status"] == "proposed"]
        self.assertEqual(len(tests), 1)
        self.assertEqual(tests[0]["available_for_test_usd"], plan["unallocated_budget_usd"])
        self.assertTrue(tests[0]["arms"] and tests[0]["held_fixed"] and tests[0]["decision_rule"])

    def test_quoted_minimum_test_cost_uses_post_rollout_balance(self):
        requests = {r.case_id: r for r in load_requests(ROOT / "dataset/marketing_requests.csv")}
        with EvidenceTools(ROOT / "dataset") as tools:
            for cid, arm, fee in (("case_91", 24, 0), ("case_113", 24, 0),
                                  ("case_121", 27, 6), ("case_153", 24, 12)):
                with self.subTest(case=cid):
                    plan = plan_case(requests[cid], tools)
                    proposal = next(c for c in plan["comparisons_json"] if c["status"] == "proposed")
                    self.assertEqual(proposal["estimated_cost_usd"], 2 * arm + fee)
                    self.assertEqual(proposal["available_for_test_usd"], plan["unallocated_budget_usd"])
                    self.assertEqual(proposal["fits_budget"], 2 * arm + fee <= plan["unallocated_budget_usd"])
                    self.assertEqual(proposal["feasibility_status"], "priced")

    def test_inspected_duplicate_asset_is_identical(self):
        with EvidenceTools(ROOT / "dataset") as tools:
            ads = {a["ad_id"]: a for a in tools.inspect_creative(["ad_103", "ad_106"])}
        one, two = ads["ad_103"]["media_files"][0], ads["ad_106"]["media_files"][0]
        self.assertEqual(one["sha256"], two["sha256"])
        self.assertIn("one CHAGEE-branded", one["verified_observation"]["observation"])

    def test_hash_matched_video_frames_keep_timestamp_bounds(self):
        with EvidenceTools(ROOT / "dataset") as tools:
            ads = {a["ad_id"]: a for a in tools.inspect_creative(["ad_181", "ad_200", "ad_201"])}
        training = ads["ad_200"]["media_files"][0]
        self.assertEqual(training["sha256"], ads["ad_201"]["media_files"][0]["sha256"])
        self.assertNotEqual(training["sha256"], ads["ad_181"]["media_files"][0]["sha256"])
        self.assertIn("0.00s", training["verified_observation"]["observation"])
        self.assertIn("audio not inspected", training["verified_observation"]["method"].lower())

    def test_media_observation_rejects_out_of_range_or_missing_provenance(self):
        valid = {"a" * 64: {"method": "frame inspection; audio not inspected", "observation": "A product is visible",
                           "limitations": "Only sampled frames", "bounds": [0, 2],
                           "frame_timestamps_seconds": [0, 1], "duration_seconds": 2}}
        validate_media_observations(valid)
        invalid = {"a" * 64: {**valid["a" * 64], "frame_timestamps_seconds": [2.1]}}
        with self.assertRaisesRegex(ValueError, "outside video bounds"):
            validate_media_observations(invalid)
        invalid = {"a" * 64: {k: v for k, v in valid["a" * 64].items() if k != "limitations"}}
        with self.assertRaisesRegex(ValueError, "lacks method"):
            validate_media_observations(invalid)

    def test_unmatched_hash_does_not_gain_observation(self):
        with EvidenceTools(ROOT / "dataset") as tools:
            observation = next(iter(tools.media_observations.values()))
            tools.media_observations = {"0" * 64: observation}
            media = tools.inspect_creative(["ad_200"])[0]["media_files"][0]
        self.assertNotIn("verified_observation", media)

    def test_media_evidence_cites_method_bounds_and_limitations(self):
        request = next(r for r in load_requests(ROOT / "dataset/marketing_requests.csv") if r.case_id == "case_71")
        with EvidenceTools(ROOT / "dataset") as tools:
            plan = plan_case(request, tools)
        refs = [r for r in plan["evidence_refs_json"] if r["source_id"].endswith("soundgear-sisters-training-1022795287549995.mp4")]
        self.assertEqual(len(refs), 1)
        self.assertIn("method=", refs[0]["detail"])
        self.assertIn("bounds=", refs[0]["detail"])
        self.assertIn("limitations=", refs[0]["detail"])

    def test_semantic_dimensions_do_not_certify_unchecked_questions(self):
        request = next(r for r in load_requests(ROOT / "dataset/marketing_requests.csv") if r.case_id == "case_71")
        with EvidenceTools(ROOT / "dataset") as tools:
            plan = plan_case(request, tools)
        dimensions = semantic_dimensions(request, plan, [], [])
        self.assertEqual(dimensions["metric_correctness"]["status"], "checked")
        self.assertEqual(dimensions["objective_optimality"]["status"], "pending")
        self.assertEqual(dimensions["creative_evidence"]["status"], "pending")
        self.assertEqual(dimensions["question_completeness"]["status"], "pending")

    def test_completed_trial_flags_contaminated_assignment(self):
        requests = {r.case_id: r for r in load_requests(ROOT / "dataset/marketing_requests.csv")}
        with EvidenceTools(ROOT / "dataset") as tools:
            suspect = next(c for c in plan_case(requests["case_52"], tools)["comparisons_json"] if c["status"] == "analyzed")
            randomized = next(c for c in plan_case(requests["case_71"], tools)["comparisons_json"] if c["status"] == "analyzed")
        self.assertEqual(suspect["causal_status"], "contaminated_or_observational")
        self.assertIn("prevents causal credit", suspect["interpretation"])
        self.assertEqual(suspect["observed_better_arm"], "arm_02")
        self.assertEqual(randomized["causal_status"], "randomized_full_ad_comparison")
        self.assertIn("individual element remains unproven", randomized["interpretation"])

    def test_signed_slot_sample_and_result_date(self):
        requests = {r.case_id: r for r in load_requests(ROOT / "dataset/marketing_requests.csv")}
        with EvidenceTools(ROOT / "dataset") as tools:
            for cid in ("case_50", "case_88"):
                with self.subTest(case=cid):
                    proposal = next(c for c in plan_case(requests[cid], tools)["comparisons_json"] if c["status"] == "proposed")
                    self.assertEqual(proposal["estimated_cost_usd"], 50)
                    self.assertEqual(proposal["sample_size_per_arm"], 15)
                    self.assertTrue(proposal["fits_audience"])
                    self.assertEqual(proposal["delivery_days"], 1)
                    self.assertEqual(proposal["review_days"], 2)
                    self.assertEqual(proposal["estimated_result_date"], "2026-01-31")
                    self.assertEqual(proposal["requested_result_date"], "2026-01-31")
                    self.assertTrue(proposal["fits_deadline"])

    def test_signed_slot_rejects_insufficient_audience(self):
        request = next(r for r in load_requests(ROOT / "dataset/marketing_requests.csv") if r.case_id == "case_50")
        text = "The test slot is January 28. Each arm must book 15 distinct eligible recipients, with 13 available per arm in total and 18 assigned per arm per day. Allow two days after delivery for reports."
        self.assertFalse(_dated_test_schedule(request, text)["fits_audience"])

    def test_mutually_exclusive_total_quotes_choose_feasible_sample(self):
        requests = {r.case_id: r for r in load_requests(ROOT / "dataset/marketing_requests.csv")}
        with EvidenceTools(ROOT / "dataset") as tools:
            feasible = plan_case(requests["case_433"], tools)
            blocked = plan_case(requests["case_459"], tools)
        yes = next(c for c in feasible["comparisons_json"] if c["status"] == "proposed")
        no = next(c for c in blocked["comparisons_json"] if c["status"] == "proposed")
        self.assertEqual(yes["selected_slot"], "accelerated")
        self.assertEqual(yes["estimated_cost_usd"], 22)
        self.assertEqual(yes["sample_size_per_arm"], 16)
        self.assertEqual(yes["estimated_result_date"], "2026-02-25")
        self.assertEqual(no["selected_slot"], None)
        self.assertEqual(no["feasibility_status"], "no_feasible_slot")
        self.assertEqual(no["slot_options"][1]["available_recipients_per_arm"], 13)
        self.assertEqual(feasible["unallocated_budget_usd"], 30)
        self.assertEqual(blocked["unallocated_budget_usd"], 30)
        self.assertEqual(yes["varied"], ["one copy sentence only"])
        self.assertEqual(no["varied"], ["one copy sentence only"])

    def test_funded_image_obeys_signed_crop_and_caption_clearance(self):
        requests = {r.case_id: r for r in load_requests(ROOT / "dataset/marketing_requests.csv")}
        with EvidenceTools(ROOT / "dataset") as tools:
            for cid in ("case_52", "case_457"):
                with self.subTest(case=cid):
                    plan = plan_case(requests[cid], tools)
                    funded = {a["ad_variant_id"] for a in plan["allocations_json"]}
                    signed = [c for c in plan["creative_recommendations_json"]
                              if c["ad_variant_id"] in funded and c["element"] == "signed image render and caption"]
                    self.assertEqual(len(signed), 1)
                    self.assertIn("top 76%", signed[0]["proposed_change"])
                    self.assertIn("Nashik caption", signed[0]["proposed_change"])
                    self.assertIn("another store address", signed[0]["proposed_change"])
                    self.assertIn("Go-live is conditional", plan["rationale"])

    def test_completed_video_arms_keep_original_playback_intervals(self):
        request = next(r for r in load_requests(ROOT / "dataset/marketing_requests.csv") if r.case_id == "case_126")
        with EvidenceTools(ROOT / "dataset") as tools:
            plan = plan_case(request, tools)
        comparison = next(c for c in plan["comparisons_json"] if c["status"] == "analyzed")
        arms = {arm["arm_id"]: arm for arm in comparison["arm_metrics"]}
        self.assertEqual(arms["arm_01"]["playback_intervals_original_seconds"], [[6.3, 11.5]])
        self.assertEqual(arms["arm_02"]["playback_intervals_original_seconds"], [[0.0, 5.2]])
        self.assertTrue(all(arm["segment_source_ids"] for arm in arms.values()))
        self.assertTrue(all(source in {ref["source_id"] for ref in plan["evidence_refs_json"]}
                            for arm in arms.values() for source in arm["segment_source_ids"]))


if __name__ == "__main__":
    unittest.main()
