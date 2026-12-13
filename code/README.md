# Offline marketing allocation agent

This is an offline tool-using Python agent with deterministic calculations and a callable API. It retrieves the brief, scopes, deliveries, reports, limits, copy/CTA, comparison designs and segment records; calculates metrics; excludes unsupported candidates; allocates continuous USD cents; and validates the result. No framework, package installation, network call, API key, or runtime LLM is needed.

**Status:** Phase 4C local release candidate. See `../PHASE4_CHECKPOINT.md`, `../PHASE4_REPORT.md`, and `evaluation/phase4c_final_20261213/` for the latest verified run. All 500 scored cases have independent verdicts, but all remain `NEEDS_REVIEW` because applicable semantic dimensions are incomplete. Zero-runtime-model acceptance has not been confirmed with live competition rules.

## Setup and reproduction

Requires Python 3.10+ with standard-library SQLite. Tested locally with Python 3.15.3 / SQLite 3.53.4. The working interpreter is outside PATH; the WindowsApps alias should not be used here. From the repository root in PowerShell:

```powershell
$phase2Python = 'C:\Users\User\AppData\Local\Programs\Python\Python315\python.exe'
& $phase2Python code/profile_data.py
& $phase2Python -m unittest discover -s code/tests -v
& $phase2Python code/main.py --mode sample
& $phase2Python code/evaluation/main.py
```

With a working Python on PATH, replace `& $phase2Python` with `python`. No dependencies need installing (`requirements.txt` is comments only).

Sample mode writes `../sample-generated.csv` and `evaluation/sample_run/{traces.jsonl,manifest.json}` relative to `code/`. The evaluator reads that run and writes `evaluation/sample_regression.md` and `evaluation/sample_run/verdicts.json`. Generated run artifacts are ignored by Git. All JSON fields are compact arrays; CSV uses UTF-8 and LF. Do not edit generated CSV; fix source and rerun. The evaluator rejects changed output, traces, input hashes or source hashes. Re-run the agent after changing Python source.

The scored run used for the current repository-root `output.csv` was:

```powershell
& $phase2Python code/main.py --mode scored --dataset dataset --output output.csv --run-dir code/evaluation/phase4c_final_20261213
& $phase2Python code/evaluation/main.py --mode scored --dataset dataset --output output.csv --run-dir code/evaluation/phase4c_final_20261213
```

This produced 500 plans and 500 independent local verdicts. For a new run, choose a fresh run directory and never overwrite the verified one. Current verdicts are PASS 0, FAIL 0, NEEDS_REVIEW 500; they are not an official score or a release claim.

## API

Put `code/` on the Python import path:

```python
from main import plan_case, load_requests
from tools import EvidenceTools
from tracing import Trace

request = load_requests("dataset/sample_marketing_requests.csv")[0]
trace = Trace("example-run", request.case_id)
with EvidenceTools("dataset") as tools:
    plan = plan_case(request, tools, trace)
# plan contains native JSON arrays; trace.events contains ordered factual operations.
```

`plan_case` accepts a `Request` or an input CSV row dictionary. Invalid input raises before execution. Evidence/metric/validation errors produce an explicitly withheld plan and an error trace. SQLite connections are read-only and query-only. Query parameters are bound; question text cannot execute SQL, shell commands or model instructions. File paths stay inside the supplied data root. Carousel `media_path` values contain newline-separated paths and are checked individually.

## Decisions and assumptions

- Snapshot selection: restrict delivery/publication dates to `as_of`, then choose latest delivery/event or delivery/metric. Limits also require effective date <= cutoff, with latest effective date then publication replacing older versions. Conflicting tied versions fail closed.
- Counts: qualifying event and `stage=outcome` must match. Pending, missing, partial, measured zero and undefined CPA remain distinct. Expected settlement does not turn NULL into zero. Exact numerator/denominator comparison enforces inclusive `<=` and `>=` without rounding the gate.
- Cohorts: aggregate distinct deliveries, never snapshots. Mixed definitions/review windows are conservatively unsupported. At least one incomplete member prevents a confirmed aggregate. Historical outcome counts remain separate from projected capacity calculations.
- Allocation: rank eligible, confirmed, quality-passing candidates by positive marginal outcomes per dollar or net contribution per dollar. Track remaining budget and shared scope spend; intersect the selected ad cap and capacity-derived bound. Capacity assumes repeatable historical efficiency. Stable ties use scope ID then ad ID. Unknown net economics withhold funding.
- Comparisons: report recorded arms, counts, spend, assignment warnings, catalog changes and observed better arm; do not infer isolated creative causation. A unique-media SHA index and 84 hash-bound visual observations cover every indexed asset. Video audio was not inspected.
- Traces: each request records tools, selected raw records and cutoff parameters, calculated metrics, exclusions, budget changes, comparison decisions, explicit limitations, validation, final plan and actual zero runtime usage. No private reasoning is recorded. Manifest includes code/input hashes and output/trace hashes. Wall-clock run ID changes; identical input/code produces the same CSV.

## Validation and known gaps

`tests/test_core.py` has synthetic tests for cutoff/versioning, null/zero, inclusive gates, pooled arithmetic, partial windows, net value, shared/ad/capacity limits, cents, peer exclusion, read-only SQL, path handling, error fallback, trace validation, comparison reporting and tamper detection. Every official sample also runs through the API, structural validator and raw-SQL audit. Samples are imported only by development tests/evaluator, never the planner.

The sample report distinguishes **core PASS** from **NEEDS_REVIEW** for complete semantics. It checks exact allocation/residual maps, 270 worked-example candidate metrics with two-decimal rounding tolerance, plus independent raw-SQL recomputation and caps. Extra non-funded candidates may appear in our metrics; allocation order and prose need not match the worked examples. These are local regression checks, not the official score.

Outstanding work: independently verify global objective optimality beyond the 26 one-block cases, full assignment and delivered-payload comparability for 96 completed-comparison cases, all price and result-timing variants for 172 proposed-test cases, requested visual or audio segments and creative advice, and per-question peer/language/rationale completeness. The evaluator records eight semantic dimensions per case and withholds PASS while any applicable dimension is pending. The local release package preserves these honest verdicts; no official upload has been made.

Runtime usage is exactly zero model calls/tokens/cost because there is no model adapter. Development used a coding assistant; its provider usage is not measured by this program and must not be represented as zero development cost. Supplied credentials are neither stored nor used.
