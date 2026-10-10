"""Skeleton checks for src/resolve (M2-01): it reports honestly that nothing is resolved. Offline, tiny inline parquet."""
import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import run  # noqa: E402


def _sample(tmp_path: Path) -> Path:
    d = tmp_path / "processed"
    d.mkdir()
    pq.write_table(pa.table({"cik": ["0000320193", "0001652044"]}), d / "filings.parquet")
    return d


def test_writes_status_and_says_not_implemented(tmp_path):
    out = tmp_path / "out"
    assert run.main(["--sample-dir", str(_sample(tmp_path)), "--out-dir", str(out)]) == 0
    status = json.loads((out / "stage_status.json").read_text())
    assert status["implemented"] is False
    assert status["tables"] == {"filings.parquet": 2}


def test_missing_sample_is_an_error(tmp_path, capsys):
    assert run.main(["--sample-dir", str(tmp_path / "nope"), "--out-dir", str(tmp_path / "out")]) == 2
    assert "make_sample.py" in capsys.readouterr().err
