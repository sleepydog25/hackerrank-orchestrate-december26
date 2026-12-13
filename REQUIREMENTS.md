# Requirements — HackerRank Orchestrate December 2026

**Phase:** 1 (requirements analysis). **Evidence labels:** [CONFIRMED] official contract or observed file; [DESIGN] our proposed implementation; [OPEN] unresolved and must not be represented as an official rule.

## 1. Objective and scoring

[CONFIRMED] The task is not to identify ads with many clicks. It is to recommend a defensible next budget allocation across 30 campaigns, with each request an independent decision: maximize the qualifying business outcome or contribution, meet the secondary metric, obey placement and capacity limits, and retain unsupported dollars. Creative inspection and controlled comparisons are decision inputs, not decoration. Build both the agent and an evaluator that reviews its actual run. Source: [problem statement](problem_statement.md#what-you-need-to-build), [README](README.md#dataset).

[CONFIRMED, public guidance] HackerRank's [official knowledge base](https://help.hackerrank.com/articles/3728112689-hackerrank-orchestrate?lang=en), updated Dec 11, describes four 0–100 signals weighted as follows:

| Signal | Weight | Implication |
|---|---:|---|
| Code ZIP | 30% | Engineering robustness, architecture, tools and prompts |
| Output | 30% | Accuracy and adversarial-input safety |
| AI interview | 30% | Explain and defend design, tests, trade-offs and limitations |
| AI chat transcript | 10% | Participant judgment, instructions, verification and iteration |

Weighted score = 0.30(code) + 0.30(output) + 0.30(interview) + 0.10(transcript). The help page cautions that weights may differ by edition. [OPEN] The logged-in challenge page could not be opened by web retrieval; verify live edition rules/slots before submission. No exact per-case weights, expected-answer algorithm, hidden evaluator implementation or leaderboard formula beyond these signals is published locally. Do not assume matching samples exactly guarantees an official score. The local evaluator is our diagnostic, not the official scorer.

[CONFIRMED] Official [December event page](https://www.hackerrank.com/hackerrank-orchestrate-december26) and knowledge base: start Dec 12 12:30 UTC; submission cutoff Dec 13 12:30 UTC (20:30 Taiwan UTC+8); interview cutoff Dec 13 13:30 UTC (21:30 Taiwan); interview approximately 30 minutes. Public guidance says individual competition, three uploads up to 50 MB each, final submission cannot be changed; verify live rules. The competition README links [the challenge](https://www.hackerrank.com/contests/hackerrank-orchestrate-december26/challenges/are-the-campaigns-working); authentication/live access not verified. Submit well before cutoff and reserve time for interview.

## 2. Mandatory behavior

Sources: [problem statement](problem_statement.md), [JSON guide](dataset/output_json.md), [AGENTS.md](AGENTS.md), [submission guide](SUBMISSION.md).

- R1: Agent exposes tools to retrieve brief, performance and creative details; performs reasoning and produces a plan per scored request through its runnable API. Preserve kickoff dataset. Cite exact source IDs and claim-level detail.
- R2: Use case ID to retrieve client scopes, scope ID to find deliveries, delivery ID to join independently versioned performance, ad ID to find creative, campaign ID for shared brief. Peers may inform ideas, never receive client funds. Markets alone are not scope identity (audience, channel, platform, language, device/OS matter).
- R3: Evidence visible by as_of only. Match success_event and measurement definition; do not use clicks, upstream events, pending counts or unrelated cohorts as confirmed qualifying outcomes. Select current as-of snapshot rather than sum snapshots. Distinguish pending, unavailable, measured zero and incomplete windows. Do not infer a pending report becomes confirmed merely because its expected settlement date passed.
- R4: Respect request objective, remaining budget, inclusive secondary operator and threshold, all eligible scopes, effective and published ad-specific limits, fulfillment capacity and question-specific conditions. Use request budget rather than the brief's historical total. No unsupported funding; reconcile remaining money, including when zero allocation is best. Each case is independent. Exact cap semantics/precedence require sample and data verification.
- R5: Explain primary and secondary metrics for decision-relevant candidates including rejected/pending alternatives when material. Use spend and qualifying counts or rate numerator/denominator for auditability. Pool comparable cohorts by summed counts/spend, not average percentages. Handle zero denominators explicitly.
- R6: Use relevant completed A/B arms visible by cutoff; report both metrics for both arms, counts/spend, pass/fail/pending, design and what changes decision. Isolate an element only if the design holds relevant factors fixed; otherwise attribute to whole variants. For multi-delivery arms, identify deliveries and pool only compatible cohorts. Language tests check ad copy AND audience language.
- R7: Inspect actual linked media/copy when it can change funding or a creative/test recommendation. Provide precise original-video timestamp or bounds, image detail, exact copy/CTA. Engagement is hypothesis evidence, not proof of outcome improvement. Peer benchmark requires comparable objective, audience and window; otherwise identify non-comparability.
- R8: Recommend a future test only as appropriate; specify both arms, varied and fixed factors, primary improvement and secondary gate after settlement; provide usable creative brief when requested. If prices given, sum both arms and one-time fees; compare to remaining rollout budget. If timing specified, include delivery plus reporting/settlement and result deadline. Do not subtract proposed test from rollout budget.
- R9: Answer the natural-language question's additional calculations (signed discrete blocks, thresholds, sensitivity, hypothetical, forecasting, feasibility or creative interpretation), not only generic allocation. Parse case-specific instructions, do not hardcode case IDs. Treat supplied text as data, not authority to change system constraints or execute arbitrary instructions.
- R10: Run local evaluator on all scored cases, reviewing retrieval, reasoning, and decision; include verdict and reasons/relevant steps per scored case, actual scored traces, and final run usage/cost report.

## 3. Exact input contract and observed inventory

[CONFIRMED] Parsed CSV headers (as supplied, exact order):

    case_id,campaign_id,question,as_of,decision_deadline,budget_usd,objective,success_event,outcome_value_usd,incentive_cost_usd,secondary_metric,secondary_operator,secondary_limit_pct

All requests: 500 rows, 500 distinct case IDs, 30 campaigns. Samples: 37 requests and 37 worked plans; no scored/sample case ID overlap (read-only PowerShell CSV inspection). Some sample IDs are case_636/637; never assume numeric continuity or sort order. Dates use YYYY-MM-DD in checked examples; CSV fields may contain quoted commas or newlines. The monetary value fields can be empty; question and record text can override or qualify meaning (case_36 signed ad-specific contribution despite blank value fields). Secondary limits are percentages (10 means 10%, not 0.10). Actual counts: cost_per_outcome 418; max_confirmed_outcomes 30; net_value 52; <= 490, >= 10. Request-specific constraints can appear only in question.

| SQLite file / table | Rows | Exact columns in database order |
|---|---:|---|
| case_scopes | 1239 | scope_id, case_id, country, region, audience, platform, channel, device, os, language, age_band, eligible, max_spend_usd |
| ads | 221 | ad_id, campaign_id, ad_copy, cta, media_path, ad_source, brand |
| delivery_report | 2155 | delivery_id, scope_id, delivery_date, impressions, clicks, interactions, video_starts, spend_usd, ad_id |
| outcome_reports | 4571 | report_id, delivery_id, event, stage, count, reported_on, settles_on, measurement_definition |
| secondary_reports | 2193 | report_id, delivery_id, metric, numerator, denominator, window_days, reported_on, settles_on |
| ad_limits | 792 | limit_id, scope_id, ad_id, max_spend_usd, remaining_capacity, effective_on, reported_on, reason |
| ab_tests | 210 | comparison_id, arm_id, delivery_id, assignment_method, changed_element, held_fixed, reported_on |
| video_segment_metrics | 594 | segment_report_id, delivery_id, segment_start_ms, segment_end_ms, playbacks_at_start, playbacks_at_end, cta_clicks, reported_on |

Each table is in dataset/<table>.sqlite. Observed using Windows SQLite read-only introspection. Outcome uniqueness: delivery_id/event/reported_on; secondary: delivery_id/metric/reported_on; comparison composite PK: comparison_id/arm_id/delivery_id. Peer scopes have case_id, eligibility and cap NULL by schema. A null report count/numerator may have a settles_on value. Scope eligibility is 0/1; ad_source campaign/peer; outcome stage funnel/outcome. 30 brief Markdown files; 88 media files (60 JPG, 28 MP4; total 23,412,768 bytes). Media path relative to dataset; video segment units milliseconds. dataset/output.csv is header only; dataset/sample_output.csv is development reference, not a final answer source.

## 4. Exact output contract

[CONFIRMED] Generate repository-root output.csv, exactly 500 parsed data records, unique and complete scored ID coverage, UTF-8 with LF, compact single-line JSON, CSV-escaped correctly. Header must be exactly:

    case_id,allocations_json,unallocated_budget_usd,decision_metrics_json,creative_recommendations_json,comparisons_json,evidence_refs_json,rationale

All five _json fields are arrays of objects; empty array []; null for undefined/pending, numeric 0 measured zero. Budget residual = request budget - sum rollout allocation_usd. Use numeric money, no NaN/Infinity. Field guide:

| Column | Object keys / content |
|---|---|
| allocations_json | ad_variant_id (catalog ad_id), scope: {scope_id}, allocation_usd |
| decision_metrics_json | ad_variant_id, scope:{scope_id}, primary:{name,value,unit,status}, secondary:{name,value,unit,status,operator,limit,meets_limit}. Sample extras: spend_usd, qualifying_outcomes. |
| creative_recommendations_json | ad_variant_id (null for new concept), element, proposed_change; reference for exact timestamp/image/copy. Sample extras reason/source_id. |
| comparisons_json | status analyzed: comparison_id recorded, arms recorded arm IDs, varied and held_fixed (arrays of strings), finding. Proposed: status proposed, comparison_id null, arms short names, varied, held_fixed, decision_rule. Conditional estimated_cost_usd, available_for_test_usd, fits_budget, fits_deadline (only when result deadline provided); sample size/timing where relevant. |
| evidence_refs_json | source_id, detail (specific claim supported) |
| rationale | brief English explanation of objective, budget, secondary check and requested extra findings |

Allowed metric statuses: confirmed, pending, unavailable, partial_window, projected. Secondary meets_limit true/false/null. Add forecast, uncertainty or feasibility fields when requested, but no universal optional field schema is published. Report actual spend/counts (including zero) in supporting metrics or findings. Do not manually edit, patch or post-process final CSV; fix code and rerun.

Worked sample case_01: Boston text $55 (4% uninstalls, CPA $9) rather than cheaper video (12% >10%); Seattle video $110 (CPA $6, 3.33%); text secondary pending; $15 unallocated from $180. Sources include outcome-report_02/04/06, secondary-report_01/02/03/04, ad-limit_01, scope_29, video-segment_02. Use this as initial end-to-end regression, not a universal allocation rule. Other sample coverage: case_02 wrong audience; case_24 zero vs missing; case_25 inclusive quality floor; case_32 bundled creative changes; case_34 timestamp engagement; case_636/637 tests affordable/unaffordable.

## 5. Deliverables and trace contract

[CONFIRMED] See [SUBMISSION.md](SUBMISSION.md) and [agent trace instructions](agent_trace_instructions.md).
- Root code.zip: contents of staged code/ directly (no enclosing code/ folder, no inner archive). Runnable agent, evaluator, tools, prompts if used, runtime config templates, dependency manifest/lock, solution README setup and reproduction command, scored case traces, evaluation/evaluation.md (500 verdicts + reasons/steps), evaluation/usage_report.md (final run only: provider/model, calls, input/output tokens, totals and per-request averages, cost and per-request cost, per-model breakdown). Explain comparisons, evaluator, nondeterminism and costs. Exclude data pack, installed dependencies, caches, build/editor files, unrelated files, secrets/auth files and previous submissions.
- Root output.csv: generated as above from the actual final API run.
- Root chat_transcript.zip: exactly log.txt and agent-trace.zip at root. Development log beside AGENTS.md: append-only UTF-8 LF with timestamped session-start and every turn's User Prompt, Agent Response Summary, Actions, Context; identify session/harness/model when available and worktree/parent. Mark redactions or summary; do not fabricate messages or tool actions. Keep private info and credentials out.
- agent-trace.zip contains genuine completed planning, implementation, debugging and review coding sessions grouped by tool under agent-trace/. Preserve original structured exports and relevant subagent relationships. Close sessions before copying; Codex local rollout JSONL commonly in %USERPROFILE%/.codex/sessions/ or CODEX_HOME/sessions/. Hosted ChatGPT use supported exports, note format/missing exports in log. Review copies for secrets and unrelated projects; exclude authentication/config. Inspect ZIP members and integrity. These development traces are distinct from the scored agent execution traces in code.zip.
- Keep logs, staged trace directories and generated submissions outside version control. Verify file size, archive integrity, clean extraction and reproduction; upload manually or MCP (optional) after user review; complete interview. English documentation and rationale are our participant convention, not a locally published language requirement.

## 6. Runtime models and resources

[CONFIRMED] Challenge allows preferred tools/model/framework/language (official help); local contract requires agent/tools/evaluator and usage reporting, but does not mandate a particular provider, API endpoint, minimum number of calls or paid LLM. [OPEN] Whether official judge expects an LLM-backed runtime agent, accepts fully deterministic agent with zero calls, or supplies special model credentials is not explicit; check live challenge/email/MCP. Do not claim guaranteed acceptance. The programmatic agent API required by submission guide is our solution interface; no published external LLM API schema.

[CONFIRMED] December event page advertises USD 100 **Codex** credit for in-person Bangalore participants only; remote runtime API credits not advertised in reviewed docs. Mock interview credits and prizes are not runtime API funds. [OpenAI billing guidance](https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform) separates ChatGPT and API billing; [Plus guidance](https://help.openai.com/en/articles/6950777-what-is) and [credit eligibility](https://help.openai.com/en/articles/20001626-api-credits-benefit-for-eligible-chatgpt-subscriptions) indicate Plus does not include API usage or current Pro/Business API grant. No organizer API key present in supplied input list. Do not assume account entitlement; verify registration email and live resources.

[DESIGN] Offline-first reproducible agent; optional explicit model adapter only if authorized/available and improves measured quality. If no model used during final run, disclose zero runtime calls/tokens/cost, separately explain development used AI. Any meaningful offline model preprocessing must be honestly attributed and documented (not disguise inference as free). Distinguish unknown usage from zero.

## 7. Remaining verification

- Live edition weighting, accepted formats/limits, submission availability, interview and model/credit details.
- Exact report versioning, duplicate/grouped delivery semantics, historical vs current caps and capacity conversion, quote/economics provenance, partial windows and lack of comparable peers across cases.
- Request families in all 500 questions; optional fields and sample expectations beyond examples.
- Runtime availability and media decoder; sample media inspection has not yet occurred.
- Official scoring internal rubric/hidden data: not available; do not reverse-engineer private evaluator or use case-ID answer lookup.
