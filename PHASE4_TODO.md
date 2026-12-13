# Phase 4 TODO

Updated 2026-12-13. See `PHASE4_CHECKPOINT.md` for the latest recoverable run and hashes.

- [x] Phase 4A: independent scored evaluator, six-case baseline inventory, signed-term and adverse-event fixes.
- [x] Phase 4B.1: exact independent one-block enumerator; 20 applicable scored cases checked.
- [x] Phase 4B.2: fix 14 quoted per-arm media and one-time-fee failures.
- [x] Phase 4B.3: completed comparison IDs, design fields and mature arm counts audited.
- [x] Phase 4B.4 recovery: verify five interrupted observations and rerun all five gates.
- [x] Phase 4B.4 batches: unique SHA-256 media index, all 84 assets actually inspected, visual provenance, original-video playback intervals, and separate engagement references.
- [x] Phase 4B.5: per-case eight-dimension coverage, contaminated-assignment warning, observed arm conclusion, signed-slot sample/timing and mutually exclusive total quotes.
- [x] Phase 4B.5: signed top-76% image clearance baseline (2 FAIL), source fix and zero-FAIL rerun.
- [x] Inspect all 84 unique indexed media assets, including 20 without a scored delivery link that may serve as peer or creative references. Do not mark audio or unsampled frames as verified.
- [ ] Independently check mixed continuous/discrete and multiple booking optimization for the 480 cases outside the one-block check.
- [ ] Complete full assignment, served payload, held-fixed and review-window causal audit for 96 completed-comparison cases.
- [ ] Complete all quote formats, sequential/parallel schedules, test approval and result availability for 172 proposed-test cases.
- [ ] Verify question-specific peer comparability, copy/language alignment, sensitivity, creative brief and rationale completeness; keep verdicts NEEDS_REVIEW until all applicable dimensions pass.
- [x] Generate root `output.csv` through the API, independently evaluate its exact run, refresh runtime usage report and preserve hashes. No package or upload.
- [ ] Finish pending semantic dimensions before calling Phase 4B complete or promoting any case to PASS; see the Phase 4C handoff gate in `PHASE4_CHECKPOINT.md`.

## 2026-12-13T09:47:52.3504109+08:00 Phase 4C local release candidate

The final scored API run is `20261213T014438.131637Z` in `code/evaluation/phase4c_final_20261213/`. Root `output.csv` SHA-256 is `32112349b258b39382f62c9489504d04dfb63659da2778006a92be36b3811400`; scored trace SHA-256 is `333cecd26419720db0216e5aec364c9d754d9248ab7080e1734d4d08009d1325`. The manifest binds source and 130 unchanged input files. 101/101 unit tests, 37/37 sample core, 270/270 sample metrics, 500/500 scored, zero runtime errors. Independent verdicts: PASS 0, FAIL 0, NEEDS_REVIEW 500. Objective exact one-block coverage rose from 20 to 26; other semantic coverage is unchanged. All allocations and rollout residuals are unchanged from the previous verified run.

A manifest-checked fallback snapshot remains in `submission-stage/fallback-20261212T192848.755344Z/`. The exact final snapshot is `submission-stage/final-20261213T014438.131637Z/`. The final `code.zip` SHA-256 is `d565571008c600a93f4f18330034e48205cdd538704296f4c0cd8db10e00e641`. It contains runnable source, dependency declaration, README, evaluator, 500-case report, exact-run usage report and scored trace. It was extracted and rerun; the reproduced output hash matched root output. A separate check confirmed 500 budget equations, finite allocations, case coverage and JSON parsing. No upload or official score exists.

The 474 remaining objective cases, 96 completed comparisons, 172 proposed tests, 490 creative-evidence cases and 500 question-completeness cases are still pending full semantic proof. Do not convert NEEDS_REVIEW to PASS without independent checks. Zero runtime model calls/tokens/cost are manifest measurements; development assistant usage is unmeasured. Runtime-model acceptance and official upload requirements were not independently verified from live competition context. The current Codex chat must close before its complete development trace can be exported; `chat_transcript.zip` is provisional until then.
## 2026-12-13T09:50:58.4462669+08:00 Final trace and objective inventory status

The read-only raw-data inventory at submission-stage/objective_inventory.json classifies all 480 cases pending in the prior run; six explicit block cases are now checked, leaving 474. Labels overlap: 418 CPA minimization, 20 outcome maximization, 42 net contribution maximization, 371 shared-scope caps, 228 ad caps, 17 capacities and 40 minimum-outcome phrases. No optimality claim is made for the remaining 474. The local chat_transcript.zip currently contains log.txt and agent-trace.zip with three completed Codex rollouts, but is PROVISIONAL until the current rollout is exported after this chat closes. Run submission-stage/finalize-traces.ps1, inspect staged sensitive material, and rebuild/verify the archive before uploading. Earlier ChatGPT workspace coding-tool sessions have no separate accessible local rollout in the inspected Codex sessions directory. Official HackerRank help gives a 50 MB per-file limit and a 2026-12-13 12:30 UTC submission end; the edition-specific runtime-model rule was not verified. No upload occurred.