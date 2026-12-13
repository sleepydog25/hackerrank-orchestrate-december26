"""Reproducible, manifest-checked local submission staging.

This script never edits a generated CSV or a verified run. It copies the exact
source bound to a run manifest before making a release archive.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import tempfile
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
CODE = ROOT / "code"
DEFAULT_RUN = CODE / "evaluation" / "phase4b_media_complete"
HEADER = [
    "case_id", "allocations_json", "unallocated_budget_usd",
    "decision_metrics_json", "creative_recommendations_json",
    "comparisons_json", "evidence_refs_json", "rationale",
]
JSON_COLUMNS = [name for name in HEADER if name.endswith("_json")]


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def require_hash(path: Path, expected: str) -> None:
    if not path.is_file() or digest(path) != expected:
        raise ValueError(f"Missing or changed file: {path}")


def check_csv(path: Path) -> None:
    data = path.read_bytes()
    if data.startswith(b"\xef\xbb\xbf") or b"\r" in data:
        raise ValueError("Output must be BOM-free UTF-8 with LF line endings")
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != HEADER:
            raise ValueError(f"Unexpected CSV header: {reader.fieldnames}")
        rows = list(reader)
    with (ROOT / "dataset" / "marketing_requests.csv").open(encoding="utf-8", newline="") as stream:
        expected = {row["case_id"] for row in csv.DictReader(stream)}
    ids = [row["case_id"] for row in rows]
    if len(rows) != 500 or len(set(ids)) != 500 or set(ids) != expected:
        raise ValueError("CSV does not cover exactly the 500 scored cases")
    for row in rows:
        for column in JSON_COLUMNS:
            cell = row[column]
            value = json.loads(cell)
            if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
                raise ValueError(f"Invalid JSON array in {row['case_id']} {column}")
            if json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False) != cell:
                raise ValueError(f"Noncompact or nonfinite JSON in {row['case_id']} {column}")


def check_run(run: Path, output: Path) -> dict:
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("mode") != "scored" or manifest.get("request_count") != 500 or manifest.get("error_cases") != 0:
        raise ValueError("Manifest is not a complete error-free scored run")
    for name, expected in manifest["code_hashes"].items():
        require_hash(CODE / name, expected)
    for name, expected in manifest["input_hashes"].items():
        require_hash(ROOT / "dataset" / name, expected)
    require_hash(output, manifest["output_sha256"])
    require_hash(run / "traces.jsonl", manifest["trace_sha256"])
    check_csv(output)
    verdicts = json.loads((run / "verdicts.json").read_text(encoding="utf-8"))
    if len(verdicts) != 500:
        raise ValueError("Expected 500 actual evaluator verdicts")
    summary = json.loads((run / "evaluation_summary.json").read_text(encoding="utf-8"))
    if sum(summary.get(key, 0) for key in ("PASS", "FAIL", "NEEDS_REVIEW")) != 500:
        raise ValueError("Evaluator verdict totals do not cover 500 cases")
    report = (CODE / "evaluation" / "evaluation.md").read_text(encoding="utf-8")
    usage = (CODE / "evaluation" / "usage_report.md").read_text(encoding="utf-8")
    if manifest["run_id"] not in report or manifest["run_id"] not in usage:
        raise ValueError("Reports do not identify this exact run")
    if sum(line.startswith("| case_") for line in report.splitlines()) != 500:
        raise ValueError("Evaluation report lacks 500 case rows")
    return manifest


def snapshot(run: Path, output: Path, destination: Path) -> None:
    manifest = check_run(run, output)
    if destination.exists():
        raise FileExistsError(f"Snapshot already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="snapshot-", dir=destination.parent) as tmp:
        stage = Path(tmp)
        (stage / "run").mkdir()
        for name in manifest["code_hashes"]:
            target = stage / "code" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(CODE / name, target)
        for name in ("README.md", "requirements.txt", "release.py"):
            shutil.copy2(CODE / name, stage / "code" / name)
        for name in ("evaluation.md", "usage_report.md"):
            shutil.copy2(CODE / "evaluation" / name, stage / "code" / "evaluation" / name)
        for name in ("manifest.json", "traces.jsonl", "verdicts.json", "evaluation_summary.json", "failure_inventory.json"):
            shutil.copy2(run / name, stage / "run" / name)
        shutil.copy2(output, stage / "output.csv")
        (stage / "SNAPSHOT.json").write_text(json.dumps({
            "run_id": manifest["run_id"], "output_sha256": manifest["output_sha256"],
            "trace_sha256": manifest["trace_sha256"], "source_run": str(run.relative_to(ROOT)),
        }, indent=2) + "\n", encoding="utf-8")
        for name, expected in manifest["code_hashes"].items():
            require_hash(stage / "code" / name, expected)
        require_hash(stage / "output.csv", manifest["output_sha256"])
        require_hash(stage / "run" / "traces.jsonl", manifest["trace_sha256"])
        shutil.move(str(stage), str(destination))
    print(f"Verified snapshot: {destination}")


def package(snapshot_dir: Path, archive: Path) -> None:
    manifest = json.loads((snapshot_dir / "run" / "manifest.json").read_text(encoding="utf-8"))
    for name, expected in manifest["code_hashes"].items():
        require_hash(snapshot_dir / "code" / name, expected)
    require_hash(snapshot_dir / "output.csv", manifest["output_sha256"])
    require_hash(snapshot_dir / "run" / "traces.jsonl", manifest["trace_sha256"])
    archive.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="package-", dir=ROOT / "submission-stage") as tmp:
        stage = Path(tmp)
        shutil.copytree(snapshot_dir / "code", stage, dirs_exist_ok=True)
        (stage / "evaluation" / "scored_run").mkdir(parents=True, exist_ok=True)
        for name in ("manifest.json", "traces.jsonl", "verdicts.json", "evaluation_summary.json", "failure_inventory.json"):
            shutil.copy2(snapshot_dir / "run" / name, stage / "evaluation" / "scored_run" / name)
        readme = (stage / "README.md").read_text(encoding="utf-8")
        readme += "\n## Release reproduction\n\nExtract this ZIP beside the supplied `dataset/` directory, then run from the extracted directory:\n\n```powershell\npython main.py --mode scored --dataset ../dataset --output ../output.csv --run-dir evaluation/reproduced_run\npython evaluation/main.py --mode scored --dataset ../dataset --output ../output.csv --run-dir evaluation/reproduced_run\n```\n\nThe supplied scored trace and exact run manifest are in `evaluation/scored_run/`. The runtime uses no external model or paid API. The evaluation report keeps unresolved semantic cases as NEEDS_REVIEW.\n"
        (stage / "README.md").write_text(readme, encoding="utf-8", newline="\n")
        with tempfile.NamedTemporaryFile(prefix="code-", suffix=".zip", dir=archive.parent, delete=False) as file:
            temp_archive = Path(file.name)
        try:
            with zipfile.ZipFile(temp_archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
                for path in sorted(stage.rglob("*")):
                    if path.is_file():
                        z.write(path, path.relative_to(stage).as_posix())
            with zipfile.ZipFile(temp_archive) as z:
                if z.testzip() is not None:
                    raise ValueError("Corrupt archive")
                names = set(z.namelist())
                required = {"main.py", "README.md", "requirements.txt", "evaluation/main.py", "evaluation/evaluation.md", "evaluation/usage_report.md", "evaluation/scored_run/traces.jsonl", "evaluation/scored_run/manifest.json"}
                if not required <= names or any(name.startswith(("dataset/", ".git/", "__pycache__/")) for name in names):
                    raise ValueError("Archive violates required layout")
                for name, expected in manifest["code_hashes"].items():
                    if hashlib.sha256(z.read(name)).hexdigest() != expected:
                        raise ValueError(f"Archive source hash mismatch: {name}")
                if hashlib.sha256(z.read("evaluation/scored_run/traces.jsonl")).hexdigest() != manifest["trace_sha256"]:
                    raise ValueError("Archived trace hash mismatch")
            temp_archive.replace(archive)
        finally:
            temp_archive.unlink(missing_ok=True)
    print(f"Verified code archive: {archive} ({digest(archive)})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("check", "snapshot", "package"))
    parser.add_argument("--run-dir", type=Path, default=DEFAULT_RUN)
    parser.add_argument("--output", type=Path, default=ROOT / "output.csv")
    parser.add_argument("--snapshot-dir", type=Path, default=ROOT / "submission-stage" / "fallback-20261212T192848.755344Z")
    parser.add_argument("--archive", type=Path, default=ROOT / "code.zip")
    args = parser.parse_args()
    if args.action == "check":
        result = check_run(args.run_dir.resolve(), args.output.resolve())
        print(f"Verified run: {result['run_id']}")
    elif args.action == "snapshot":
        snapshot(args.run_dir.resolve(), args.output.resolve(), args.snapshot_dir.resolve())
    else:
        package(args.snapshot_dir.resolve(), args.archive.resolve())
