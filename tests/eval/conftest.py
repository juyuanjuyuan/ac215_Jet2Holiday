"""Offline fixtures for src/eval: a synthetic label store, a temporary git repository holding a frozen protocol, a local ledger and a
temporary access log. No GCS, no network, no gitignored input; the repository's real access log is never written."""
import datetime as dt
import subprocess
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

D = dt.date

LABEL_SCHEMA = pa.schema([
    ("proposition_id", pa.string()), ("cik", pa.string()), ("accession", pa.string()), ("metric_family", pa.string()),
    ("quantity", pa.string()), ("target_label", pa.string()), ("company_group", pa.string()), ("inclusion_prob", pa.float64()),
    ("t0_date", pa.date32()), ("resolved_at", pa.date32()), ("reason", pa.string()), ("verdict", pa.string()),
    ("realized", pa.float64()),
])


def lrow(pid, t0, resolved=None, reason=None, verdict="fulfilled", quantity="level", family="revenue", group="original_50", prob=1.0):
    return {"proposition_id": pid, "cik": "c" + pid[-1], "accession": "acc-" + pid, "metric_family": family, "quantity": quantity,
            "target_label": "FY2025", "company_group": group, "inclusion_prob": prob, "t0_date": t0, "resolved_at": resolved,
            "reason": reason, "verdict": verdict, "realized": 1e12}            # sentinel realized value: never in a manifest


ROWS = [
    lrow("dev1", D(2023, 2, 1), D(2024, 2, 1)),                                              # development
    lrow("pur1", D(2024, 6, 1), D(2025, 2, 1)),                                              # purged
    lrow("live1", D(2025, 9, 1), reason="not_yet_reported", verdict="indeterminate"),        # live: not held-out
    lrow("h1", D(2025, 2, 1), D(2025, 8, 1)),                                                # scored
    lrow("h2", D(2025, 3, 1), D(2025, 9, 1), verdict="not_fulfilled", quantity="yoy_pct", group="d25_added", prob=0.2),  # scored
    lrow("h3", D(2025, 4, 1), D(2025, 10, 1), verdict="withdrawn"),                          # scored (withdrawn has no reason)
    lrow("h4", D(2025, 5, 1), reason="no_fact", verdict="indeterminate"),                    # indeterminate
    lrow("h5", D(2025, 6, 1), D(2026, 3, 1)),                                                # after the cut-off: prospective set
    lrow("h6", D(2025, 7, 1), D(2025, 11, 1), quantity="gm_level_pct", family="gross_margin"),  # out of scope
]


@pytest.fixture
def labels(tmp_path) -> Path:
    p = tmp_path / "labels.parquet"
    pq.write_table(pa.Table.from_pylist(ROWS, schema=LABEL_SCHEMA), p)
    return p


def git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],
                       capture_output=True, text=True, check=True)
    return r.stdout.strip()


class Repo:
    """A temporary repository with frozen code (`src/eval/x.py`) and a protocol committed on top of it."""

    def __init__(self, root: Path, labels_sha: str):
        self.root = root
        self.yaml = root / "src" / "eval" / "config" / "p.yaml"
        self.doc = root / "docs" / "protocol.md"
        self.labels_sha = labels_sha

    def protocol(self, **over) -> dict:
        P = {"protocol_id": "test_v1", "status": "frozen", "frozen_at": "2026-11-23", "doc": "docs/protocol.md",
             "code": {"commit": self.code_commit, "paths": ["src/eval"]},
             "labels": {"label_run_id": "labels_fixture_r1", "sha256": self.labels_sha},
             "outcome_cutoff": D(2026, 1, 1), "claims": {"metric_family": "revenue", "quantities": ["level", "yoy_pct"]},
             "ledger": "ledger/", "candidates": {"m": {"kind": "manifest", "role": "test manifest"},
                                                 "c1": {"kind": "fake", "artifacts": {"model.txt": None}}},
             "reruns": {}}
        P.update(over)
        return P

    def write(self, P: dict, commit: bool = True) -> None:
        self.yaml.write_text(yaml.safe_dump(P, sort_keys=False))
        if commit:
            git(self.root, "add", "-A")
            git(self.root, "commit", "-q", "-m", "protocol")


@pytest.fixture
def repo(tmp_path, labels) -> Repo:
    import hashlib
    root = (tmp_path / "repo").resolve()
    (root / "src" / "eval" / "config").mkdir(parents=True)
    (root / "docs").mkdir()
    git(root, "init", "-q")
    (root / "src" / "eval" / "x.py").write_text("FROZEN = 1\n")
    (root / "docs" / "protocol.md").write_text("# protocol\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "frozen code")
    r = Repo(root, hashlib.sha256(labels.read_bytes()).hexdigest())
    r.code_commit = git(root, "rev-parse", "HEAD")
    return r


@pytest.fixture
def artifacts(tmp_path) -> Path:
    d = tmp_path / "cand"
    d.mkdir()
    (d / "model.txt").write_text("a frozen model\n")
    return d
