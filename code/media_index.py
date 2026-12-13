"""Index unique dataset media bytes and the scored cases that use each asset."""
import argparse
import csv
import hashlib
import json
import sqlite3
from collections import defaultdict
from pathlib import Path


def build_index(dataset):
    dataset = Path(dataset).resolve()
    observations = json.loads(Path(__file__).with_name("media_observations.json").read_text(encoding="utf-8"))
    with (dataset / "marketing_requests.csv").open(encoding="utf-8", newline="") as stream:
        requests = {row["case_id"]: row for row in csv.DictReader(stream)}
    connections = {name: sqlite3.connect((dataset / f"{name}.sqlite").as_uri() + "?mode=ro", uri=True)
                   for name in ("ads", "case_scopes", "delivery_report")}
    try:
        ads = connections["ads"].execute("SELECT ad_id, media_path FROM ads").fetchall()
        cases_by_scope = defaultdict(set)
        for case_id, scope_id in connections["case_scopes"].execute("SELECT case_id, scope_id FROM case_scopes"):
            cases_by_scope[scope_id].add(case_id)
        cases_by_ad = defaultdict(set)
        for scope_id, ad_id in connections["delivery_report"].execute("SELECT DISTINCT scope_id, ad_id FROM delivery_report"):
            cases_by_ad[ad_id].update(cases_by_scope[scope_id])
    finally:
        for conn in connections.values():
            conn.close()
    index = {}
    for ad_id, media_paths in ads:
        for relative in media_paths.splitlines():
            relative = relative.strip()
            if not relative:
                continue
            path = (dataset / relative).resolve()
            if not path.is_relative_to(dataset.resolve()) or not path.is_file():
                continue
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            item = index.setdefault(digest, {"sha256": digest, "paths": set(), "ad_ids": set(), "case_ids": set()})
            item["paths"].add(relative)
            item["ad_ids"].add(ad_id)
            item["case_ids"].update(cid for cid in cases_by_ad[ad_id] if cid in requests)
    for item in index.values():
        item["paths"] = sorted(item["paths"])
        item["ad_ids"] = sorted(item["ad_ids"])
        item["case_ids"] = sorted(item["case_ids"])
        if item["sha256"] in observations:
            item["inspection_status"] = "observed"
            item["inspection"] = observations[item["sha256"]]
        else:
            item["inspection_status"] = "not_inspected"
        questions = [requests[cid]["question"].lower() for cid in item["case_ids"]]
        cues = ("timestamp", "opening", "first shot", "segment", "played", "go live", "creative", "peer")
        item["question_cues"] = {cue: sum(cue in q for q in questions) for cue in cues if any(cue in q for q in questions)}
        item["priority_score"] = (5 * sum(any(term in q for term in ("go live", "go-live", "placement review")) for q in questions)
                                  + 4 * sum(any(term in q for term in ("timestamp", "opening", "first shot", "segment", "played")) for q in questions)
                                  + 2 * sum("creative" in q for q in questions)
                                  + len(item["case_ids"]))
    return sorted(index.values(), key=lambda item: (-item["priority_score"], item["sha256"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path(__file__).resolve().parents[1] / "dataset")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    index = build_index(args.dataset)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"unique_media": len(index), "top": [{"path": x["paths"][0], "cases": len(x["case_ids"]),
                      "priority_score": x["priority_score"]} for x in index[:15]]}))
