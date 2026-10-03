"""Pass/fail gates. Every QC item and every in-stage assertion is recorded here with expected vs actual, so that a
failure is visible in qc/gates.json and stops the pipeline instead of being absorbed."""
from __future__ import annotations

import json
from pathlib import Path


class GateFailure(SystemExit):
    pass


class Gates:
    def __init__(self, path: Path | None = None):
        self.path = path
        self.items: list[dict] = []
        if path and path.exists():
            self.items = json.loads(path.read_text())

    def record(self, gate: str, ok: bool, expected, actual, detail: str = "", kind: str = "gate") -> bool:
        self.items = [i for i in self.items if i["gate"] != gate]  # a rerun of a stage replaces its own entries
        self.items.append({"gate": gate, "ok": bool(ok), "expected": expected, "actual": actual, "detail": detail, "kind": kind})
        self.save()
        return bool(ok)

    def save(self) -> None:
        if self.path:
            self.path.write_text(json.dumps(sorted(self.items, key=lambda i: i["gate"]), indent=1, default=str))

    def failed(self) -> list[dict]:
        return [i for i in self.items if not i["ok"] and i["kind"] == "gate"]

    def raise_if_failed(self, prefix: str = "") -> None:
        bad = [i for i in self.failed() if i["gate"].startswith(prefix)]
        if bad:
            msg = "\n".join(f"  GATE FAILED {i['gate']}: expected {i['expected']!r}, got {i['actual']!r}. {i['detail']}" for i in bad)
            raise GateFailure(f"STOP: {len(bad)} gate(s) failed; nothing was relaxed or worked around.\n{msg}")
