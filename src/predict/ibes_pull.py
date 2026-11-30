"""M4-11.6: pull I/B/E/S revenue (measure SAL) consensus from WRDS for serving the live claims. Run on a member's
machine by deploy/refresh/wrds_pull_local.sh (WRDS asks for a Duo approval per IP, so the weekly cloud run reads the pull from the bucket).
Licensed (Harvard WRDS subscription); since 2026-11-24 longtimenos' decision puts the pulls in the private bucket (ADR-0041 amendment),
never in git, an image or a public artifact; the API shows only model probabilities.

  live   the I/B/E/S-CRSP links of the universe's PERMNOs (from the CRSP link files) and the summary rows with statpers from --since,
         into <out>/ibes_links.parquet and <out>/ibes_sal_summary_live.parquet (read by consensus.load_ibes_serving)
  latest the newest statistics date of the table (the freshness check), printed as JSON

    uv run --project src/predict --with "psycopg[binary]" python -m src.predict.ibes_pull live --crsp-links '<dir>/_links/*/crsp_links*.csv' \\
        --since 2024-01-01 --out ingest_outputs/ibes_live
WRDS user from $WRDS_USERNAME or --wrds-user; the password from libpq's own sources ($PGPASSWORD or
the member's ~/.pgpass, which this module never reads itself). The research pulls of 2026-11-04/06 (development and held-out
files) were made by the same queries on the research branch (`longtimenos/predict-asof-research`, commit 08c89ff6).
"""
from __future__ import annotations

import argparse
import glob
import json
import os
from pathlib import Path

import pandas as pd

SUMMARY_COLS = """ticker, statpers, fiscalp, fpi, fpedats, numest, numup, numdown, medest, meanest, stdev, highest, lowest, curcode, usfirm,
                  actual, anndats_act"""


def connect(user: str):
    import psycopg
    return psycopg.connect(host="wrds-pgdata.wharton.upenn.edu", port=9737, dbname="wrds", user=user, sslmode="require", connect_timeout=60)


def crsp_permnos(pattern: str) -> pd.DataFrame:
    files = sorted(glob.glob(pattern))
    if not files:
        raise SystemExit(f"STOP: no CRSP link file matches {pattern}")
    links = pd.concat([pd.read_csv(p, dtype={"cik10": str, "permno": "Int64"}) for p in files], ignore_index=True)
    if "status" in links:
        links = links[links.status == "ok"]
    return links.dropna(subset=["permno"])[["cik10", "permno"]].drop_duplicates().astype({"permno": int})


def live(out: Path, user: str, crsp_links: str, since: str) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    pl = crsp_permnos(crsp_links)
    with connect(user) as con:
        lk = pd.read_sql("select ticker, permno, ncusip, sdate, edate, score from wrdsapps_link_crsp_ibes.ibcrsphist where permno = any(%s)",
                         con, params=(sorted(pl.permno.unique().tolist()),))
        lk = lk.merge(pl, on="permno", how="left")
        tickers = sorted(lk.ticker.dropna().unique().tolist())
        summ = pd.read_sql(f"""select {SUMMARY_COLS} from ibes.statsum_xepsus
                              where measure = 'SAL' and fiscalp in ('QTR', 'ANN') and ticker = any(%s) and statpers >= %s""",
                           con, params=(tickers, since))
    lk.to_parquet(out / "ibes_links.parquet")
    summ.to_parquet(out / "ibes_sal_summary_live.parquet")
    (out / "LICENSE_NOTE.txt").write_text("I/B/E/S via WRDS (Harvard subscription). Licensed: authorised users only; never redistribute, "
                                          "never in git, an image or a public artifact.\n")
    return {"companies": int(lk.cik10.nunique()), "tickers": len(tickers), "summary_rows": int(len(summ)),
            "statpers_min": str(summ.statpers.min()), "statpers_max": str(summ.statpers.max())}


def latest(user: str) -> dict:
    with connect(user) as con, con.cursor() as cur:
        cur.execute("select max(statpers) from ibes.statsum_xepsus where measure = 'SAL'")
        return {"ibes_statsum_sal_latest": str(cur.fetchone()[0])}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.ibes_pull")
    sub = ap.add_subparsers(dest="cmd", required=True)
    lv = sub.add_parser("live")
    lv.add_argument("--crsp-links", required=True, help="glob of the CRSP link files (raw/crsp/_links/*/crsp_links*.csv)")
    lv.add_argument("--since", default="2024-01-01")
    lv.add_argument("--out", required=True)
    sub.add_parser("latest")
    for p in sub.choices.values():
        p.add_argument("--wrds-user", default=os.environ.get("WRDS_USERNAME", "brianfan_fbl"))
    a = ap.parse_args(argv)
    res = live(Path(a.out), a.wrds_user, a.crsp_links, a.since) if a.cmd == "live" else latest(a.wrds_user)
    print(json.dumps(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
