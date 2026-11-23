"""Data-level checks against a finished run in ingest_outputs/processed_local/<run>/ (skipped when none exists).

Select the run with PROCESS_RUN_ID=<id>; default is the newest run that has a manifest.json.
These repeat the most important QC gates independently of qc_checks.py so that a bug in a check cannot hide a bug in the data.
"""
import datetime as dt
import json
import os
import random

import pandas as pd
import pyarrow.parquet as pq
import pytest

from src.process import upload, xbrl
from src.process.common import LOCAL_ROOT


def _run_dir():
    rid = os.environ.get("PROCESS_RUN_ID")
    if rid:
        p = LOCAL_ROOT / rid
        return p if (p / "manifest.json").exists() else None
    cands = sorted(LOCAL_ROOT.glob("*/manifest.json"), key=lambda p: p.stat().st_mtime) if LOCAL_ROOT.exists() else []
    return cands[-1].parent if cands else None


RUN = _run_dir()
pytestmark = pytest.mark.skipif(RUN is None, reason="no finished processed run found (run `python -m src.process.run --stage all --run-id <id>`)")


@pytest.fixture(scope="module")
def filings():
    return pd.read_parquet(RUN / "filings.parquet")


def _u_failed_on_the_old_seed_rule(g):
    """proc_20261030_r2 was uploaded before `upload` stopped writing seed_v0 for runs over other companies than the 50 (2026-10-30):
    its gate U failed on the seed object alone (`exists_DIFFERENT`). The current code records `not_written_other_companies` there,
    so that one failure of a run over other companies is accepted; the run's qc/gates.json is history and is not edited."""
    if g["gate"] != "U.upload_complete_and_consistent":
        return False
    a = g["actual"]
    return (not a["missing_after_upload"] and not a["size_mismatch"] and a["seed"]["status"] == "exists_DIFFERENT"
            and a["status"].get("exists_DIFFERENT") == 1
            and not upload.seed_applies(set(pd.read_parquet(RUN / "dim_company.parquet", columns=["cik"]).cik), upload._fifty()))


def test_all_recorded_gates_passed():
    """Every gate passed, or failed only for companies the run held (ADR-0017 D2), and those companies are not in the run."""
    gates = json.loads((RUN / "qc" / "gates.json").read_text())
    failed = [g["gate"] for g in gates if g["kind"] == "gate" and not g["ok"] and not g.get("held") and not _u_failed_on_the_old_seed_rule(g)]
    assert not failed, failed
    held = {c for g in gates if g["kind"] == "gate" and not g["ok"] for c in g.get("held", {})}
    for name in ("filings", "dim_company", "fin_periods", "filing_context"):
        assert not held & set(pd.read_parquet(RUN / f"{name}.parquet", columns=["cik"]).cik), name
    listed = pd.read_csv(RUN / "qc" / "held_companies.csv", dtype=str) if (RUN / "qc" / "held_companies.csv").exists() else None
    assert listed is None or set(listed.cik) == held


def _expected():
    """The counts the run was checked against: since ADR-0019 part 2 the audit run's expectations (in the manifest); before, r2's."""
    m = json.loads((RUN / "manifest.json").read_text())
    return m["parameters"].get("expectations") or {"filings_total": 4059, "filings_by_form": {"10-K": 498, "10-Q": 1470, "8-K": 2091}, "n_companies": 50}


def _is_part2_run():
    return "audit_run" in json.loads((RUN / "manifest.json").read_text())["parameters"]


def test_reconciliation(filings):
    """The run's filings equal the audit's counts; with holds (ADR-0017 D2), the filings plus the held filings in rejects.csv do.
    A held company's filing rejected at stage A keeps its own reason (proc_20261030_r2: the 4 `empty_text` 8-Ks of FMBI and FWRD,
    the filings their holds are about), so every reject of a company held by `process` counts as held."""
    exp = _expected()
    rej = pd.read_csv(RUN / "rejects.csv", dtype=str)
    listed = RUN / "qc" / "held_companies.csv"
    h = pd.read_csv(listed, dtype=str) if listed.exists() else pd.DataFrame(columns=["cik", "held_by"])
    of_held = rej.cik.isin(h[h.held_by.str.contains("process")].cik)
    held = rej[rej.reason.str.startswith("held_by_process:") | of_held]  # the audit's own holds are not in its counts
    assert (rej.reason.str.startswith("held_by_") | of_held).all()  # no other reject: header only when nothing is held
    assert len(filings) + len(held) == exp["filings_total"]
    if held.empty:
        assert filings.groupby("form").size().to_dict() == exp["filings_by_form"]
    assert filings.accession.is_unique and filings.cik.nunique() + held.cik.nunique() == exp["n_companies"]


def test_t0_fields(filings):
    assert filings.published_at_raw.str.endswith("Z").all()  # kept verbatim, including the mislabelled Z
    k8 = filings[filings.form == "8-K"]
    assert (k8.t0_date == k8.hdr_acceptance_date).all()
    # SEC dates late acceptances to the next business day, never earlier; and it accepted a few filings 1-5 days after their filing date
    # (PR #97, D3: CINF, PRFT, FFNW in proc_20261104_r1). t0 is the acceptance date, so it is later there, which is conservative.
    days = pd.Series([(t - d).days for t, d in zip(filings.t0_date, filings.filing_date)], index=filings.index)
    assert (days <= 5).all()
    if not _is_part2_run():  # runs before ADR-0019 part 2 used the per-CIK published_at rule
        assert set(filings.t0_rule) == {"utc", "et_labeled_z"}
        return
    # ADR-0019: the acceptance time per filing, from the SGML header (8-K) or the stored filing-index page (10-K/10-Q)
    assert (k8.t0_rule == "sgml_header").all() and (filings[filings.form != "8-K"].t0_rule == "filing_index").all()
    assert filings.acceptance_et.notna().all()
    assert (pd.to_datetime(filings.acceptance_et).dt.date == filings.t0_date).all()
    per = filings[filings.form != "8-K"]
    assert (per.t0_source_object == "raw/edgar-index/filing-index/" + per.cik + "/" + per.accession + "-index.htm").all()


def test_f7_and_mdna(filings):
    per = filings[filings.form != "8-K"]
    assert (per.n_residual_cdn_scripts == 0).all()
    # Every 10-K / 10-Q had EDGAR's injected script stripped, or was cleaned with none (ADR-0046, process-0.5.0): such a document is
    # listed in the evidence item D2.f7_periodic_docs_without_the_script, and its text has no script.
    none = per[~per.script_stripped.eq(True)]
    assert none.n_cdn_scripts.eq(0).all()
    ev = {g["gate"]: g for g in json.loads((RUN / "qc" / "gates.json").read_text())}.get("D2.f7_periodic_docs_without_the_script")
    assert len(none) == (ev["actual"] if ev else 0)
    assert all(f"{c} {a}" in ev["detail"] for c, a in zip(none.cik, none.accession))
    assert not any("<script" in (RUN / p).read_text(encoding="utf-8").lower() for p in none.text_path)
    assert (per.mdna_method != "FAILED").all()
    no_mdna = per.mdna_method.isin(["incorporated_by_reference", "document_too_short"])  # PR #97: no MD&A in the stored document
    assert per[~no_mdna].mdna_char_len.notna().all() and not per[no_mdna].in_scope.any()
    assert filings[filings.form == "8-K"].source_used.notna().all()


def test_yhoo_after_valid_until_is_out_of_scope(filings):
    y = filings[filings.cik == "0001011006"]
    assert (y[y.t0_date > dt.date(2017, 4, 18)].in_scope == False).all()  # noqa: E712
    assert y[y.t0_date <= dt.date(2017, 4, 18)].in_scope.all()
    sent_ciks_acc = set(pq.read_table(RUN / "sentences.parquet", columns=["accession"]).column("accession").to_pylist())
    assert not (set(y[~y.in_scope].accession) & sent_ciks_acc)


def test_sentence_offsets_on_a_random_sample(filings):
    t = pq.read_table(RUN / "sentences.parquet", columns=["accession", "char_start", "char_end", "text", "sent_id"]).to_pandas()
    assert t.sent_id.is_unique
    paths = dict(zip(filings.accession, filings.text_path))
    rng = random.Random(7)
    for acc in rng.sample(sorted(t.accession.unique()), 60):
        full = (RUN / paths[acc]).read_text(encoding="utf-8")
        g = t[t.accession == acc]
        assert all(full[a:b] == x for a, b, x in zip(g.char_start, g.char_end, g.text))


def test_as_of_on_real_data_returns_no_future_rows(filings):
    fin = pd.read_parquet(RUN / "fin_periods.parquet")
    sample = filings[filings.in_scope].sample(250, random_state=3)
    for r in sample.itertuples():
        g = xbrl.as_of(fin, r.cik, r.t0_date)
        assert all(d <= r.t0_date for d in g.known_date_revenue)
        assert "revenue_latest" not in g.columns
        for kd, cols in xbrl.FIELD_GROUPS.items():
            for c in cols:
                if c in g.columns and kd in g.columns:
                    bad = g[g[c].notna() & g[kd].map(lambda d: d is None or pd.isna(d) or d > r.t0_date)]
                    assert bad.empty, (r.accession, c)
    ctx = pd.read_parquet(RUN / "filing_context.parquet")
    c2 = ctx[ctx.asof_max_known_date.notna()]
    assert all(k <= t for k, t in zip(c2.asof_max_known_date, c2.t0_date))
    assert not ctx[~ctx.in_scope].last_rev_yoy.notna().any()  # out-of-scope filings get no features


def test_manifest_has_the_promised_sections():
    m = json.loads((RUN / "manifest.json").read_text())
    for k in ("run_id", "code", "inputs", "parameters", "tables", "universe", "gcs_bytes_read", "text", "gates"):
        assert k in m
    assert set(m["tables"]) == {"dim_company", "filings", "sentences", "fin_periods", "filing_context"}
    assert m["parameters"]["random_seed"]
    assert m["gcs_bytes_read"]["total_bytes"] < 80 * 10**9  # ADR-0020 item 8 (15 GB before)
