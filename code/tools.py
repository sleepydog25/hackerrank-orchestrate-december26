"""Bounded evidence tools using read-only SQLite connections and parameterized SQL."""
import re
import hashlib
import json
import sqlite3
from pathlib import Path

TABLES = ("case_scopes", "ads", "delivery_report", "outcome_reports",
          "secondary_reports", "ad_limits", "ab_tests", "video_segment_metrics")


def validate_media_observations(observations):
    """Reject an observation whose structured frame evidence is outside its source."""
    if not isinstance(observations, dict):
        raise ValueError("Media observations must be a SHA-256 keyed object")
    for digest, item in observations.items():
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or not isinstance(item, dict):
            raise ValueError("Invalid media observation key or record")
        if not all(isinstance(item.get(field), str) and item[field].strip()
                   for field in ("method", "observation", "limitations")):
            raise ValueError("Media observation lacks method, facts or limitations")
        bounds = item.get("bounds")
        frames = item.get("frame_timestamps_seconds", [])
        duration = item.get("duration_seconds")
        if bounds is None:
            if frames or duration is not None:
                raise ValueError("Still-image observation has video frame fields")
            continue
        if (not isinstance(bounds, list) or len(bounds) != 2 or
                not isinstance(duration, (int, float)) or duration <= 0 or
                not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in bounds) or
                not 0 <= bounds[0] <= bounds[1] <= duration or
                not isinstance(frames, list) or not frames or
                not all(isinstance(x, (int, float)) and not isinstance(x, bool) and
                        bounds[0] <= x <= bounds[1] for x in frames)):
            raise ValueError("Media observation frame timestamp outside video bounds")


def latest(rows, keys, order=("reported_on",)):
    """Select versions after the caller's visibility filter, never sum snapshots."""
    selected = {}
    for row in rows:
        key = tuple(row[k] for k in keys)
        rank = tuple(row[k] for k in order)
        if key not in selected or rank > tuple(selected[key][k] for k in order):
            selected[key] = row
        elif rank == tuple(selected[key][k] for k in order) and row != selected[key]:
            raise ValueError("Ambiguous equally current evidence")
    return list(selected.values())


class EvidenceTools:
    def __init__(self, dataset, trace=None):
        self.root = Path(dataset).resolve()
        self.trace = trace
        self.connections = {}
        for table in TABLES:
            conn = sqlite3.connect((self.root / (table + ".sqlite")).as_uri() + "?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA query_only=ON")
            self.connections[table] = conn
        self.briefs = {}
        observation_path = Path(__file__).with_name("media_observations.json")
        self.media_observations = json.loads(observation_path.read_text(encoding="utf-8")) if observation_path.is_file() else {}
        validate_media_observations(self.media_observations)
        for path in sorted((self.root / "campaign_briefs").glob("*.md")):
            text = path.read_text(encoding="utf-8")
            match = re.search(r"Campaign ID\*\*\s+`([^`]+)`", text)
            if match:
                if match[1] in self.briefs:
                    raise ValueError("Duplicate campaign brief")
                self.briefs[match[1]] = {"source_id": path.relative_to(self.root).as_posix(), "text": text}

    def close(self):
        for conn in self.connections.values():
            conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _rows(self, table, where="1=1", args=()):
        return [dict(row) for row in self.connections[table].execute(
            f"SELECT * FROM {table} WHERE {where}", args)]

    def _in(self, table, field, values, extra="", args=()):
        values = sorted(set(values))
        if not values:
            return []
        return self._rows(table, field + " IN (" + ",".join("?" for _ in values) + ")" + extra,
                          (*values, *args))

    def _emit(self, tool, args, rows):
        if self.trace:
            self.trace(tool, args, rows)
        return rows

    def get_brief(self, campaign_id):
        if campaign_id not in self.briefs:
            raise ValueError("Campaign brief unavailable")
        return self._emit("get_brief", {"campaign_id": campaign_id}, self.briefs[campaign_id])

    def get_scopes(self, case_id):
        return self._emit("get_scopes", {"case_id": case_id},
                          self._rows("case_scopes", "case_id=?", (case_id,)))

    def get_deliveries(self, scope_ids, cutoff):
        return self._emit("get_deliveries", {"scope_ids": sorted(scope_ids), "as_of": cutoff},
                          self._in("delivery_report", "scope_id", scope_ids,
                                   " AND delivery_date<=?", (cutoff,)))

    def get_reports(self, delivery_ids, cutoff):
        result = {}
        for table, key in (("outcome_reports", "event"), ("secondary_reports", "metric")):
            visible = self._in(table, "delivery_id", delivery_ids, " AND reported_on<=?", (cutoff,))
            result[table] = latest(visible, ("delivery_id", key))
        return self._emit("get_reports", {"delivery_ids": sorted(delivery_ids), "as_of": cutoff,
                          "selection": "latest per delivery/event or metric after publication filter"}, result)

    def get_limits(self, scope_ids, cutoff):
        visible = self._in("ad_limits", "scope_id", scope_ids,
                           " AND reported_on<=? AND effective_on<=?", (cutoff, cutoff))
        return self._emit("get_limits", {"scope_ids": sorted(scope_ids), "as_of": cutoff,
                          "selection": "latest effective_on, reported_on per scope/ad"},
                          latest(visible, ("scope_id", "ad_id"), ("effective_on", "reported_on")))

    def inspect_creative(self, ad_ids):
        rows = self._in("ads", "ad_id", ad_ids)
        for row in rows:
            # Carousel entries contain multiple newline-separated paths.
            row["media_files"] = []
            for path in row["media_path"].splitlines():
                if not path.strip():
                    continue
                media = (self.root / path.strip()).resolve()
                if not media.is_relative_to(self.root):
                    raise ValueError("Creative media escapes dataset")
                row["media_files"].append({"path": path.strip(), "exists": media.is_file()})
                if media.is_file() and media.suffix.lower() in {".jpg", ".jpeg", ".png", ".mp4"}:
                    digest = hashlib.sha256(media.read_bytes()).hexdigest()
                    if digest in self.media_observations:
                        row["media_files"][-1]["sha256"] = digest
                        row["media_files"][-1]["verified_observation"] = self.media_observations[digest]
            row["media_exists"] = all(m["exists"] for m in row["media_files"]) if row["media_files"] else None
            row["inspection"] = ("Copy and CTA inspected; some media frames hash-matched to verified observations, with bounds stated in each observation."
                                 if any("verified_observation" in m for m in row["media_files"])
                                 else "Copy and CTA inspected; image/video content not inspected.")
        return self._emit("inspect_creative", {"ad_ids": sorted(ad_ids)}, rows)

    def get_comparisons(self, delivery_ids, cutoff):
        visible = self._in("ab_tests", "delivery_id", delivery_ids, " AND reported_on<=?", (cutoff,))
        # Retrieve complete designs, rather than silently dropping an arm outside the input set.
        rows = self._in("ab_tests", "comparison_id", [r["comparison_id"] for r in visible],
                        " AND reported_on<=?", (cutoff,))
        return self._emit("get_comparisons", {"delivery_ids": sorted(delivery_ids), "as_of": cutoff}, rows)

    def get_segments(self, delivery_ids, cutoff):
        visible = self._in("video_segment_metrics", "delivery_id", delivery_ids,
                           " AND reported_on<=?", (cutoff,))
        return self._emit("get_segments", {"delivery_ids": sorted(delivery_ids), "as_of": cutoff},
                          latest(visible, ("delivery_id", "segment_start_ms", "segment_end_ms")))
