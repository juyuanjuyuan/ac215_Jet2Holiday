"""Pass/fail gates. Every QC item and every in-stage assertion is recorded here with expected vs actual, so that a
failure is visible in qc/gates.json and stops the pipeline instead of being absorbed.

ADR-0017 D2: a gate item may name the companies its failures belong to (`held`: {cik: what failed}). A failed gate whose failures all
belong to named companies is *contained*: those companies are held (never published: stage D removes them) and the run goes on. Any
other failure stops the run, and so do holds of more than `max_held_share` of the run's companies (config/holds.yaml).
"""
from __future__ import annotations

import json
from pathlib import Path

import yaml

HOLDS_CONFIG = Path(__file__).parent / "config" / "holds.yaml"


class GateFailure(SystemExit):
    pass


def by_cik(items) -> dict[str, str] | None:
    """{cik: what failed} from failing items given as (cik, what); None when an item belongs to no company (the gate cannot be contained)."""
    out: dict[str, list[str]] = {}
    for cik, what in items:
        if not cik:
            return None
        out.setdefault(cik, []).append(str(what))
    return {c: "; ".join(v[:5]) + (f" (+{len(v) - 5} more)" if len(v) > 5 else "") for c, v in out.items()}


def max_held_share() -> float:
    return float(yaml.safe_load(HOLDS_CONFIG.read_text())["max_held_share"])


class Gates:
    def __init__(self, path: Path | None = None):
        self.path = path
        self.items: list[dict] = []
        if path and path.exists():
            self.items = json.loads(path.read_text())

    def record(self, gate: str, ok: bool, expected, actual, detail: str = "", kind: str = "gate", held: dict[str, str] | None = None) -> bool:
        """`held`: when the gate fails, the companies every failure belongs to (by_cik); None or {} leaves the failure uncontained."""
        self.items = [i for i in self.items if i["gate"] != gate]  # a rerun of a stage replaces its own entries
        item = {"gate": gate, "ok": bool(ok), "expected": expected, "actual": actual, "detail": detail, "kind": kind}
        if not ok and held:
            item["held"] = {c: held[c] for c in sorted(held)}
        self.items.append(item)
        self.save()
        return bool(ok)

    def save(self) -> None:
        if self.path:
            self.path.write_text(json.dumps(sorted(self.items, key=lambda i: i["gate"]), indent=1, default=str))

    def failed(self) -> list[dict]:
        """Failures that stop the run: every failed gate that is not contained."""
        return [i for i in self.items if not i["ok"] and i["kind"] == "gate" and not i.get("held")]

    def held(self) -> dict[str, list[str]]:
        """{cik: [gates]} of every contained failure."""
        out: dict[str, list[str]] = {}
        for i in sorted(self.items, key=lambda i: i["gate"]):
            if not i["ok"] and i["kind"] == "gate":
                for cik in i.get("held", {}):
                    out.setdefault(cik, []).append(i["gate"])
        return dict(sorted(out.items()))

    def raise_if_failed(self, prefix: str = "", n_companies: int | None = None) -> None:
        bad = [i for i in self.failed() if i["gate"].startswith(prefix)]
        if bad:
            msg = "\n".join(f"  GATE FAILED {i['gate']}: expected {i['expected']!r}, got {i['actual']!r}. {i['detail']}" for i in bad)
            raise GateFailure(f"STOP: {len(bad)} gate(s) failed; nothing was relaxed or worked around.\n{msg}")
        held = self.held()
        if n_companies and len(held) > max_held_share() * n_companies:
            raise GateFailure(f"STOP: {len(held)} of {n_companies} companies held (more than {max_held_share():.0%}, config/holds.yaml): "
                              "that many companies failing points at code, not at their data (ADR-0017 D2). Held: "
                              + "; ".join(f"{c} {g}" for c, g in list(held.items())[:20]))
