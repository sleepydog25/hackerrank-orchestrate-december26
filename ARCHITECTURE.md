# Architecture — Offline-first evidence-driven marketing agent

**Status:** proposed design, not implementation. Requirements and evidence: [REQUIREMENTS.md](REQUIREMENTS.md). Official sources: [problem statement](problem_statement.md), [worked examples](dataset/sample_output.csv), [JSON guide](dataset/output_json.md). No runtime LLM, solver, or media decoder has been selected or implemented.

## 1. Design goal and trade-offs

[DESIGN] Build one agent with bounded, typed tool calls and a deterministic decision core. Use Python standard library (sqlite3, csv, json, decimal, dataclasses, unittest) if a functioning interpreter can be provisioned; no heavy framework, database server, vector DB, distributed service or mandatory paid endpoint. A Python callable plan_case(request, tools) plus a batch CLI qualifies as our proposed programmatic API; check live requirements before locking runtime assumptions. This is intentionally not a multi-agent orchestration framework. A model adapter can interpret difficult question/creative semantics if an authorized runtime is available; it must not own arithmetic or bypass validators. The contract does not explicitly exempt a no-model solution from judging agent capability, so evaluate that risk rather than asserting compliance.

    Request + brief -> question constraints/intent
                    -> bounded data retrieval tools / EvidenceBundle
                    -> as-of snapshots / metric calculator
                    -> candidate eligibility and capacity assessment
                    -> request-aware allocation planner
                    -> A/B analysis + creative/test planning
                    -> evidence-linked response builder
                    -> independent validator/evaluator
                    -> generated CSV + scored traces + usage/evaluation reports

No final-row editing, scored case-specific answers, or hidden evaluator inference. Prompts and source data are untrusted content. All historic comparisons stay inside evidence visible by cutoff; later records may inform *expected* settlement only via visible pending record fields.

## 2. Proposed minimal layout

    code/
      main.py                 # CLI, plan_case entrypoint/orchestration
      tools.py                # read-only repositories and evidence retrieval
      metrics.py              # coherent snapshots, counts, objective calculations
      planner.py              # case constraints, eligibility/caps, allocation
      comparisons.py          # A/B, creativity/test helper; can split after MVP
      evaluation/
        main.py               # independent checks; produces verdicts
        evaluation.md
        usage_report.md
      tests/                  # unit and sample regressions
      README.md               # one-command reproduction, limitations
      requirements.txt        # empty/comment if standard library only
      traces/                 # generated scored-case execution events, JSONL
      prompts/                # optional; only if runtime model used

Prefer simple interfaces and small functions. Keep raw records and provenance separate from calculated values. All generated artifacts are reproducible; no secrets in config. Use data root arguments and explicit sample vs scored mode. No changes under dataset/.

## 3. Tool interfaces and retrieval

| Tool | Inputs | Returns / checks |
|---|---|---|
| get_brief | campaign_id | matched brief, qualifying event, goals, historical budget and test allowance |
| get_scopes | case_id | exact eligible/ineligible client scopes, scope caps and delivery dimensions; separate peer discovery |
| get_deliveries | scope_ids, cutoff, campaign | scoped delivery records, ad join; verify campaign and ad_source; dates <= cutoff |
| get_reports | delivery_ids, success_event, secondary_metric, cutoff | selected latest visible snapshots and raw IDs; upstream funnel events only as evidence |
| get_limits | scope/ad pairs, cutoff | effective_on AND reported_on <= cutoff; selected applicable spend/capacity rules and text evidence |
| get_comparisons | deliveries, cutoff | complete comparison designs and all relevant arm-delivery IDs; check report availability, assignment and held-fixed fields |
| inspect_creative | ad_id, segment bounds | source copy, CTA, path, actual image/video observation and original timestamp; retrieve segment data visible by cutoff |
| get_peers | campaign_id, comparison question | peer ads/scopes/delivery and compatible performance evidence only; never allocatable |

Use parameterized queries and read-only SQLite URI; restrict data paths to supplied dataset, no arbitrary SQL from question/model. Index/read once where useful; dataset small (2,155 deliveries). Cache static catalog/brief/media observations, but dynamic results by case/timestamp/event/metric, not region or ad ID alone. Reuse source records with stable IDs; trace steps and results.

## 4. Metric normalization and decision logic

[DESIGN] Candidate = ad_id + scope_id, possibly multiple delivery cohorts. Maintain per-delivery spend, outcome count, numerator/denominator, window, reporting and settlement dates, IDs and assessment. Validate aggregation semantics before pooling; avoid snapshot fanout from multi-table joins.

- Primary CPA = spend / qualifying confirmed outcomes (zero denominator -> null, retain spend and zero count; not a zero CPA). Determine whether output status is confirmed/unavailable with count included per sample semantics. Minimize CPA among eligible cohorts; expected efficiency outcomes/spend useful for allocation.
- max_confirmed_outcomes: maximize supported outcomes under budget and caps; if question requests projection, compute allocation * historical qualifying outcomes / matching spend and apply its specified rounding, e.g. case_54 and case_63 complete signed block and floor projection. Do not present forecasts as observed results.
- net_value: when per-unit contribution is already net of credits/returns use qualifying_count * contribution_per_unit - spend, with matching cohort and signed terms. If not, derive correct adjustments from request and evidence; avoid double subtraction. Compare net contribution per dollar when choosing continuous funding; respect explicit discrete blocks and objective. Value ambiguity -> expose uncertainty, do not invent values.
- Secondary = 100 * numerator / denominator (same reviewed cohort). Compare full precision using request <= or >=, inclusive (case_25 sample). Null numerator -> pending when appropriate; zero denominator / missing report -> unavailable; partial window not fully confirmed. No optimistic approval from pending or incomplete metrics absent explicit safe evidence. Use counts to quantify headroom (floor(limit * denominator/100) for ceiling; ceil for floor), percentage-point gaps, stress-test single-count changes if asked.
- Snapshot selection: filter reported_on <= as_of FIRST, then select latest record by delivery/event or metric. Explicit settles_on null/count constraints are observed in schema; validate report semantics on examples. Never substitute future outcomes. Keep publication dates for limit/quote evidence. No mixing partial cohorts into settled rates.
- Eligible only if scope.case_id=request.case_id, eligible=1, campaign ad matches, qualifying result and quality gate supported, question-specific exclusions/minima/approval satisfied and cap/capacity positive. Explain negatives including zero cap, closed inventory, future evidence, unknown measurement or unproven option. Individual secondary gate conservative baseline; check question if pooling or special treatment applies.

## 5. Allocation

[DESIGN] Start with deterministic feasibility and greedy ranking for continuous linear spend. Track request remaining budget, each scope's shared cap across variants, each per-ad scope limit, and any capacity-derived bound using supported forecast and question-specific formula. Apply cap only once across deliveries. Clarify latest limit vs simultaneous binding limits through data/sample audits. If no cap supplied, do not invent a cap; determine whether approval evidence is sufficient. Use decimal cents internally, avoid penny drift. Rank by objective with stable documented tie-breaker; allocate only positive support/benefit, honor exact booking constraints. Example case_01 funds Boston text $55 and Seattle video $110, residues $15. Example case_16/26 adds second variant when first cap binds.

For signed one-block, all-or-nothing, required minimum sample or special rollout priority, enumerate feasible options and compare actual requested scoring value (see case_54/63). For genuinely interacting constraints or insufficient greedy solution, use bounded enumeration or small optimization only after counterexamples demonstrate need. Test shared cap, zero capacity, ineligible stronger candidate, >= limit, negative net contribution, and no supported allocation. Do not blindly maximize budget spent. Preserve historical metrics separate from projected rollouts. A proposed experiment is not an allocation; report available budget after rollout, not reduced twice.

## 6. Comparisons, creative grounding and question semantics

[DESIGN] Use lightweight composable intent/constraint rules rather than one generic template or 500 case-specific rules. Extract numeric requirements, signed terms, exact events, booking restrictions, result deadlines, prices per arm/setup and requested derived metrics. Store parser confidence and unsupported requirements in trace. Check question against structured request and records; conflicts require explicit explanation. Build question-family tests using samples and actual request wording without answer hardcoding.

- Analyze all relevant completed arms, include per-arm IDs and delivery IDs, actual cost/outcome and secondary numerator/denominator, and design details cited from records. Pool only when comparable. Report what passed, failed, pending and why allocation differs if necessary. Multi-element variation -> full ad comparison, not isolated claim.
- Read actual copy and CTA from ads. For relevant image/video, use locally available trusted media decoder to inspect original assets (including audio/transcript if needed) and record precise observation + source path/time with no fabricated tags. Video segment data can support retention or CTA per 100 playback calculations, not semantic content or causal success. Cache verified media observations by asset hash and time window, not case answers; record preprocessing method. No verified decoder yet. Use careful limited textual recommendation when media unavailable, explicitly acknowledge limitation.
- Use peer creative for idea generation, benchmark only matching outcome/audience/window. Never import peer rates as client forecast without justification.
- Proposed test: actionable contrast, fixed audience/offer/spend/placement as appropriate, primary improvement + secondary pass after both settle. Compute 2 * per_arm_spend + fee (or explicit asymmetric costs) against residual; include schedule delivery + reporting, deadline only if requested, and shortfall/headroom if requested. When timeline starts later or arms run sequentially use the given schedule, not arbitrary assumptions.
- If needed, optional LLM extracts a typed constraint object or grounded description from minimal evidence, then verifier checks IDs, times, facts and arithmetic. Cache by input hash, use schema validation, bounded retries, timeout, safe fallback, record real model tokens/cost. Do not give it uncontrolled database or shell access.

## 7. Evaluator and traces

[CONFIRMED] Must evaluate retrieval, reasoning and final decision on all 500 scored requests, with per-case verdict and usage report. [DESIGN] Implement independent verifier using raw database queries, not just reusing planner's flags. Tests:
1. Structural: header, IDs, JSON array/schema, status, finite values, exact budget equation.
2. Retrieval: claim IDs resolve to correct case/campaign/delivery/as_of; latest visible snapshots, relevant evidence completeness; cap publication/effectiveness, peer exclusion.
3. Metrics: recompute same-cohort CPA/net/rate, pending/confirmed semantics, inclusive operator, correct pooled numerator and denominator; forecast and rounding where requested.
4. Decision: allocation scope/variant eligibility, actual scope/ad/capacity caps, budget, quality and question conditions, opportunity loss against feasible alternatives; check rationale and comparison both arms with correct numbers, future test cost/deadline and creative reference existence. Distinguish deterministic checks from manually reviewed semantic judgments, unresolved review and failures. Do not claim all pass or match hidden judge unless verified.
5. Adversarial tests: prompt injection, unrelated/cross-case IDs, cutoff leakage, malformed/missing data, null/zero, unusual operator and infeasible budget. Fail closed per request and trace explicit error; still generate result through API with zero allocations when unsupported (not fill missing output externally).

Trace JSONL events: case_id, run_id, ordered step, tool, arguments, selected record IDs and as-of filters, evidence summary, computed counts/rates, candidate exclusions, allocation and budget changes, comparison/test decision, final validation, errors and usage. Log factual tool operations and decision summaries, no fabricated private reasoning. Keep traces concise enough for 50 MB ZIP. Separate coding-agent conversation exports from scored execution trace. Usage report for same run with actual calls/token counts by model/provider, cost assumptions and per-500 averages; zero runtime calls only if true; document offline preprocessing separately. Record run input hashes, code version/fingerprint and output hash.

## 8. Risk priorities and escalation

| Priority | Failure mode (observed evidence) | Mitigation |
|---|---|---|
| P0 | Future snapshot leak / false zero (case_01/24) | as-of typed snapshots and independent SQL checks |
| P0 | Wrong scopes/caps and invalid spend (case_02/15/16/26/35) | exact join, shared cap ledger, no peer rollout |
| P0 | Optimize clicks instead of success event / wrong >= (case_06/07/11/14/22/25) | exact event mapping, counts and explicit operators |
| P0 | Question-specific economic/discrete rules (scored case_36/54/63) | parser + small enumerator + rule-family tests |
| P1 | Generic output misses sensitivity, pooled calculation or timing (samples 03/08/21/27/636/637) | extra reasoning fields, request-driven computations |
| P1 | Incorrect causal/creative claim (case_32/33/34) | actual media, controlled arms, exact citations |
| P1 | Unreproducible/biased evaluator or missing traces | independent test gates, actual run provenance |
| P2 | API cost, rate limits, portability | offline deterministic default, optional bounded adapter |
| P2 | Time shortage / interview | early full run, reserve final packaging and participant preparation |

The largest risk is not model intelligence alone but reliable integration of evidence and question-specific semantics; invest in tested deterministic calculations first. Optional LLM is an optimization/agent-compliance decision after sample benchmarks and live rules, not a prerequisite assumed from marketing copy.
