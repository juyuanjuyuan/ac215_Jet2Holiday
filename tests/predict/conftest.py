"""Offline fixtures for src/predict: a tiny resolver-v0-shaped parquet written in a temp dir (no GCS, no gitignored inputs)."""
import datetime as dt
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

D = dt.date


def row(pid, cik, acc, t0, label, verdict, realized=None, resolved=None, quantity="level", op="between",
        lo=100.0, hi=110.0, tol=0.0, reason=None, doc="8-K"):
    return {
        "processed_run": "fixture-r1", "rule_version": "resolve_v0", "proposition_id": pid, "cik": cik, "accession": acc,
        "doc_type": doc, "t0_date": t0, "target_label": label, "op": op, "verdict": verdict, "reason": reason,
        "quantity": quantity, "guided_low": lo, "guided_high": hi, "tolerance": tol, "realized": realized,
        "resolved_at": resolved,
    }


SCHEMA = pa.schema([
    ("processed_run", pa.string()), ("rule_version", pa.string()), ("proposition_id", pa.string()), ("cik", pa.string()),
    ("accession", pa.string()), ("doc_type", pa.string()), ("t0_date", pa.date32()), ("target_label", pa.string()),
    ("op", pa.string()), ("verdict", pa.string()), ("reason", pa.string()), ("quantity", pa.string()),
    ("guided_low", pa.float64()), ("guided_high", pa.float64()), ("tolerance", pa.float64()), ("realized", pa.float64()),
    ("resolved_at", pa.date32()),
])


def write(rows, path: Path) -> Path:
    pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), path)
    return path


def base_rows():
    A, B = "0000000001", "0000000002"
    return [
        # company A, level claims across years (realized 5 % above the midpoint 105 -> surprise +0.05)
        row("a1", A, "A-16-1", D(2016, 2, 1), "FY2016", "fulfilled", 110.25, D(2017, 2, 1)),
        row("a2", A, "A-17-1", D(2017, 2, 1), "FY2017", "fulfilled", 110.25, D(2018, 2, 1)),
        row("a3", A, "A-18-1", D(2018, 3, 1), "FY2018", "not_fulfilled", 90.0, D(2019, 2, 1)),
        row("a4", A, "A-19-1", D(2019, 3, 1), "FY2019", "fulfilled", 105.0, D(2020, 2, 1)),
        # the same guidance as a4 repeated in a later filing (reaffirmation) and once more in the same filing: one claim
        row("a4b", A, "A-19-2", D(2019, 6, 1), "FY2019", "fulfilled", 105.0, D(2020, 2, 1)),
        row("a4c", A, "A-19-1", D(2019, 3, 1), "FY2019", "fulfilled", 105.0, D(2020, 2, 1)),
        # company B, growth claims
        row("b1", B, "B-17-1", D(2017, 5, 1), "FY2017", "fulfilled", 7.0, D(2018, 2, 1), quantity="yoy_pct", lo=4.0, hi=6.0),
        row("b2", B, "B-18-1", D(2018, 5, 1), "FY2018", "fulfilled", 6.0, D(2019, 2, 1), quantity="yoy_pct", lo=4.0, hi=6.0),
        row("b3", B, "B-20-1", D(2020, 5, 1), "FY2020", "fulfilled", 5.5, D(2021, 2, 1), quantity="yoy_pct", lo=3.0, hi=5.0),
        # indeterminate row: counted, not a claim
        row("x1", B, "B-20-1", D(2020, 5, 1), "FY2020", "indeterminate", reason="non_gaap_basis"),
        # development row purged: its outcome became public after the held-out boundary
        row("p1", B, "B-24-1", D(2024, 11, 1), "FY2025", "fulfilled", 5.0, D(2026, 2, 1), quantity="yoy_pct", lo=3.0, hi=5.0),
        # held-out rows: must never be read (sentinel values)
        row("t1", "9999999999", "T-25-1", D(2025, 3, 1), "FY2025", "not_fulfilled", -1e9, D(2026, 2, 1)),
        row("t2", A, "A-25-1", D(2025, 1, 1), "FY2025", "fulfilled", 1e12, D(2025, 6, 1)),
    ]


@pytest.fixture
def resolved(tmp_path):
    return write(base_rows(), tmp_path / "resolved_v0.parquet")
