"""Tests for data_versions.yaml, scripts/data_version_line.py and scripts/raw_digest.py (M2-02). Offline: no GCS, no gitignored input
except the one data-level check at the end, which skips when the local processed run is absent."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


dv = _load("data_version_line")
rd = _load("raw_digest")
DATA = dv.load()
AUDIT_FILES = ["c2_published_at_classification.csv", "audit_report.md", "8k_exhibits.csv", "d1_outliers_perdoc.csv",
               "f2_sweep_results.csv", "companyfacts_per_filing.csv"]


def test_repo_file_is_valid():
    assert dv.check(DATA) == []


def test_every_container_has_a_line_in_each_of_its_profiles():
    for name, c in DATA["containers"].items():
        for prof in dv.PROFILES:
            s = dv.line(DATA, name, prof)
            if prof in c["profiles"]:
                assert s.startswith(f"DATA_VERSION container={name} profile={prof} reads=")
                assert "'" not in s and "\n" not in s  # safe inside the single quotes of --env
            else:
                assert s is None


def test_process_runs_only_in_full_and_a_new_run_reads_the_current_raw():
    assert dv.line(DATA, "process", "sample") is None
    s = dv.line(DATA, "process", "full")
    assert "raw_edgar:edgar-v0.5@d8a63aa7a3d1" in s
    assert "audit:audit_20261123_r1@7643dc8bb3b0" in s
    assert "processed:proc_20261123_r1@d0c0f030e2d7" in s


def test_processed_r2_still_names_the_raw_it_was_built_from():
    """Raw objects are only ever added, so the raw state r2 read stays recorded as its own layer (2026-10-10: 3 filings were added;
    2026-10-27: 61 8-Ks from the edgar-v0.4 release scan, ADR-0018; 2026-10-29: 1,980 filing-index pages, edgar-v0.5, ADR-0019;
    2026-10-30: 31,647 objects of the ingest of the 350 companies, ADR-0020; 2026-11-23: 1,066 objects of the first incremental
    ingest, M5-04). Since 2026-10-30 r2 is its own layer next to the
    current processed run, which reads the current raw state (proc_20261030_r2 until 2026-11-04, then proc_20261104_r1)."""
    L = DATA["layers"]
    assert L["processed_20261002_r2"]["reads"][0] == "raw_edgar_r2"
    assert L["processed"]["reads"][0] == "raw_edgar" and L["processed"]["id"] != L["processed_20261002_r2"]["id"]
    assert dv.token("raw_edgar_r2", L["raw_edgar_r2"]) == "raw_edgar_r2:edgar-v0.3@bc87d4c2d6a7"
    assert L["raw_edgar_r2"]["status"] == "superseded" and L["raw_edgar"]["status"] == "current"
    assert L["raw_edgar"]["objects"] == L["raw_edgar_r2"]["objects"] + 3 + 61 + 1980 + 31647 + 1066
    assert L["raw_edgar"]["hash"] != L["raw_edgar_r2"]["hash"]


def test_token_forms():
    assert dv.token("processed", {"id": "r2", "status": "current", "hash": "a" * 64}) == "processed:r2@" + "a" * 12
    assert dv.token("extractions", {"id": "ext_1", "status": "local-only", "hash": None}) == "extractions:ext_1(local-only)"
    assert dv.token("sample", {"id": "none", "status": "not-built", "hash": None}) == "sample:not-built"


def test_env_names():
    assert dv.env_name("ingest-edgar") == "DATA_VERSION_INGEST_EDGAR"


def test_main_outputs(capsys):
    assert dv.main(["--env", "--profile", "full"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert len(out) == sum("full" in c["profiles"] for c in DATA["containers"].values())
    assert all(line.startswith("DATA_VERSION_") and "='DATA_VERSION container=" in line for line in out)
    assert dv.main(["process", "--profile", "sample"]) == 2
    assert dv.main(["nope"]) == 2
    assert dv.main(["--check"]) == 0


@pytest.mark.parametrize("mutate, expect", [
    (lambda d: d["containers"]["extract"]["profiles"]["full"]["reads"].append("nope"), "unknown layer 'nope'"),
    (lambda d: d["layers"]["processed"].update(hash="ABC"), "hash is not"),
    (lambda d: d["layers"]["processed"].update(hash=None), "needs a hash"),
    (lambda d: d["layers"]["sample"].update(status="done"), "status 'done'"),
    (lambda d: d["layers"]["pilot"].pop("location"), "missing ['location']"),
    (lambda d: d["containers"]["api"]["profiles"].update(dev={"reads": [], "writes": []}), "unknown profile 'dev'"),
    (lambda d: d["containers"]["api"]["profiles"]["full"].pop("writes"), "missing writes"),
    (lambda d: d["layers"]["processed"]["reads"].append("ghost"), "reads unknown layer 'ghost'"),
    (lambda d: d.update(schema=2), "schema must be 1"),
])
def test_check_catches(mutate, expect):
    d = copy.deepcopy(DATA)
    mutate(d)
    errs = dv.check(d)
    assert any(expect in e for e in errs), errs


def test_tree_sha256_formula_and_order(tmp_path):
    (tmp_path / "b").mkdir()
    (tmp_path / "a.txt").write_bytes(b"one")
    (tmp_path / "b" / "c.parquet").write_bytes(b"two")
    h, n = dv.tree_sha256([tmp_path / "b", tmp_path / "a.txt"], root=tmp_path)
    want = hashlib.sha256()
    for rel, data in (("a.txt", b"one"), ("b/c.parquet", b"two")):
        want.update(f"{rel}\t{hashlib.sha256(data).hexdigest()}\n".encode())
    assert (h, n) == (want.hexdigest(), 2)
    assert dv.tree_sha256([tmp_path], root=tmp_path) == (h, n)


def test_git_tracked_layer_hashes_match_the_files():
    """universe and audit_inputs are in git, so their recorded hashes are checked here; a change to those files must bump the yaml."""
    u = DATA["layers"]["universe"]
    assert dv.tree_sha256([Path(p) for p in u["files_sha256"]]) == (u["hash"], len(u["files_sha256"]))
    for p, sha in u["files_sha256"].items():
        assert hashlib.sha256((REPO / p).read_bytes()).hexdigest() == sha
    audit = [Path("ingest_outputs/audit") / f for f in AUDIT_FILES]
    assert dv.tree_sha256(audit)[0] == DATA["layers"]["audit_inputs"]["hash"]


def test_audit_file_list_matches_process():
    src = (REPO / "src" / "process" / "common.py").read_text()
    assert all(f'"{f}"' in src for f in AUDIT_FILES)


def test_raw_digest_matches_the_process_manifest_formula():
    recs = [{"name": "raw/b", "generation": 2, "sha256": "bb", "size": 20, "fetcher": "edgar-v0.3"},
            {"name": "raw/a", "generation": 1, "sha256": "aa", "size": 10, "fetcher": "edgar-v0.3"},
            {"name": "raw/c", "generation": 3, "sha256": "", "size": 5, "fetcher": None}]
    out = rd.digest(recs)
    want = hashlib.sha256(b"raw/a|1|aa|10\nraw/b|2|bb|20\nraw/c|3||5\n").hexdigest()
    assert out["digest_sha256_of_name_generation_sha256_size"] == want
    assert out["objects"] == 3 and out["bytes"] == 35
    assert out["generation_min"] == 1 and out["generation_max"] == 3
    assert out["fetchers"] == {"?": 1, "edgar-v0.3": 2}
    assert out["objects_without_sha256"] == ["raw/c"]
    assert rd.digest(list(reversed(recs))) == out


def test_local_processed_manifest_matches_when_present():
    """Data-level: skips on a machine without a local copy of the current processed run."""
    run = DATA["layers"]["processed"]["id"]
    candidates = [REPO / "ingest_outputs" / d / run / "manifest.json" for d in ("processed_local", "extract_cache")]
    found = [p for p in candidates if p.exists()]
    if not found:
        pytest.skip(f"no local copy of {run}/manifest.json")
    for p in found:
        assert hashlib.sha256(p.read_bytes()).hexdigest() == DATA["layers"]["processed"]["hash"]
        m = json.loads(p.read_text())
        assert m["run_id"] == run
        raw = DATA["layers"][DATA["layers"]["processed"]["reads"][0]]  # the raw state the run was built from, not the current raw
        inp = m["inputs"]
        if "raw_edgar_digest" in inp:  # process-0.2.0 on: `inputs` covers all of raw/, the raw/edgar* digest is recorded on its own
            assert inp["raw_edgar_digest"]["digest_sha256_of_name_generation_sha256_size"] == raw["hash"]
        else:
            assert inp["digest_sha256_of_name_generation_sha256_size"] == raw["hash"]
            assert inp["objects"] == raw["objects"]


def test_pipeline_table_agrees_with_the_yaml():
    """Every hashed token a container prints must appear in docs/pipeline.md, and the table has a row per container."""
    doc = (REPO / "docs" / "pipeline.md").read_text()
    for name, c in DATA["containers"].items():
        assert f"| `{name}` |" in doc, name
        for prof in c["profiles"]:
            for part in dv.line(DATA, name, prof).split():
                if part.startswith(("reads=", "writes=")):
                    for tok in part.split("=", 1)[1].split(","):
                        if "@" in tok:
                            assert f"`{tok}`" in doc, (name, prof, tok)
