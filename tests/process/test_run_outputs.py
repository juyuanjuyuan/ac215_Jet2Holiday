"""Data-level checks against a finished run in ingest_outputs/processed_local/<run>/ (skipped when none exists).

Select the run with PROCESS_RUN_ID=<id>; default is the newest run that has a manifest.json.
These repeat the most important QC gates independently of qc_checks.py so that a bug in a check cannot hide a bug in the data.
"""
import datetime as dt
import json
import os
import random
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import pytest

from src.process import xbrl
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


def test_all_recorded_gates_passed():
    gates = json.loads((RUN / "qc" / "gates.json").read_text())
    failed = [g["gate"] for g in gates if g["kind"] == "gate" and not g["ok"]]
    assert not failed, failed


def test_reconciliation(filings):
    assert len(filings) == 4059
    assert filings.groupby("form").size().to_dict() == {"10-K": 498, "10-Q": 1470, "8-K": 2091}
    assert filings.accession.is_unique and filings.cik.nunique() == 50
    assert (RUN / "rejects.csv").read_text().strip().count("\n") == 0  # header only


def test_t0_fields(filings):
    assert filings.published_at_raw.str.endswith("Z").all()  # kept verbatim, including the mislabelled Z
    assert set(filings.t0_rule) == {"utc", "et_labeled_z"}
    nine = {"0000899866", "0000718877", "0000816284", "0000804753", "0001001082", "0001532063", "0001308161", "0000908937", "0001618921"}
    assert set(filings[filings.t0_rule == "et_labeled_z"].cik) == nine
    k8 = filings[filings.form == "8-K"]
    assert (k8.t0_date == k8.hdr_acceptance_date).all()
    assert (filings.t0_date <= filings.filing_date).all()  # SEC dates late acceptances to the next business day, never earlier


def test_f7_and_mdna(filings):
    per = filings[filings.form != "8-K"]
    assert per.script_stripped.all() and (per.n_residual_cdn_scripts == 0).all()
    assert (per.mdna_method != "FAILED").all() and per.mdna_char_len.notna().all()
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
    rng = random.Random(11)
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
    assert m["gcs_bytes_read"]["total_bytes"] < 15 * 10**9
