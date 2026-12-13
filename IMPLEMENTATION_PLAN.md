# Implementation plan — scoped by time and allowance

**Phase 1 complete when this documentation is reviewed.** Proposed work below; no agent implementation yet. Refer to [REQUIREMENTS.md](REQUIREMENTS.md) and [ARCHITECTURE.md](ARCHITECTURE.md).

## 1. Time and usage constraints

Official December cutoff: 2026-12-13 12:30 UTC / 20:30 Taiwan; interview cutoff 13:30 UTC / 21:30 Taiwan. User budget: roughly 3–4 allowance resets (estimate, not a guarantee). Confirm current remaining allowance and actual clock each session. Do not count reset as a fixed token grant or assume additional API credits. Prefer smaller reasoning models for straightforward implementation, higher reasoning for allocation/evaluator audits, batch shell operations and compact summaries; no repeated pasting of full dataset.

Target four work windows (combine two if only three available). Approximate local Taiwan schedule, adjust based on progress/time: start-of-work early morning; E1 by 06:00, E2 by 11:30, E3 by 15:30, E4 by 18:30, manual verification/upload by 19:30, interview before 21:30. These are planning targets, not official deadlines; sleep/rest as needed. If late, skip optional enhancements and finish honest runnable artifacts. Never defer full run until the last hour.

| Window | Scope | Approx allowance share* | Required gate |
|---|---|---:|---|
| 1 — Data foundation & MVP | runtime, tools, metrics, simple planner, sample checks | 35% | parse all, run sample, core eligibility/budget checks |
| 2 — Request-aware and comparisons | complex objectives, question constraints, tests, creative route | 35% | sample regression, edge cases, 500-case dry/full baseline |
| 3 — Independent evaluation & fixes | trace-based audit, targeted fixes, robust full run | 20% | valid 500 records + 500 verdicts and usage |
| 4 — Release & interview | clean reproduction, packaging, documentation, rehearsal | 10% | reviewed artifacts + user submits; interview preparation |
*Planning share of finite development attention/allowance, not measured token consumption. If three windows, combine 3 and 4 with protected release time. No paid API without user authorization.

## 2. Prioritized phases and gates

### Phase 2 — Data foundation and MVP (P0)
- Establish Python 3 runtime; current python/py commands fail (see state). Use standard library, explicit environment path; do not install without appropriate authorization. If unavailable, choose documented runnable alternative after checking SQLite support. Verify read-only data access and media path integrity.
- Generate concise DATA_PROFILE.md: actual SQL cardinalities, key integrity, versioned reports, date semantics, eligible scope/campaign/peers, capacities and limits, distinct event mappings, question families and sample coverage. No dataset modifications. Keep sample outputs strictly development-only.
- Implement tools and metrics with typed structures, exact latest-as-of queries; include provenance. Unit tests for cutoff, duplicate snapshots, null/zero, >=, pooled rates, effective cap.
- Implement simple agent API and CLI, candidate selection and shared cap ledger; generate sample CSV to non-submission path. Build structural validator and trace schema now. Verify case_01, 02, 03, 24, 25 and 35 against worked sample, then all 37; explain differences and test invariants rather than string-only equality. Keep all original starter paths.
- Exit: runnable baseline, meaningful sample regressions and documented unresolved semantics. No full production polish.

### Phase 3 — Advanced decision support (P0/P1)
- Profile question families across all 500; implement signed complete blocks, net-value economics with time-effective terms, threshold and sensitivity requests, explicit pricing/timing, local/global limits and pooling. Add unit tests and representative examples; never rules keyed to scored IDs.
- Completed A/B multi-delivery pooling, design validity, both-arm metrics; proposed test feasibility and question-specific decision rules.
- Actual creative inspection workflow; cache verified reusable observations, with media hashes/time windows. Compare peer restrictions. If LLM adapter available and approved, benchmark on samples, measure quality/cost, enforce bounded usage; otherwise clarify runtime LLM acceptance and use offline grounded logic.
- Exit: full 37 sample run with documented semantic review; baseline dry/full run of 500 (not final until evaluator gates). Record counts, not guessed scores.

### Phase 4 — Evaluation and hardening (P0)
- Build independent evaluator (see architecture). Check every scored case end-to-end from trace and data. Output one honest verdict with relevant IDs/steps. Test prompt injection, mismatched scope, future evidence, cap/zero/pending, missing records, arithmetic and discrete blocks.
- Review stratified samples of rationale/creative/test semantic quality including three objective types, both operators, difficult question families and pending/ineligible candidates. Prioritize high-impact systematic discrepancies. Report unknowns/failures honestly.
- Fix source and rerun; never edit generated CSV. Measure actual runtime tokens and costs for full final scored run. Snapshot run_id, provenance, code/input hashes, output hash. Confirm full coverage and data intact.
- Exit: valid 500 rows, independent verdict 500/500 coverage (not an automatic claim of 500 passes), full traces, usage report and reproducibility.

### Phase 5 — Release and interview (P0)
- Prepare English code/README.md; reproduce with kickoff data from clean staged code, verify artifact sizes and content. Stage code only, no dataset/secrets/installed dependencies; create code.zip, root output.csv and chat_transcript.zip with prescribed members. Validate zip and current live slots/deadline.
- Close coding sessions, export relevant complete traces by tool per agent_trace_instructions.md; log export gaps/redactions; do not fabricate. Recheck logs, ZIP integrity, no secrets. Avoid adding generated artifacts to version control.
- Participant verifies and chooses browser vs MCP. Do not finalize upload without participant review/approval. Official AI interview: practice explaining actual components, sample decisions, failure modes, testing evidence, limitations and why deterministic core/optional model chosen. Use real run evidence, not pretended results. Prepare in English for spoken interview; confirm interview instructions.

## 3. Conversation responsibilities and dependencies

These are sequential **ChatGPT/Codex conversation roles**, not additional contestants or mandatory simultaneous agents. User remains decision owner. Use same checkout and explicit handoffs; no concurrent edits of same files. New conversation starts by reading four docs, AGENTS.md and current PROJECT_STATE.md; read relevant source, not entire trace/dataset. Each coding turn appends required log. No chat is allowed to silently override previous contract.

| Conversation | Role / owner | Inputs | Outputs / handoff | Depends on |
|---|---|---|---|---|
| A (current) | Architecture/requirements | official docs + data audit | four root docs, initial log | none |
| B | Codex data/backend and MVP | A, current runtime | code tools/metrics/planner/main, tests, DATA_PROFILE.md, sample run | A |
| C | Codex allocation/comparisons/creative | B API, sample results | question parser, decision policies, test/creative support, sample and scored baseline | B |
| D | Codex QA/evaluator (fresh context) | B/C code, raw input, traces | independent evaluator, issues, evaluation.md/usage_report.md, final run | C |
| E | ChatGPT release/interview + Codex package | final artifacts, state, actual metrics | verified three files, interview notes, review/upload handoff | D |

If quota pressure, combine B+C or D+E only if exit gates remain. QA reviews assumptions independently; it may send precise bugs to C or fix source and rerun. Avoid parallel branches/worktrees unless genuinely necessary. Required handoff file is PROJECT_STATE.md; optional DATA_PROFILE.md / test reports provide actual findings. At each transition update completed items, files, run commands, sample/scored counts, test failures and limitations, next action, unresolved questions, last run hash and allowance/time. Include intended decisions, not verbose prior dialogue. Use existing git branch and keep dataset unchanged; do not commit generated submissions.

## 4. Next Codex prompt (copy verbatim)

> You are the Phase 2 data/backend implementation owner for HackerRank Orchestrate December 2026. Work in this existing repository. Read AGENTS.md, problem_statement.md, README.md, SUBMISSION.md, dataset/output_json.md, REQUIREMENTS.md, ARCHITECTURE.md, IMPLEMENTATION_PLAN.md, and PROJECT_STATE.md. Follow the append-only development transcript requirements. Do not modify dataset/ or manually edit final output.csv. First verify runtime availability; current PowerShell python/py failed but Windows SQLite was readable. Find an existing usable Python or report/propose an authorized setup; do not assume a paid LLM API. Inspect actual SQLite schemas, joins, as-of snapshots, capacities, sample plans, and request families. Create a concise English DATA_PROFILE.md with evidence and unresolved semantics. Then implement a minimal runnable tool-using Python agent (or justified documented alternative) in code/ with read-only retrieval, deterministic metrics and eligibility/cap-aware allocation, CSV writer, structured scored-ready trace, structural validation and unit/sample tests. Use actual request objective (CPA, max outcomes, net value), both secondary operators, exact success event, latest as-of snapshot, shared scope/ad/capacity caps, and explicit missing/pending/zero distinctions. Support sample mode to a temporary non-submission CSV; test case_01, case_02, case_03, case_24, case_25, case_35 and then all 37 worked samples without hardcoding IDs in production. Do not build a large framework, full creative pipeline, or blindly call an LLM for every case. Document known gaps instead of fabricating. Run tests and provide observed results. Update PROJECT_STATE.md with files, commands, tests, blockers and precise next handoff for Phase 3. Stop at the MVP gate; do not package or submit yet. All deliverable docs, code comments and generated plans in English; discuss progress with me in Traditional Chinese. Prioritize correct evidence and reproducibility over feature count.

## 5. Release cut-line

Must ship: runnable tools/agent, all 500 generated rows, traceable evidence and decision metrics, correct constraints, evaluator per case, actual usage report, all required archives and honest documentation. High-value upgrades: complex request families, controlled comparisons, media grounding, forecast and test feasibility. Defer: web interface, generic multi-agent framework, embedding search, heavyweight optimizers, external orchestration, fine-tuning, speculative leaderboard tricks. At 15:30 Taiwan if core full-run missing, halt optional work. At 18:30 preserve tested version, fix only blockers, package; no architectural rewrites.
