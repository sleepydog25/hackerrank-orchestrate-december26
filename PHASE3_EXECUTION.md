# Phase 3 execution protocol — resumable, quota-aware

**Planning status:** READY; implementation not started here. User estimates approximately 50% allowance remaining. This is not a measured grant or guaranteed reset. Recommended coding model: GPT-6.2 Sol with medium reasoning if offered; high only for difficult decision logic/audit, low for mechanical tasks. Do not rely on model access or quota telemetry being available. Continue in the same coding conversation if desired; repository state is the authoritative handoff.

## Preserve the verified Phase 2 baseline

Read PROJECT_STATE.md first, then relevant DATA_PROFILE.md, REQUIREMENTS.md, ARCHITECTURE.md, IMPLEMENTATION_PLAN.md, AGENTS.md, problem_statement.md, dataset/output_json.md, code/README.md and code/evaluation/sample_regression.md. Phase 2 measured 77/77 tests, 37/37 sample allocation/residual matches, 270/270 metric matches; semantic coverage remains NEEDS_REVIEW. Do not rewrite verified retrieval and arithmetic casually. Do not infer current live score. No paid API or credential use authorized.

Use explicit Python:
    & 'C:\Users\User\AppData\Local\Programs\Python\Python315\python.exe' -m unittest discover -s code/tests -v

Run the sample and evaluator again after source changes; preserve exact sample allocation and metric regressions unless a justified contract correction is explicitly documented and tested. Run checks:
    & $py code/main.py --mode sample
    & $py code/evaluation/main.py

## Work units and exit gates (each separately resumable)

| Unit | Priority / work | Exit gate |
|---|---|---|
| 3A | P0: Verify current tests; obtain early 500-case *draft* baseline and identify errors, unsupported constraints and question families from real wording and limits. No final claims. | Measured baseline, counts, representative failures and checkpoint. |
| 3B | P0: Generic typed request constraints: signed complete blocks, min confirmed outcomes, ad-specific economics and applicable effective/publication dates, explicit priorities, other quote-specific restrictions. Use enumeration for discrete choices and exact money/cap validation. | New positive/negative synthetic tests; sample core regression; scored draft targeted review. |
| 3C | P1: Requested cross-scope pooling, sensitivities, percentage points/headroom and conditional forecasts. Reconcile cohort counts and evidence IDs. A/B designs, all relevant arms, proper variation vs held fixed and comparability; feasible budget/timing of proposed tests including one-time fees and result settlement. | Tested requested-extra computations, both-arm metrics, feasible/infeasible tests, no unsupported causal claims; sample regression. |
| 3D | P1: Actual linked media/copy/CTA and peers when needed. Check existing local decoders; no unauthorized installs/paid APIs. Cache verified observations by asset and timestamp, handle carousel paths, no fabricated visuals; use conservative evidence-backed fallback for unavailable observations. | Grounded examples across copy/image/video, timestamp bounds/peer caveats, regression and limitations. |
| 3E | P0: Integrated full 500-case draft, analyze semantic coverage by family and regressions, record manifest/traces/hashes, hand off to Phase 4. | 500 unique parsed rows, structural budget/JSON validation, observed run errors, sample regression, exact commands and unresolved gaps. Phase 4 owns full independent evaluator and final run; Phase 5 owns archives and submission. |

Use a separate ignored draft location, for example:
    & $py code/main.py --mode scored --dataset dataset --output code/evaluation/phase3_run/output.csv --run-dir code/evaluation/phase3_run

Different source versions produce different manifests; never evaluate stale artifacts against a changed source tree. Preserve previous runnable checkpoints where practical (e.g. separate ignored run dirs). Do not modify the official dataset, use sample answers in runtime, hardcode case-ID outputs, or patch CSV rows. Fix code and rerun. Test targeted behavior, not only string equality or blanket pass counts. A local sample match is not the official score.

## Mandatory interruption protocol

Initialize/update PROJECT_STATE.md and create PHASE3_CHECKPOINT.md BEFORE beginning code edits. Keep checkpoints compact (English), update BEFORE starting every risky/long operation and AFTER each unit or meaningful tested change, whichever comes first. A sudden usage-limit interruption cannot guarantee a final callback, so record the current and intended next action proactively. Do not fabricate tests or assume remaining allowance. If user says pause, system gives quota warning, or time/budget is uncertain, stop at nearest safe boundary; do not start new work. Leave source files saved, tests runnable where possible, note partial edits and any known failing tests. Avoid destructive cleanup, git reset, commit or overwrites of unrelated work. No mandatory network calls; if a task is blocked, proceed with independent offline work and record caveat.

Checkpoint fields:
- Updated UTC/local date/time; phase/unit; status (NOT_STARTED / IN_PROGRESS / VERIFIED / BLOCKED / PAUSED).
- Completed items, exactly changed files and intent; current operation and last safe verified state.
- Exact commands, interpreter path, observed test counts/errors and sample allocation/metric regression counts; if not run, say NOT_RUN.
- Draft run path, run_id, hashes, case row/unique-ID and error totals, provenance validity, dataset integrity if checked.
- Remaining work in prioritized order, concrete next command, open decisions and limitations.
- Resource constraints, model usage only if known, time remaining; no fabricated quota values, credentials, or costs.
- Keep PROJECT_STATE.md concise as canonical handoff; append real development turn to log.txt following AGENTS.md.

Suggested reserve: stop launching optional creative work when user reports approximately 10-15 percentage points remaining in current allowance (or sooner if uncertain). Preserve time for handoff and Phase 4. If exhausted mid-unit, a successor reads PHASE3_CHECKPOINT.md, PROJECT_STATE.md and git diff/status, checks actual source and reruns the targeted test before resuming the first unverified action. Do not rerun every completed work unit or repeat expensive media inspection solely because the model changed.

## Resume prompt

Resume Phase 3 from PROJECT_STATE.md and PHASE3_CHECKPOINT.md. Read PHASE3_EXECUTION.md, inspect current git status/diff and files, verify the last safe checkpoint and relevant tests. Continue the first unverified unit; do not restart Phase 2 or repeat verified work. Respect AGENTS.md and update checkpoints after each meaningful change. Keep all generated documentation/plans English and communicate in Traditional Chinese. Stop after the integrated draft gate; do not package or submit.
