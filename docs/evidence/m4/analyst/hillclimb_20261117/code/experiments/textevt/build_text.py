"""Lazy-Prices text-change measures per 10-K/10-Q filing of the claim companies (Cohen, Malloy & Nguyen 2020).

Source: processed sentences (proc_20261104_r1). For 10-K/10-Q the processed layer keeps two sections: `mdna` (Item 7 / Item 2 MD&A)
and `safe_harbor` (the forward-looking-statements caution, which usually lists the main risks); Risk Factors (Item 1A) are NOT in
the processed layer. Paragraph sentences only (table rows and headings dropped; numbers removed from tokens) so that numbers that
change every period do not move the measures mechanically.

Each filing is paired with the same company's filing of the same form for the same fiscal quarter one fiscal year earlier (10-Q Qk vs
prior-year 10-Q Qk; 10-K vs prior 10-K), accepted 250-500 days earlier. Measures (current vs prior-year filing):
  cos      cosine of raw term-count vectors (the Lazy-Prices Sim_Cosine)
  cos_idf  cosine of tf-idf vectors; idf from the MD&A documents accepted ON OR BEFORE the current filing's acceptance date only
           (expanding, so no later document shapes the weights)
  jac      Jaccard similarity of the word sets (Sim_Jaccard)
  new/del  share of the current filing's sentences (digits masked) absent from the prior one / of the prior one's absent now
  dlen     log(words now / words a year earlier)
  d_netdown change in (share of 'decrease' minus share of 'increase' direction-cue sentences)
  sh_*     the same cosine / new / dlen on the safe-harbor section
Every measure depends only on the filing and an earlier one, so it is public at the filing's acceptance date (`t0_date`).
Filings accepted after 2024-12-31 are dropped at load.

    python build_text.py --runs RUNS
Writes RUNS/outputs/textevt/text_filings.parquet."""
import argparse
import logging
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from sklearn.feature_extraction.text import CountVectorizer

REPO = Path("<REPO>")
SENT = REPO / "ingest_outputs/processed_gcs/proc_20261104_r1/sentences.parquet"
CUTOFF = pd.Timestamp("2024-12-31")
TOKEN = r"(?u)\b[a-zA-Z][a-zA-Z]+\b"
GAP = (250, 500)


def setup(runs: Path) -> logging.Logger:
    (runs / "logs/textevt").mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s",
                        handlers=[logging.FileHandler(runs / "logs/textevt/build_text.log"), logging.StreamHandler()])
    return logging.getLogger("text")


_num, _ws = re.compile(r"\d[\d,.]*"), re.compile(r"\s+")


def norm(s: str) -> str:
    return _ws.sub(" ", _num.sub("#", s.lower())).strip(" .;:,")


def cosine(a, b, w=None) -> float:
    """Cosine of two 1 x V sparse rows, optionally weighted elementwise by w (dense V)."""
    if w is not None:
        a, b = a.multiply(w), b.multiply(w)
    na, nb = np.sqrt(a.multiply(a).sum()), np.sqrt(b.multiply(b).sum())
    return float(a.multiply(b).sum() / (na * nb)) if na > 0 and nb > 0 else np.nan


def jaccard(a, b) -> float:
    sa, sb = set(a.indices), set(b.indices)
    return len(sa & sb) / len(sa | sb) if sa or sb else np.nan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    a = ap.parse_args()
    runs = Path(a.runs)
    log = setup(runs)
    t = time.time()
    ciks = sorted(pd.read_parquet(runs / "cache/claims.parquet", columns=["cik"]).cik.unique())
    cols = ["cik", "accession", "form", "t0_date", "fiscal_year", "fiscal_quarter", "section", "block_type", "is_heading", "text",
            "direction_cue"]
    S = pq.read_table(SENT, columns=cols, filters=[("form", "in", ["10-K", "10-Q"]), ("section", "in", ["mdna", "safe_harbor"]),
                                                   ("block_type", "=", "para"), ("is_heading", "=", False),
                                                   ("cik", "in", ciks)]).to_pandas()
    S["t0_date"] = pd.to_datetime(S.t0_date)
    n_all = len(S)
    S = S[S.t0_date <= CUTOFF]
    log.info(f"read {n_all} paragraph sentences ({time.time() - t:.0f} s); kept {len(S)} accepted by {CUTOFF.date()}; "
             f"sections {S.section.value_counts().to_dict()}")

    meta = S.groupby("accession").agg(cik=("cik", "first"), form=("form", "first"), t0_date=("t0_date", "first"),
                                      fy=("fiscal_year", "first"), fq=("fiscal_quarter", "first")).reset_index()
    meta.loc[(meta.form == "10-K") & meta.fq.isna(), "fq"] = 4
    meta = meta.sort_values(["t0_date", "accession"], kind="mergesort").reset_index(drop=True)
    pos = {acc: j for j, acc in enumerate(meta.accession)}
    log.info(f"{len(meta)} filings ({meta.form.value_counts().to_dict()}), {meta.cik.nunique()} companies, "
             f"{meta.t0_date.min().date()}..{meta.t0_date.max().date()}")

    docs, sents, dirn = {}, {}, {}
    for sec in ("mdna", "safe_harbor"):
        sub = S[S.section == sec]
        g = sub.groupby("accession")
        txt = g.text.agg(" ".join)
        docs[sec] = [txt.get(acc, "") for acc in meta.accession]
        ss = {acc: {norm(s) for s in x if len(s.split()) >= 4} for acc, x in g.text}
        sents[sec] = [ss.get(acc, set()) for acc in meta.accession]
        if sec == "mdna":
            cnt = sub.assign(dn=(sub.direction_cue == "decrease").astype(int), up=(sub.direction_cue == "increase").astype(int)) \
                .groupby("accession")[["dn", "up"]].mean()
            dirn = {acc: float(r.dn - r.up) for acc, r in cnt.iterrows()}
    del S
    cv = {sec: CountVectorizer(token_pattern=TOKEN, lowercase=True) for sec in docs}
    M = {sec: cv[sec].fit_transform(docs[sec]).tocsr() for sec in docs}
    del docs
    log.info(f"vocabulary mdna {M['mdna'].shape[1]}, safe_harbor {M['safe_harbor'].shape[1]} ({time.time() - t:.0f} s)")
    words = {sec: np.asarray(M[sec].sum(axis=1)).ravel() for sec in M}

    # prior-year match: same company, form and fiscal quarter, fiscal year - 1, accepted 250-500 days earlier
    key = {(r.cik, r.form, r.fy, r.fq): r.accession for r in meta.itertuples() if pd.notna(r.fy) and pd.notna(r.fq)}
    prior = []
    for r in meta.itertuples():
        p = key.get((r.cik, r.form, r.fy - 1, r.fq)) if pd.notna(r.fy) and pd.notna(r.fq) else None
        gap = (r.t0_date - meta.t0_date.iat[pos[p]]).days if p else np.nan
        prior.append(p if p and GAP[0] <= gap <= GAP[1] else None)
        if p and not GAP[0] <= gap <= GAP[1]:
            log.info(f"  prior rejected: {r.accession} vs {p} gap {gap} days")
    meta["prior"] = prior
    log.info(f"filings with a prior-year match: {meta.prior.notna().sum()} of {len(meta)}")

    # expanding document frequencies over MD&A documents accepted on or before each acceptance date
    Xm = M["mdna"]
    B = Xm.copy(); B.data[:] = 1.0
    df = np.zeros(Xm.shape[1]); n_docs = 0
    out = []
    for d, idx in meta.groupby("t0_date").indices.items():
        df += np.asarray(B[idx].sum(axis=0)).ravel(); n_docs += len(idx)
        idf = np.log((1.0 + n_docs) / (1.0 + df)) + 1.0
        for j in idx:
            p = meta.prior.iat[j]
            if not isinstance(p, str):          # no prior-year match (pandas' string dtype stores it as NaN)
                continue
            k = pos[p]
            sc, sp = sents["mdna"][j], sents["mdna"][k]
            hc, hp = sents["safe_harbor"][j], sents["safe_harbor"][k]
            row = {"accession": meta.accession.iat[j], "prior_accession": p, "gap_days": (d - meta.t0_date.iat[k]).days,
                   "cos": cosine(Xm[j], Xm[k]), "cos_idf": cosine(Xm[j], Xm[k], idf), "jac": jaccard(Xm[j], Xm[k]),
                   "new": len(sc - sp) / len(sc) if sc else np.nan, "del": len(sp - sc) / len(sp) if sp else np.nan,
                   "dlen": np.log(words["mdna"][j] / words["mdna"][k]) if words["mdna"][j] > 0 and words["mdna"][k] > 0 else np.nan,
                   "d_netdown": dirn.get(meta.accession.iat[j], np.nan) - dirn.get(p, np.nan),
                   "sh_cos": cosine(M["safe_harbor"][j], M["safe_harbor"][k]),
                   "sh_new": len(hc - hp) / len(hc) if hc and hp else np.nan,
                   "sh_dlen": (np.log(words["safe_harbor"][j] / words["safe_harbor"][k])
                               if words["safe_harbor"][j] > 0 and words["safe_harbor"][k] > 0 else np.nan),
                   "words": float(words["mdna"][j]), "idf_docs": n_docs}
            out.append(row)
    F = meta.drop(columns="prior").merge(pd.DataFrame(out), on="accession", how="left")
    if (F.t0_date > CUTOFF).any():
        raise AssertionError("a filing after the cutoff")
    dest = runs / "outputs/textevt/text_filings.parquet"
    F.to_parquet(dest, index=False)
    v = F[F.prior_accession.notna()]
    log.info("measures by form (median):\n" + v.groupby("form")[["cos", "cos_idf", "jac", "new", "del", "dlen", "d_netdown", "sh_cos",
                                                                 "sh_new", "sh_dlen"]].median().round(3).to_string())
    log.info("correlations:\n" + v[["cos", "cos_idf", "jac", "new", "del", "dlen", "sh_cos", "sh_new"]].corr().round(2).to_string())
    log.info(f"median cos_idf by acceptance year: {v.groupby(v.t0_date.dt.year).cos_idf.median().round(3).to_dict()}")
    log.info(f"wrote {dest} ({len(F)} filings, {len(v)} with measures) in {time.time() - t:.0f} s")


if __name__ == "__main__":
    main()
