"""Build the shared development cache for the analyst-benchmark experiments (research; development rows only).

Writes to --cache-dir: claims.parquet (one row per development revenue claim, index i, with t0 features), snapshots.parquet (one row
per snapshot, column sid, with the dynamic and consensus features), calendar.parquet, quarters.parquet, mentions.parquet (development
revenue mentions with acceptance dates), dim.parquet. Every snapshot is before its claim's release and outcome (dynamic.build).
Consensus features use the I/B/E/S development pull only (statpers <= 2024-12-19); the held-out split is never read."""
import argparse, glob, json, logging, sys, time
from pathlib import Path

import pandas as pd

REPO = Path("<REPO>")
sys.path.insert(0, str(REPO))
from src.predict import consensus, dataset, dynamic, features, predictor  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache-dir", required=True)
    a = ap.parse_args()
    out = Path(a.cache_dir); out.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s",
                        handlers=[logging.FileHandler(out / "cache_build.log"), logging.StreamHandler()])
    log = logging.getLogger("cache")
    t = time.time()
    labels = str(REPO / "ingest_outputs/labels/labels_20261106_r1/labels.parquet")
    P = REPO / "ingest_outputs/processed_gcs/proc_20261104_r1"
    recs = sorted(glob.glob(str(REPO / "ingest_outputs/extractions_gcs/ext_doc_v1*/*.records.jsonl")))
    log_before = predictor.heldout_log_lines()
    dev, _, drecs, drows = dataset.development_claims(labels, recs)
    dev = dev[dev.metric_family == dynamic.METRIC_FAMILY]
    X = features.build(dev.reset_index(drop=True), drecs, str(P), "<REPO>/ingest_outputs/macro_rt")
    dataset.assert_point_in_time(X, predictor.known_cols(X))
    filings = pd.read_parquet(P / "filings.parquet", columns=["cik", "source_type", "fiscal_year", "fiscal_quarter", "period_basis", "t0_date"])
    dim = pd.read_parquet(P / "dim_company.parquet")
    Q = dynamic.quarters(pd.read_parquet(P / "fin_periods.parquet"))
    cal = dynamic.calendar(X, dim, dynamic.release_dates(filings))
    qn = dynamic.q_nums("base+macro")           # build every t0 column (base and macro); models pick their own lists
    D = dynamic.build(X, drows, cal, Q, dict(zip(dim.cik, dim.sic2)), qn)
    log.info(f"snapshots {len(D)} ({time.time() - t:.0f} s)")
    summ, links = consensus.load_ibes(str(REPO / "ingest_outputs/ibes_local"))
    C = consensus.consensus_block(D, X, cal, summ, links)
    assert not (C.c_known.notna() & (C.c_known > D.tau)).any()
    D = pd.concat([D, C], axis=1)
    D["sid"] = range(len(D))
    M = dynamic.mention_table(drows)
    assert (pd.to_datetime(M.known) < pd.Timestamp("2025-01-01")).all()
    X.to_parquet(out / "claims.parquet"); D.to_parquet(out / "snapshots.parquet"); cal.to_parquet(out / "calendar.parquet")
    Q.to_parquet(out / "quarters.parquet"); M.to_parquet(out / "mentions.parquet")
    dim[["cik", "sic", "sic2", "fye_month"]].to_parquet(out / "dim.parquet")
    meta = {"claims": len(X), "snapshots": len(D), "with_consensus": int(D.c_rel.notna().sum()), "code_commit": predictor.git_state(),
            "heldout_access_log_lines": [log_before, predictor.heldout_log_lines()], "seconds": round(time.time() - t, 1)}
    (out / "cache_meta.json").write_text(json.dumps(meta, indent=2, default=str))
    log.info(json.dumps(meta, default=str))


if __name__ == "__main__":
    main()
