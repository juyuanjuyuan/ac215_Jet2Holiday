"""scripts/make_sample.py (M2-01.4): company selection, CIK filtering, size guard, determinism. Offline, tiny inline parquet; the real r2 is not needed."""
import importlib.util
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("make_sample", REPO / "scripts" / "make_sample.py")
make_sample = importlib.util.module_from_spec(spec)
spec.loader.exec_module(make_sample)

UNIVERSE = (
    "rank,ticker_2015,cik,included\n"
    "3,MSFT,0000789019,true\n1,AAPL,0000320193,true\n2,XXXX,0000000002,false\n4,AMZN,0001018724,true\n"
)


def _run(tmp_path: Path) -> Path:
    run = tmp_path / "proc_x"
    run.mkdir()
    (run / "manifest.json").write_text(json.dumps({"run_id": "proc_x"}))
    ciks = ["0000320193", "0000789019", "0001018724", "0000999999"]
    for name in make_sample.TABLES:
        pq.write_table(pa.table({"cik": ciks, "v": [1, 2, 3, 4], "form": ["8-K", "10-K", "10-Q", "8-K"]}), run / f"{name}.parquet")
    return run


def test_first_companies_by_rank_skips_excluded(tmp_path):
    u = tmp_path / "u.csv"
    u.write_text(UNIVERSE)
    got = make_sample.first_companies(u, 2)
    assert [c["ticker"] for c in got] == ["AAPL", "MSFT"]  # rank 2 is excluded, rank 3 follows rank 1


def test_filters_by_cik_and_is_deterministic(tmp_path):
    u = tmp_path / "u.csv"
    u.write_text(UNIVERSE)
    run = _run(tmp_path)
    a = make_sample.build(run, u, tmp_path / "a", n=2, max_mb=1)
    b = make_sample.build(run, u, tmp_path / "b", n=2, max_mb=1)
    assert a["tables"]["filings"]["rows"] == 2  # 0000999999 is dropped
    assert pq.read_table(tmp_path / "a" / "processed" / "filings.parquet")["cik"].to_pylist() == ["0000320193", "0000789019"]
    assert a["tables"] == b["tables"]  # same bytes, same hashes
    assert a["filings_by_form"] == {"10-K": 1, "8-K": 1}


def test_size_guard_keeps_nothing(tmp_path):
    u = tmp_path / "u.csv"
    u.write_text(UNIVERSE)
    with pytest.raises(SystemExit, match="exceeds"):
        make_sample.build(_run(tmp_path), u, tmp_path / "o", n=2, max_mb=0.000001)
    assert not list((tmp_path / "o" / "processed").glob("*.parquet"))


def test_missing_cik_column_is_refused(tmp_path):
    u = tmp_path / "u.csv"
    u.write_text(UNIVERSE)
    run = _run(tmp_path)
    pq.write_table(pa.table({"v": [1]}), run / "sentences.parquet")
    with pytest.raises(SystemExit, match="no 'cik' column"):
        make_sample.build(run, u, tmp_path / "o", n=2, max_mb=1)
