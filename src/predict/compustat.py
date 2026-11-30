"""M4-11.6: daily prices from Compustat (`comp.secd`, current) in the layout `price.py` reads, so B2's price features no longer stop
where CRSP's quarterly file does (2026-09-30). Compustat is licensed through Harvard's WRDS subscription, like CRSP (ADR-0003).

For every universe CIK: the company's `gvkey` from `comp.company.cik`, its primary US issue (`comp.company.priusa`), and that issue's
daily rows in USD. The total return index is `prccd / ajexdi * trfd` (price adjusted for splits, times the cumulative total return
factor; a missing `trfd` is carried forward from the issue's last value); the daily return is its ratio to the previous trading day
of the same issue. `siccd` is the company's current SIC (`comp.company.sic`; CRSP's is as of each day), `dlycap` is `prccd * cshoc`.

Written as `price.py` expects (`price.load_links`, `price.load_returns`), under --out:
  _links/<pull date>/crsp_links_compustat.csv   cik10, permno (= gvkey * 100 + the issue number), primary, link_start, link_end
  <cik10>/<pull date>/daily.csv                 permno, dlycaldt, dlyret, siccd, dlycap
`permno` here is Compustat's issue id in CRSP's column name, not a CRSP PERMNO.

    uv run --project src/predict --with "psycopg[binary]" python -m src.predict.compustat fetch \\
        --universe data/universe/universe_ingest_all.csv --start 2015-01-01 --out ingest_outputs/compustat_local/raw/compustat

WRDS login: the user from $WRDS_USERNAME (or --wrds-user); the password from libpq's own sources ($PGPASSWORD, or the user's
~/.pgpass, which this module never reads itself).
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
from pathlib import Path

import numpy as np
import pandas as pd

QUERY = """
select c.cik, s.gvkey, s.iid, s.datadate, s.prccd, s.ajexdi, s.trfd, s.cshoc, c.sic
from comp.secd s join comp.company c on c.gvkey = s.gvkey and s.iid = c.priusa
where c.cik = any(%(ciks)s) and s.datadate between %(start)s and %(end)s and s.curcdd = 'USD'
"""


def issue_id(gvkey: str, iid: str) -> int:
    digits = "".join(ch for ch in str(iid) if ch.isdigit())[:2] or "0"
    return int(gvkey) * 100 + int(digits)


def returns(df: pd.DataFrame) -> pd.DataFrame:
    """Daily rows of one or more issues -> the `daily.csv` columns, with the total-return-index return per issue."""
    d = df.copy()
    d["datadate"] = pd.to_datetime(d.datadate)
    d = d.sort_values(["gvkey", "iid", "datadate"])
    for c in ("prccd", "ajexdi", "trfd", "cshoc"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["trfd"] = d.groupby(["gvkey", "iid"]).trfd.ffill().fillna(1.0)
    tri = d.prccd / d.ajexdi * d.trfd
    d["dlyret"] = tri / tri.groupby([d.gvkey, d.iid]).shift(1) - 1
    d.loc[~np.isfinite(d.dlyret), "dlyret"] = np.nan
    return pd.DataFrame({"cik10": d.cik.astype(str).str.zfill(10).to_numpy(),
                         "permno": [issue_id(g, i) for g, i in zip(d.gvkey, d.iid)],
                         "dlycaldt": d.datadate.dt.strftime("%Y-%m-%d").to_numpy(), "dlyret": d.dlyret.to_numpy(),
                         "siccd": pd.to_numeric(d.sic, errors="coerce").to_numpy(), "dlycap": (d.prccd * d.cshoc).to_numpy()})


def write_layout(daily: pd.DataFrame, out: Path, pull_date: str) -> dict:
    """The links table and one daily.csv per CIK, in price.py's layout. Returns counts."""
    out = Path(out)
    links = (daily.groupby(["cik10", "permno"]).dlycaldt.agg(["min", "max"]).reset_index()
             .rename(columns={"min": "link_start", "max": "link_end"}))
    links["primary"] = True
    links["link_end"] = None                     # open: the next pull extends it
    (out / "_links" / pull_date).mkdir(parents=True, exist_ok=True)
    links[["cik10", "permno", "primary", "link_start", "link_end"]].to_csv(out / "_links" / pull_date / "crsp_links_compustat.csv",
                                                                          index=False)
    for cik, g in daily.groupby("cik10"):
        (out / cik / pull_date).mkdir(parents=True, exist_ok=True)
        g.drop(columns="cik10").to_csv(out / cik / pull_date / "daily.csv", index=False)
    return {"companies": int(daily.cik10.nunique()), "rows": int(len(daily)), "first": daily.dlycaldt.min(), "last": daily.dlycaldt.max()}


def fetch(ciks: list[str], start: str, end: str, user: str) -> pd.DataFrame:
    import psycopg
    with psycopg.connect(host="wrds-pgdata.wharton.upenn.edu", port=9737, dbname="wrds", user=user, sslmode="require",
                         connect_timeout=60) as con:
        return pd.read_sql(QUERY, con, params={"ciks": ciks, "start": start, "end": end})


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.compustat")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="pull comp.secd for the universe and write price.py's layout")
    f.add_argument("--universe", default="data/universe/universe_ingest_all.csv")
    f.add_argument("--start", default="2015-01-01")
    f.add_argument("--end", default=dt.date.today().isoformat())
    f.add_argument("--out", required=True)
    f.add_argument("--wrds-user", default=os.environ.get("WRDS_USERNAME", "brianfan_fbl"))
    a = ap.parse_args(argv)
    ciks = pd.read_csv(a.universe, dtype=str).cik.str.zfill(10).tolist()
    raw = fetch(ciks, a.start, a.end, a.wrds_user)
    counts = write_layout(returns(raw), Path(a.out), dt.date.today().isoformat())
    print({"universe": len(ciks), **counts, "without_rows": len(set(ciks) - set(raw.cik.astype(str).str.zfill(10)))})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
