"""Shared fixture for the /v1 tests of src/api (M3-05): a SYNTHETIC served data set, test-only, never used for the demo.

Company names, accessions and numbers are invented. Company A has 24 quarterly revenue claims issued 2018-2023 (3 not fulfilled), one
development claim whose outcome was reported in 2025 (purged from the base rate), a resolved held-out claim (2025), an open claim (2026),
an unscorable claim, one gross-margin claim and one full-year claim. Company B has 10 quarterly revenue claims (2 not fulfilled) and one
full-year claim (not fulfilled). Company C has no claims.
"""
import datetime as dt
import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.api import tables  # noqa: E402
from src.api.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def _no_repo_selection(tmp_path, monkeypatch):
    """Bundles built in tests never read M4-03's committed estimates (docs/evidence/ms4/m4-03_selection/), so the tests do not change
    when M4-03 publishes or reruns; tests of that input pass their own directory."""
    monkeypatch.setattr(tables, "SELECTION_DIR", tmp_path / "no_m4_03_selection")

CIK_A, CIK_B, CIK_C = "0000000011", "0000000012", "0000000013"
DV1 = "DATA_VERSION container=api profile=test-v1"
A_NOT_FULFILLED, B_NOT_FULFILLED = {5, 13, 21}, {2, 7}


def _quarter(d: dt.date) -> str:
    return f"FY{d.year}Q{(d.month - 1) // 3 + 1}"


def claim_specs() -> list[dict]:
    """The served claims as plain dicts; tests compute expected numbers from these."""
    specs = []
    for i in range(24):
        t0 = dt.date(2018, 1, 20) + dt.timedelta(days=91 * i)
        specs.append({"pid": f"a{i:02d}", "cik": CIK_A, "t0": t0, "resolved": t0 + dt.timedelta(days=100), "target": _quarter(t0),
                      "verdict": "not_fulfilled" if i in A_NOT_FULFILLED else "fulfilled"})
    for i in range(10):
        t0 = dt.date(2019, 3, 1) + dt.timedelta(days=91 * i)
        specs.append({"pid": f"b{i:02d}", "cik": CIK_B, "t0": t0, "resolved": t0 + dt.timedelta(days=100), "target": _quarter(t0),
                      "verdict": "not_fulfilled" if i in B_NOT_FULFILLED else "fulfilled"})
    specs += [
        {"pid": "a_purge", "cik": CIK_A, "t0": dt.date(2024, 11, 1), "resolved": dt.date(2025, 2, 1), "target": "FY2024Q4", "verdict": "fulfilled"},
        {"pid": "a_heldout", "cik": CIK_A, "t0": dt.date(2025, 4, 20), "resolved": dt.date(2025, 7, 30), "target": "FY2025Q2", "verdict": "fulfilled"},
        {"pid": "a_open", "cik": CIK_A, "t0": dt.date(2026, 7, 30), "resolved": None, "target": "FY2026Q4", "verdict": "indeterminate",
         "reason": "not_yet_reported"},
        {"pid": "a_unscorable", "cik": CIK_A, "t0": dt.date(2023, 5, 1), "resolved": None, "target": "FY2023Q2", "verdict": "indeterminate",
         "reason": "non_gaap_basis", "unscorable": "non_gaap_basis"},
        {"pid": "a_gm", "cik": CIK_A, "t0": dt.date(2022, 1, 1), "resolved": dt.date(2022, 5, 1), "target": "FY2022Q1", "verdict": "fulfilled",
         "family": "gross_margin"},
        {"pid": "a_year", "cik": CIK_A, "t0": dt.date(2021, 2, 1), "resolved": dt.date(2022, 2, 1), "target": "FY2021", "verdict": "fulfilled"},
        {"pid": "b_year", "cik": CIK_B, "t0": dt.date(2020, 2, 1), "resolved": dt.date(2021, 2, 1), "target": "FY2020", "verdict": "not_fulfilled"},
    ]
    return specs


def _write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), path)


def _resolver_row(s: dict) -> dict:
    scored = s["verdict"] in ("fulfilled", "not_fulfilled")
    return {"processed_run": "proc_test", "rule_version": "resolve_v0", "proposition_id": s["pid"], "cik": s["cik"],
            "accession": f"{s['cik']}-{s['t0'].year % 100:02d}-{s['pid']}", "t0_date": s["t0"], "comparison_type": "level", "unit": "usd",
            "op": "between", "conditionality": "unconditional", "verdict": s["verdict"], "reason": s.get("reason"), "quantity": "level" if scored else None,
            "guided_low": 10e9, "guided_high": 11e9, "realized": 10.5e9 if s["verdict"] == "fulfilled" else 9e9 if scored else None,
            "base_revenue": None, "fact_accession": f"{s['cik']}-fact-{s['pid']}" if scored else None, "resolved_at": s["resolved"]}


def _record(s: dict) -> dict:
    return {"proposition_id": s["pid"], "cik": s["cik"],
            "source": {"accession": f"{s['cik']}-{s['t0'].year % 100:02d}-{s['pid']}", "sent_id": f"s_{s['pid']}", "t0_date": str(s["t0"])},
            "raw_span": f"SECRET SENTENCE {s['pid']}: we expect revenue of $10 billion to $11 billion.",
            "metric": {"family": s.get("family", "revenue"), "concept": "revenue", "basis": "GAAP"},
            "target_period": {"label": s["target"], "kind": "explicit"}, "comparison": {"type": "level", "base_period": None},
            "magnitude": {"op": "between", "value": None, "low": 10e9, "high": 11e9, "unit": "usd"},
            "conditionality": "unconditional", "unscorable_reason": s.get("unscorable")}


@pytest.fixture()
def v1_client(tmp_path, monkeypatch):
    specs = claim_specs()
    sample = tmp_path / "sample" / "processed"
    _write(sample / "dim_company.parquet", [
        {"cik": c, "ticker_2015": t, "name_universe": f"Company {t}", "name_sec_now": None, "fye_month": 12, "n_10k": 1, "n_10q": 3, "n_8k": 4}
        for c, t in ((CIK_A, "AAA"), (CIK_B, "BBB"), (CIK_C, "CCC"))])
    _write(sample / "filings.parquet", [{"accession": f"{s['cik']}-{s['t0'].year % 100:02d}-{s['pid']}", "cik": s["cik"], "form": "8-K",
                                         "filing_date": s["t0"], "t0_date": s["t0"]} for s in specs])
    _write(sample / "sentences.parquet", [{"sent_id": "s_a00", "text": "SECRET SENTENCE a00 from the sentences table."}])
    (tmp_path / "sample" / "SAMPLE.json").write_text('{"source_run_id": "proc_test"}')
    resolved = tmp_path / "out" / "resolve" / "resolved_v0.parquet"
    _write(resolved, [_resolver_row(s) for s in specs])
    records = tmp_path / "records.jsonl"
    records.write_text("\n".join(json.dumps(_record(s)) for s in specs))
    monkeypatch.setenv("SAMPLE_DIR", str(sample))
    monkeypatch.setenv("RESOLVED_PATH", str(resolved))
    monkeypatch.setenv("EXTRACTIONS_PATH", str(records))
    monkeypatch.setenv("PREDICTIONS_PATH", str(tmp_path / "out" / "predict" / "baselines_dev.parquet"))   # absent on purpose
    monkeypatch.setenv("STAGE_STATUS_DIR", str(tmp_path / "out"))
    monkeypatch.setenv("DATA_VERSION_API", DV1)
    monkeypatch.delenv("MODEL_VERSION", raising=False)
    return TestClient(app)
