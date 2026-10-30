"""Which audit run `process` reads, and how its tables and expectations are checked (ADR-0019 Decision 5). Offline: no GCS."""
import json

import pytest
import yaml

from src.process import auditrun, gcs
from src.process.common import sha256_bytes

TEMPLATE = {"version": 1, "filings_total": 10, "n_companies": 2, "f2_accessions": 7}


def _inv(names):
    return [{"name": n, "generation": i + 1, "sha256": f"s{i}", "size": 10 + i} for i, n in enumerate(names)]


def _make_run(runs, run_id, digest, tables=None, counts=None, exp=None, failed=()):
    d = runs / run_id
    d.mkdir(parents=True)
    tables = tables if tables is not None else {name: f"{name} content\n".encode() for name in auditrun.TABLES.values()}
    for name, b in tables.items():
        (d / name).write_bytes(b)
    outputs = {name: {"sha256": sha256_bytes(b)} for name, b in tables.items()}
    m = {"run_id": run_id, "inputs": {"raw": {auditrun.DIGEST_KEY: digest}}, "outputs": outputs,
         "counts": counts if counts is not None else {"filings_total": 12, "n_companies": 2}, "gates_failed": list(failed)}
    (d / "manifest.json").write_text(json.dumps(m))
    (d / "expectations.yaml").write_text(yaml.safe_dump(exp if exp is not None else {**TEMPLATE, "filings_total": 12}))
    return d


def test_digest_covers_only_the_edgar_prefixes_and_follows_the_raw_digest_formula():
    a = _inv(["raw/edgar/1/a.txt", "raw/edgar-index/filing-index/1/a-index.htm", "raw/edgar-xbrl/1/f.json"])
    b = a + _inv(["raw/crsp/1/x.csv", "raw/macro/y.csv"])
    assert auditrun.raw_edgar_digest(a) == auditrun.raw_edgar_digest(b)
    assert auditrun.raw_edgar_digest(a) != auditrun.raw_edgar_digest(a[:2])
    import hashlib
    h = hashlib.sha256()
    for r in sorted(a, key=lambda r: r["name"]):
        h.update(f"{r['name']}|{r['generation']}|{r['sha256']}|{r['size']}\n".encode())
    assert auditrun.raw_edgar_digest(list(reversed(a))) == h.hexdigest()


def test_select_the_matching_passed_run(tmp_path):
    _make_run(tmp_path, "audit_1", "d-old")
    _make_run(tmp_path, "audit_2", "d-new")
    _make_run(tmp_path, "audit_3", "d-new", failed=["some_gate"])  # a failed run is never used
    assert auditrun.select("d-new", runs=tmp_path).run_id == "audit_2"
    with pytest.raises(SystemExit, match="no passed audit run"):
        auditrun.select("d-other", runs=tmp_path)


def test_a_named_run_must_match_and_several_matches_need_a_name(tmp_path):
    _make_run(tmp_path, "audit_1", "d")
    _make_run(tmp_path, "audit_2", "d")
    with pytest.raises(SystemExit, match="several audit runs"):
        auditrun.select("d", runs=tmp_path)
    assert auditrun.select("d", named="audit_1", runs=tmp_path).run_id == "audit_1"
    _make_run(tmp_path, "audit_9", "other")
    with pytest.raises(SystemExit, match="run the audit stage on this raw state"):
        auditrun.select("d", named="audit_9", runs=tmp_path)
    with pytest.raises(SystemExit, match="not found"):
        auditrun.select("d", named="audit_x", runs=tmp_path)


def test_tables_are_checked_against_the_manifest_and_fetched_when_missing_or_different(tmp_path):
    _make_run(tmp_path, "audit_1", "d")
    run = auditrun.select("d", runs=tmp_path)
    good = (run.dir / "t0_acceptance.csv").read_bytes()
    (run.dir / "t0_acceptance.csv").write_bytes(b"tampered\n")
    (run.dir / "8k_exhibits.csv").unlink()
    fetched = []

    def fetch(r, name, dest):  # stands in for the read-only GCS download
        fetched.append(name)
        dest.write_bytes(good if name == "t0_acceptance.csv" else b"8k_exhibits.csv content\n")

    files = auditrun.resolve_tables(run, fetch=fetch)
    assert sorted(fetched) == ["8k_exhibits.csv", "t0_acceptance.csv"]
    assert set(files) == set(auditrun.TABLES) and files["t0_acceptance"].read_bytes() == good

    def bad_fetch(r, name, dest):
        dest.write_bytes(b"still wrong\n")

    (run.dir / "d1_outliers_perdoc.csv").write_bytes(b"x\n")
    with pytest.raises(SystemExit, match="the audit manifest says"):
        auditrun.resolve_tables(run, fetch=bad_fetch)


def test_expectations_take_measured_counts_from_the_audit_and_the_rest_from_the_template(tmp_path):
    tmpl = tmp_path / "expectations.yaml"
    tmpl.write_text(yaml.safe_dump(TEMPLATE))
    runs = tmp_path / "runs"
    _make_run(runs, "audit_ok", "d1")
    exp, ev = auditrun.expectations(auditrun.select("d1", runs=runs), template=tmpl)
    assert exp["filings_total"] == 12 and exp["f2_accessions"] == 7
    assert ev["changed_from_template"] == {"filings_total": [10, 12]}
    # an unmeasured key that differs from the template
    _make_run(runs, "audit_bad1", "d2", exp={**TEMPLATE, "filings_total": 12, "f2_accessions": 6})
    with pytest.raises(SystemExit, match="f2_accessions"):
        auditrun.expectations(auditrun.select("d2", runs=runs), template=tmpl)
    # a measured key that differs from the audit's own count
    _make_run(runs, "audit_bad2", "d3", exp={**TEMPLATE, "filings_total": 11})
    with pytest.raises(SystemExit, match="filings_total"):
        auditrun.expectations(auditrun.select("d3", runs=runs), template=tmpl)
    # a missing key
    _make_run(runs, "audit_bad3", "d4", exp={k: v for k, v in TEMPLATE.items() if k != "f2_accessions"} | {"filings_total": 12})
    with pytest.raises(SystemExit, match="keys differ"):
        auditrun.expectations(auditrun.select("d4", runs=runs), template=tmpl)


def test_download_budget_counts_only_objects_not_yet_cached(tmp_path, monkeypatch):
    monkeypatch.setattr(gcs, "CACHE", tmp_path)
    (tmp_path / "raw").mkdir()
    (tmp_path / "raw" / "a").write_bytes(b"12345")      # cached, right size
    (tmp_path / "raw" / "b").write_bytes(b"12")         # cached, wrong size
    recs = [{"name": "raw/a", "size": 5}, {"name": "raw/b", "size": 4}, {"name": "raw/c", "size": 9}]
    assert [r["name"] for r in gcs.pending(recs)] == ["raw/b", "raw/c"]
    assert gcs.READ_BUDGET_BYTES == 80 * 10**9
