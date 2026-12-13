"""Public factual operations, provenance and usage only; no private reasoning."""
import hashlib
import json
from pathlib import Path


def fingerprint(paths, root):
    root = Path(root).resolve()
    return {Path(path).resolve().relative_to(root).as_posix(): hashlib.sha256(Path(path).read_bytes()).hexdigest()
            for path in sorted(paths)}


class Trace:
    def __init__(self, run_id, case_id, stream=None):
        self.run_id, self.case_id, self.stream = run_id, case_id, stream
        self.events = []

    def __call__(self, tool, arguments, result):
        event = {"run_id": self.run_id, "case_id": self.case_id, "step": len(self.events) + 1,
                 "tool": tool, "arguments": arguments, "result": result}
        self.events.append(event)
        if self.stream:
            self.stream.write(json.dumps(event, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n")
        return result
