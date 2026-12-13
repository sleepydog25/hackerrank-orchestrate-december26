# Phase 4A report

Updated 2026-12-13T02:16:46+08:00. This is an independent local evaluation, not an official HackerRank score.

## Baseline and final runs
| Run | ID | PASS | FAIL | NEEDS_REVIEW | Findings |
|---|---|---:|---:|---:|---:|
| Independent baseline | `20261212T181058.360171Z` | 0 | 6 | 494 | 6 |
| After two source fixes | `20261212T181451.808335Z` | 0 | 0 | 500 | 0 |

The baseline inventory is `code/evaluation/phase4_baseline_final/failure_inventory.json`. It has six high-severity findings in six unique cases, all the same root cause: abbreviated second ad-specific signed contributions were omitted. Cases: case_36, case_44, case_158, case_296, case_532, case_569. The final inventory is empty. Three allocation mappings changed: case_296, case_532, case_569. The six signed-term metrics now have confirmed values. Nine funded >= cohorts changed their adverse-event sensitivity. No scored answer was edited by hand.

## Evaluator coverage
`code/evaluation/main.py --mode scored` checks CSV case coverage and contract; manifest output, trace, source and input hashes; ordered traces and final-plan identity; historical publication and effective cutoffs; raw SQLite identity for retrieved scopes, deliveries, limits and reports; latest visible report/limit selection; qualifying outcome, spend, CPA, net value and secondary arithmetic/window/gate; eligible scopes/campaign ads; scope/ad/capacity limits; evidence ID existence; completed two-arm comparison presence and citation; proposed two-arm presence; funded >= adverse-event arithmetic; and a conservative same-price discrete CPA dominance check. It does not call planner decision methods. The baseline failure inventory includes case, severity, category, affected rule, raw report IDs, trace steps, reproducible actual/expected values and systemic fix.

## Source fixes and verification
- `decision_policy.py`: accepts `$25 for ad_11` after a fully stated first signed contribution. A six-case regression checks the second ad's value and source. Baseline FAIL 6 -> final FAIL 0.
- `reasoning.py`: one adverse event for a >= minimum-rate constraint removes one favorable success; tested on case_76. A raw evaluator check recomputes funded sensitivities.
- `code/evaluation/main.py`: initial independent signed-term audit mistakenly used limits from other case scopes; corrected to the current scope/ad and latest effective/published row. This reduced an invalid 16-case preliminary signal to the reproducible six-case baseline. The preliminary result is not treated as a planner failure.

87/87 unit tests passed. Sample API and evaluator: 37/37 core checks, 270/270 worked metrics; no worked-sample regression. Final scored run: 500 unique records, zero execution errors, 9,020 trace events. Output SHA-256 `4bd77aa1732f986a37d35590c3b68a8187e61a0736f366d8a96bc0c276e9e3d0`; trace SHA-256 `fd2ec899e3594d5c895b2dd7281df79fd5c6f56ea5536819e26d9ac8565119ad`. The 130-file run input hash map matches baseline; `sample_output.csv` is intentionally excluded from the scored-run hash map. No paid LLM API or credentials were used.

## Unresolved risks
All 500 final verdicts remain NEEDS_REVIEW because complete per-question semantics are not yet automated. In particular, global objective-specific discrete optimization, signed terms in other prose forms, mixed discrete/continuous shared-scope choices, causal validity of completed comparisons, proposed test price/delivery/report deadlines, and actual media-based creative claims are incomplete. Existing broad rationale claims may exceed verified evidence. A zero-FAIL local result is not a claim of full correctness or official score.

## Recovery
Use `PHASE4_CHECKPOINT.md` for the exact next action and fresh-run commands. Do not edit the CSV or prior manifest to clear findings. Root output.csv and final archives were not produced in Phase 4A.

# Phase 4B recovery report (interim)

Updated 2026-12-13T03:11:00+08:00. This is an independent local evaluation, not an official challenge score. Phase 4A and 4B.1–4B.3 were preserved. The interrupted 4B.4 edits were verified before further source changes: 89/89 unit tests, 37/37 sample core checks, 270/270 worked metrics, and 500 scored cases at PASS 0 / FAIL 0 / NEEDS_REVIEW 500.

## Latest verified run

`code/evaluation/phase4b_media_batch3/`, run `20261212T191003.199171Z`: 99/99 unit tests, 37/37 sample core checks, 270/270 worked metrics, 500 scored rows and independent verdicts, zero execution errors, PASS 0 / FAIL 0 / NEEDS_REVIEW 500. Output SHA-256 `353c903e78c4df65da39fc7e4ef03529c97a39f12df47a8f019679a77e2f7e14`; trace SHA-256 `c6bb274d5fa6133693133531713e14e65010b06812bd96585e5542126e1d443b`. All 130 scored input hashes remain unchanged. No allocation changed against the 4B.3 verified run. The observation JSON is now included in the code hashes.

## Findings and corrections

- A new signed creative-clearance check found two real failures in `code/evaluation/phase4b_clearance_baseline/failure_inventory.json`: `case_52` and `case_457` omitted the signed top-76% image crop and supplied Nashik caption/CTA. The original Amul still visibly shows a different store address below the cleared crop. A generic source fix added the crop/caption requirement and made go-live conditional; the subsequent fresh run cleared both findings. No generated answer or old manifest was edited.
- The completed comparison output distinguishes a randomized full-ad comparison from an observational or overlapping assignment. `case_52` has higher observed treatment outcomes but unreconciled repeat shoppers, so the result is not credited to one opening line. `case_71` reports the better observed arm without claiming a single creative element caused the lift. The evaluator checks the raw assignment warning, catalog differences and observed arm arithmetic.
- Signed test slots now report per-arm sample size, audience availability, full delivery days, review days and result date. `case_433` selects a $22 total accelerated two-arm Postman slot with 16 per arm and a February 25 result. `case_459` cannot run either signed slot by that date: the standard slot reports February 26 and the accelerated slot has only 13 of 16 required recipients per arm. The earlier provisional quote and future roster refresh are not used at the cutoff. These test costs are not deducted from rollout residual.
- Original-video playback intervals and engagement counts are distinct fields with separate source citations. For `case_126`, the completed arms cover 6.3–11.5s and 0–5.2s of the linked 15s Lovable original. Segment engagement is never used as proof of on-screen content.

## Media and evaluator coverage

`code/media_index.py` maps unique dataset SHA-256 values to paths, ad IDs and scored case IDs. The latest `media_index.json` has 84 unique assets: 33 visually inspected, 51 uninspected. The 33 observations include original frame timestamps or still details, measured video durations, inspection method and limitations. Video audio tracks were not heard; no audio content is asserted. The evaluator checks each cited observation against real media bytes and the current observation record. This proves binding and propagation, not visual truth for the 51 uninspected assets.

Each scored verdict records eight dimensions. Fully checked counts: evidence validity 500/500, metric correctness 500/500, allocation feasibility 500/500, and one-block objective optimality 20/500. Pending: other objective optimality 480, comparison validity 96 (404 not applicable), proposed-test feasibility 172 (328 not applicable), creative evidence 387 (113 not applicable), and question completeness 500. The 96 comparisons have checked arm data and selected causal warnings but incomplete served-payload isolation. No case is promoted to PASS while an applicable dimension is pending.

## Remaining work

The uninspected media, mixed/multiple-booking optimum, complete assignment and payload causality, alternative test formats and question-specific peer/language/creative/rationale requests still require independent review. A zero-FAIL result applies only to implemented checks. The current run is a draft, and no package, upload or official score exists. Resume using the latest section of `PHASE4_CHECKPOINT.md`; preserve all verified runs and create a fresh run directory after any source edit.

## Local scored deliverable and Phase 4B status

Updated 2026-12-13. The latest exact run is `20261212T192848.755344Z` in `code/evaluation/phase4b_media_complete/`; it generated repository-root `output.csv` through the agent API. The output SHA-256 is `32112349b258b39382f62c9489504d04dfb63659da2778006a92be36b3811400`; trace SHA-256 is `44bc6ba7edc901f304b2033dc05d3cf2eb0ef81676c89cb120e323108fd5711c`. Manifest checks succeeded, and all 130 input hashes match the preceding verified run. Unit tests: 99/99. Sample regression: 37/37 core checks and 270/270 worked metrics. Scored: 500/500 rows, zero runtime errors, 500 independent verdicts, PASS 0 / FAIL 0 / NEEDS_REVIEW 500. Rollout allocations and residuals changed in **zero** cases compared with the last 4B.3 verified run.

The media index now has **84/84 actually inspected SHA-bound assets**. The final 20 have no scored delivery link, but may be peer or creative references; they were inspected after the first local-output run. One Target file named as AirPods Max visibly contains small stem-style earbuds, so the observation describes the pixels and flags the product identity uncertainty. A source-path CLI error in `media_index.py` was corrected after reproduction. An intermediate observation JSON syntax error was caught by the unit gate and corrected before the verified run. Video audio and frames outside the recorded sample times were not inspected. Visual claims are limited to what the saved observation says; engagement metrics retain separate source references.

| Independent semantic dimension | Checked | Pending | Not applicable | Failed |
|---|---:|---:|---:|---:|
| Evidence validity | 500 | 0 | 0 | 0 |
| Metric correctness | 500 | 0 | 0 | 0 |
| Allocation feasibility | 500 | 0 | 0 | 0 |
| Objective optimality | 20 | 480 | 0 | 0 |
| Comparison validity | 0 | 96 | 404 | 0 |
| Test feasibility | 0 | 172 | 328 | 0 |
| Creative evidence | 0 | 490 | 10 | 0 |
| Question completeness | 0 | 500 | 0 | 0 |

Checked means the evaluator's listed subchecks passed; it is not a claim that a different pending dimension was proved. The 96 completed comparisons have partial arm and assignment checks, and the 172 proposed comparisons have partial quote or schedule checks; both dimensions remain pending until all applicable requirements are verified. The 20 exact booking cases explicitly say at most one complete block. No genuine multiple-block planner error was proven, so decision policy was not changed. The 14 earlier quoted-test failures and two signed image-clearance failures were corrected and re-evaluated; both failure inventories remain in their original run directories.

Phase 4B as a whole remains **IN_PROGRESS** because global objective optimality, causal delivery payload, remaining test formats, creative interpretation and question completeness have not been fully proved. The current zero-FAIL count must not be used as a PASS or submission-readiness claim. See the latest `PHASE4_CHECKPOINT.md` for exact continuation commands and the gated Phase 4C handoff. No archive, upload or official score was produced.

## 2026-12-13T09:47:52.3504109+08:00 Phase 4C local release candidate

The final scored API run is `20261213T014438.131637Z` in `code/evaluation/phase4c_final_20261213/`. Root `output.csv` SHA-256 is `32112349b258b39382f62c9489504d04dfb63659da2778006a92be36b3811400`; scored trace SHA-256 is `333cecd26419720db0216e5aec364c9d754d9248ab7080e1734d4d08009d1325`. The manifest binds source and 130 unchanged input files. 101/101 unit tests, 37/37 sample core, 270/270 sample metrics, 500/500 scored, zero runtime errors. Independent verdicts: PASS 0, FAIL 0, NEEDS_REVIEW 500. Objective exact one-block coverage rose from 20 to 26; other semantic coverage is unchanged. All allocations and rollout residuals are unchanged from the previous verified run.

A manifest-checked fallback snapshot remains in `submission-stage/fallback-20261212T192848.755344Z/`. The exact final snapshot is `submission-stage/final-20261213T014438.131637Z/`. The final `code.zip` SHA-256 is `d565571008c600a93f4f18330034e48205cdd538704296f4c0cd8db10e00e641`. It contains runnable source, dependency declaration, README, evaluator, 500-case report, exact-run usage report and scored trace. It was extracted and rerun; the reproduced output hash matched root output. A separate check confirmed 500 budget equations, finite allocations, case coverage and JSON parsing. No upload or official score exists.

The 474 remaining objective cases, 96 completed comparisons, 172 proposed tests, 490 creative-evidence cases and 500 question-completeness cases are still pending full semantic proof. Do not convert NEEDS_REVIEW to PASS without independent checks. Zero runtime model calls/tokens/cost are manifest measurements; development assistant usage is unmeasured. Runtime-model acceptance and official upload requirements were not independently verified from live competition context. The current Codex chat must close before its complete development trace can be exported; `chat_transcript.zip` is provisional until then.
## 2026-12-13T09:50:58.4462669+08:00 Final trace and objective inventory status

The read-only raw-data inventory at submission-stage/objective_inventory.json classifies all 480 cases pending in the prior run; six explicit block cases are now checked, leaving 474. Labels overlap: 418 CPA minimization, 20 outcome maximization, 42 net contribution maximization, 371 shared-scope caps, 228 ad caps, 17 capacities and 40 minimum-outcome phrases. No optimality claim is made for the remaining 474. The local chat_transcript.zip currently contains log.txt and agent-trace.zip with three completed Codex rollouts, but is PROVISIONAL until the current rollout is exported after this chat closes. Run submission-stage/finalize-traces.ps1, inspect staged sensitive material, and rebuild/verify the archive before uploading. Earlier ChatGPT workspace coding-tool sessions have no separate accessible local rollout in the inspected Codex sessions directory. Official HackerRank help gives a 50 MB per-file limit and a 2026-12-13 12:30 UTC submission end; the edition-specific runtime-model rule was not verified. No upload occurred.