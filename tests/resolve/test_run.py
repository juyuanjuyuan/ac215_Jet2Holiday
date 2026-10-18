"""src/resolve CLI: the skeleton status mode compose runs (M2-01) and the resolve mode (M2-06.2). Offline, tiny inline parquet."""
import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import run  # noqa: E402


def _sample(tmp_path: Path) -> Path:
    d = tmp_path / "processed"
    d.mkdir()
    pq.write_table(pa.table({"cik": ["0000320193", "0001652044"]}), d / "filings.parquet")
    return d


def test_skeleton_mode_writes_status_and_says_not_implemented(tmp_path):
    out = tmp_path / "out"
    assert run.main(["--sample-dir", str(_sample(tmp_path)), "--out-dir", str(out)]) == 0
    status = json.loads((out / "stage_status.json").read_text())
    assert status["implemented"] is False
    assert status["tables"] == {"filings.parquet": 2}


def test_missing_sample_is_an_error(tmp_path, capsys):
    assert run.main(["--sample-dir", str(tmp_path / "nope"), "--out-dir", str(tmp_path / "out")]) == 2
    assert "make_sample.py" in capsys.readouterr().err


# ------------------------------------------------------------------------------------- resolve mode (M2-06.2)

from tests.resolve.test_rule import fin_fixture, rec  # noqa: E402


def _inputs(tmp_path: Path, recs: list[dict]) -> tuple[Path, Path]:
    proc = tmp_path / "proc"
    proc.mkdir()
    fin_fixture().to_parquet(proc / "fin_periods.parquet", index=False)
    pq.write_table(pa.table({"cik": ["0000000001"], "fye_month": [12]}), proc / "dim_company.parquet")
    (proc / "manifest.json").write_text(json.dumps({"run_id": "proc_test"}))
    src = tmp_path / "shard_1.records.jsonl"
    src.write_text("".join(json.dumps(r) + "\n" for r in recs))
    return src, proc


def _two_records() -> list[dict]:
    a = rec(low=1050, high=1150)
    b = {**rec(label="FY2021Q2", t0="2021-07-15", low=200, high=260), "proposition_id": "s2#1"}
    return [b, a]


def test_resolve_writes_parquet_and_summary_and_is_byte_identical(tmp_path):
    src, proc = _inputs(tmp_path, _two_records())
    outs = []
    for k in ("a", "b"):
        out = tmp_path / k
        assert run.main(["--propositions", str(src), "--processed-dir", str(proc), "--out-dir", str(out)]) == 0
        outs.append(out)
    import pandas as pd
    df = pd.read_parquet(outs[0] / "resolved_v0.parquet")
    assert list(df.proposition_id) == ["s1#1", "s2#1"]  # sorted
    assert list(df.verdict) == ["fulfilled", "indeterminate"] and df.processed_run.unique().tolist() == ["proc_test"]
    s = json.loads((outs[0] / "resolved_v0.summary.json").read_text())
    assert s["verdicts"] == {"fulfilled": 1, "indeterminate": 1}
    assert s["indeterminate_reasons"] == {"target_period_ended_before_t0": 1}
    assert (outs[0] / "resolved_v0.parquet").read_bytes() == (outs[1] / "resolved_v0.parquet").read_bytes()
    status = json.loads((outs[0] / "stage_status.json").read_text())
    assert status["implemented"] is True and status["verdicts"] == {"fulfilled": 1, "indeterminate": 1}


def test_processed_run_flag_names_a_folder_without_manifest(tmp_path):
    src, proc = _inputs(tmp_path, _two_records())
    (proc / "manifest.json").unlink()
    out = tmp_path / "o"
    assert run.main(["--propositions", str(src), "--processed-dir", str(proc), "--processed-run", "sample-5co-r2", "--out-dir", str(out)]) == 0
    import pandas as pd
    assert pd.read_parquet(out / "resolved_v0.parquet").processed_run.unique().tolist() == ["sample-5co-r2"]


def test_duplicate_proposition_ids_stop_the_run(tmp_path):
    src, proc = _inputs(tmp_path, [rec(low=1, high=2), rec(low=1, high=2)])
    with pytest.raises(SystemExit, match="more than once"):
        run.main(["--propositions", str(src), "--processed-dir", str(proc), "--out-dir", str(tmp_path / "o")])


def test_skeleton_mode_does_not_import_src_process(tmp_path):
    """The status mode needs neither pandas nor src/process."""
    import subprocess
    code = (
        "import sys\n"
        "class Block:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name == 'src.process' or name.startswith('src.process.'): raise ImportError('blocked ' + name)\n"
        "sys.meta_path.insert(0, Block())\n"
        "from src.resolve import run\n"
        f"sys.exit(run.main(['--sample-dir', {str(_sample(tmp_path))!r}, '--out-dir', {str(tmp_path / 'out')!r}]))\n"
    )
    r = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads((tmp_path / "out" / "stage_status.json").read_text())["implemented"] is False


def test_git_commit_falls_back_to_the_env_in_a_container(monkeypatch):
    def no_git(*a, **k):
        raise FileNotFoundError("git")
    monkeypatch.setattr(run.subprocess, "run", no_git)
    monkeypatch.setenv("GIT_COMMIT", "abc123")
    assert run.git_commit() == "abc123"
