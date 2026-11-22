"""Stage D: automated QC. Every check records a gate (pass/fail with expected vs actual) in qc/gates.json and writes
its evidence (CSV/markdown) under qc/. Nothing here changes data or relaxes a threshold: expectations come from the audit run of the
raw state (auditrun.py: its expectations.yaml, checked against its counts and against the template config/expectations.yaml).

ADR-0017 D2: where a failure belongs to companies' own filings, the gate names them (`held`) and the run goes on without them; the
counts compared with the audit are compared company by company with the audit's per-filing tables, so a difference holds the company
it is in, and the remaining companies must still match the audit's counts exactly. D9, the pilot comparison, `sgml_shell_docs` and the
rerun comparison are not tied to companies and stop the run as before.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import random
import re
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from . import auditrun, capex, gcs, xbrl
from .clean import stripped_content
from .common import CACHE, EIGHT_K_TYPES, SEED, RunDir, sha256_bytes
from .gates import Gates, by_cik
from .sgml import CDN_SCRIPT_RE

ACCEPTED_LATE_MAX_DAYS = 5  # D3: SEC accepted a filing at most this many calendar days after its filing date (explained, conservative)



def expectations() -> dict:
    return auditrun.expectations(auditrun.current())[0]


def _cik_of_object(name: str) -> str:
    """raw/edgar/{cik10}/{accession}/{file} -> cik10."""
    return name.split("/")[2]


def _total(cnt: Counter, skip=frozenset(), keys=None) -> int:
    """Sum of a Counter keyed by (cik, k), leaving out the companies in `skip` and, when given, keeping only the k in `keys`."""
    return sum(n for (c, k), n in cnt.items() if c not in skip and (keys is None or k in keys))


def _csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    fields = fields or (list(rows[0].keys()) if rows else ["empty"])
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


# --------------------------------------------------------------------------------------------------------- D1

def d1_reconcile(run: RunDir, gates: Gates, f: pd.DataFrame, inventory: list[dict], exp: dict) -> dict:
    rej = pd.read_csv(run.root / "rejects.csv")
    raw_objs = {r["name"] for r in inventory if r["name"].startswith("raw/edgar/")}
    unexplained = sorted(raw_objs - set(f.raw_object) - set(rej.object))
    # company by company against the audit's per-filing table: a company whose filings by form differ from the audit's is held
    with open(auditrun.current().files["t0_acceptance"], newline="") as fh:
        aud = Counter((r["cik"], "8-K" if r["source_type"] in EIGHT_K_TYPES else r["source_type"]) for r in csv.DictReader(fh))
    ours = Counter(zip(f.cik, f.form))
    diff = {}
    for cik in sorted({c for c, _ in aud} | {c for c, _ in ours}):
        a = {k: n for (c, k), n in sorted(aud.items()) if c == cik}
        o = {k: n for (c, k), n in sorted(ours.items()) if c == cik}
        if a != o:
            diff[cik] = f"filings by form {o} vs the audit's {a}"
    h = frozenset(diff)

    def rec(name, ok, expected, actual, kept_ok):  # contained only when the companies that are kept match the audit exactly
        gates.record(name, ok, expected, actual, held=diff if kept_ok else None)

    by_form = f.groupby("form").size().to_dict()
    forms = set(by_form) | set(exp["filings_by_form"])
    rec("D1.filings_rows", len(f) == exp["filings_total"], exp["filings_total"], len(f),
        _total(ours, h) == exp["filings_total"] - (_total(aud) - _total(aud, h)))
    rec("D1.filings_by_form", by_form == exp["filings_by_form"], exp["filings_by_form"], by_form,
        all(_total(ours, h, {k}) == exp["filings_by_form"].get(k, 0) - (_total(aud, keys={k}) - _total(aud, h, {k})) for k in forms))
    per = {k for k in forms if k != "8-K"}
    rec("D1.periodic_rows", int((f.form != "8-K").sum()) == exp["periodic_total"], exp["periodic_total"], int((f.form != "8-K").sum()),
        _total(ours, h, per) == exp["periodic_total"] - (_total(aud, keys=per) - _total(aud, h, per)))
    gates.record("D1.raw_files_unexplained", len(unexplained) == 0, 0, len(unexplained), detail="; ".join(unexplained[:5]),
                 held=by_cik((_cik_of_object(o), o) for o in unexplained))
    gates.record("D1.rejects_have_reason", bool(rej.reason.notna().all()) if len(rej) else True, "all rejects carry a reason", f"{len(rej)} rejects")
    aud_ciks = {c for c, _ in aud}
    rec("D1.n_companies", f.cik.nunique() == exp["n_companies"], exp["n_companies"], f.cik.nunique(),
        len(set(f.cik) - h) == exp["n_companies"] - len(aud_ciks & h))
    dup = f[f.accession.duplicated(keep=False)]
    gates.record("D1.accession_unique", f.accession.is_unique, True, bool(f.accession.is_unique),
                 held=by_cik(zip(dup.cik, "duplicate " + dup.accession)))
    return {"n_rejects": int(len(rej)), "companies_differing_from_audit": diff}


# --------------------------------------------------------------------------------------------------------- D2

def _scan_text_for_injection(run: RunDir, f: pd.DataFrame) -> list[str]:
    bad = []
    for p in f.text_path:
        t = (run.root / p).read_text(encoding="utf-8")
        if "<script" in t.lower() or CDN_SCRIPT_RE.search(t) or re.search(r'src="/[A-Za-z0-9_/=\-]{30,}"', t):
            bad.append(p)
    return bad


def d2_f7_and_pilot(run: RunDir, gates: Gates, f: pd.DataFrame, exp: dict, workers: int = 8, log=print, raw_names: set[str] | None = None) -> dict:
    """raw_names: every raw/edgar/ object of the inventory, to count the pilot pairs of the companies the audit run held (ADR-0017 D2)."""
    per = f[f.form != "8-K"]
    n_resid = int(per.n_residual_cdn_scripts.fillna(0).sum())
    n_stripped = int(per.script_stripped.fillna(False).astype(bool).sum())
    resid = per[per.n_residual_cdn_scripts.fillna(0) > 0]
    gates.record("D2.f7_residual_cdn_script_in_cleaned_html", n_resid == 0, 0, n_resid, held=by_cik(zip(resid.cik, resid.accession)))
    unstripped = per[~per.script_stripped.fillna(False).astype(bool)]
    # ADR-0046: a document cleaned with no injected script and no residual one cannot carry it into its text (and
    # D2.f7_files_with_injected_script scans every text for any script): evidence, not a hold. FF's 10-Q 0001437749-16-036891 has no
    # </body>, where EDGAR puts the script. A document without these counts (not cleaned) is still held.
    no_script = unstripped[unstripped.n_cdn_scripts.eq(0) & unstripped.n_residual_cdn_scripts.eq(0)]
    held_docs = unstripped.drop(index=no_script.index)
    gates.record("D2.f7_every_periodic_doc_had_one", held_docs.empty, len(per) - len(no_script), n_stripped,
                 detail="the audit found exactly one injected script in each of the 1,968 10-K/10-Q; a cleaned document with none is "
                        "evidence (ADR-0046)",
                 held=by_cik(zip(held_docs.cik, held_docs.accession)))
    gates.record("D2.f7_periodic_docs_without_the_script", True, "evidence", len(no_script),
                 detail="; ".join(f"{c} {a}" for c, a in zip(no_script.cik, no_script.accession)), kind="evidence")
    bad = _scan_text_for_injection(run, f)
    path_cik = dict(zip(f.text_path, f.cik))
    gates.record("D2.f7_files_with_injected_script", len(bad) == 0, 0, len(bad), detail="; ".join(bad[:5]),
                 held=by_cik((path_cik[b], b) for b in bad))
    gates.record("D2.sgml_shell_docs", int(per.has_sgml_shell.fillna(False).astype(bool).sum()) == exp["sgml_shell_docs"], exp["sgml_shell_docs"],
                 int(per.has_sgml_shell.fillna(False).astype(bool).sum()))

    # pilot/ vs raw/: same relative path, 10-K/10-Q, cleaned_sha256 must be identical
    out = {"pilot_pairs": None}
    try:
        pil = gcs.list_objects("pilot/")
        raw_by_rel = {o: h for o, h in zip(per.raw_object.str.replace("^raw/", "", regex=True), per.cleaned_sha256)}
        pairs = [r for r in pil if r["metadata"].get("source_type") in ("10-K", "10-Q") and r["name"][len("pilot/"):] in raw_by_rel]
        log(f"D2: {len(pairs)} pilot/raw 10-K/10-Q pairs; downloading pilot side ({sum(r['size'] for r in pairs)/1e6:.0f} MB)")
        gcs.download_all(pairs, kind="pilot", workers=workers, log=log)
        rows, n_eq = [], 0
        for r in sorted(pairs, key=lambda r: r["name"]):
            s, shell, ncdn = stripped_content((CACHE / r["name"]).read_bytes())
            h = sha256_bytes(s.encode("utf-8"))
            rel = r["name"][len("pilot/"):]
            eq = h == raw_by_rel[rel]
            n_eq += eq
            rows.append({"object": r["name"], "pilot_cleaned_sha256": h, "raw_cleaned_sha256": raw_by_rel[rel], "equal": eq,
                         "pilot_cdn_scripts": ncdn, "pilot_sgml_shell": shell})
        _csv(run.qc / "d2_pilot_raw_pairs.csv", rows)
        # a company the audit run held has no filings here, so its pilot objects pair with nothing: they leave the expected count
        held_audit = set(auditrun.current().held)
        held_pairs = [r for r in pil if r["metadata"].get("source_type") in ("10-K", "10-Q") and r["name"].split("/")[2] in held_audit
                      and "raw/" + r["name"][len("pilot/"):] in (raw_names or set())]
        gates.record("D2.pilot_raw_pairs_count", len(pairs) == exp["pilot_pairs"], exp["pilot_pairs"], len(pairs),
                     held=by_cik((r["name"].split("/")[2], f"{r['name']}: company held by the audit run") for r in held_pairs)
                     if held_pairs and len(pairs) == exp["pilot_pairs"] - len(held_pairs) else None)
        gates.record("D2.pilot_raw_cleaned_sha256_equal", n_eq == len(pairs) and len(pairs) > 0, f"{len(pairs)} of {len(pairs)}", f"{n_eq} of {len(pairs)}",
                     held=by_cik((r["object"].split("/")[2], r["object"]) for r in rows if not r["equal"]) if pairs else None)
        out["pilot_pairs"] = len(pairs)
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001 - auth problems must be visible, never silently skipped
        gates.record("D2.pilot_raw_cleaned_sha256_equal", False, "172 of 172 pairs equal", f"not verified: {type(e).__name__}: {e}",
                     detail="pilot/ could not be read (authentication?); this gate is NOT verified")
    return out


# --------------------------------------------------------------------------------------------------------- D3

def d3_t0(run: RunDir, gates: Gates, f: pd.DataFrame) -> dict:
    f = f.assign(acc_et=pd.to_datetime(f.acceptance_et))
    diff = f[f.t0_date != f.filing_date].copy()
    diff["days"] = [(t - fd).days for t, fd in zip(diff.t0_date, diff.filing_date)]
    diff["after_cutoff"] = [a.time() >= dt.time(17, 30) for a in diff.acc_et]
    # a 17:30 ET cut-off assigns the next *business* day; a Friday-evening filing is dated Monday (-3).
    # The other explained case: SEC accepted the filing up to ACCEPTED_LATE_MAX_DAYS after its filing date (CINF, PRFT, FFNW: +1, +1,
    # +3). t0 is the acceptance date, so it is later than the filing date: conservative, nothing is used before it was public. The
    # acceptance time itself is checked against the audit's reading by A3.
    cutoff = diff.after_cutoff & (diff.days < 0)
    accepted_late = (diff.days > 0) & (diff.days <= ACCEPTED_LATE_MAX_DAYS)
    unexpl = diff[~(cutoff | accepted_late)]
    dist = Counter(diff.days)
    by_form = diff.groupby("form").size().to_dict()
    _csv(run.qc / "d3_t0_ne_filing_date.csv",
         [{"cik": r.cik, "accession": r.accession, "form": r.form, "filing_date": r.filing_date, "t0_date": r.t0_date, "days": r.days,
           "acceptance_et": r.acc_et.isoformat(), "after_1730_et": r.after_cutoff, "t0_rule": r.t0_rule} for r in diff.itertuples()])
    gates.record("D3.t0_ne_filing_date_explained_by_cutoff", len(unexpl) == 0,
                 f"all differences are after-17:30-ET acceptances or acceptances 1-{ACCEPTED_LATE_MAX_DAYS} days after the filing date",
                 f"{len(unexpl)} unexplained of {len(diff)}", detail="; ".join(unexpl.accession.head(10)),
                 held=by_cik(zip(unexpl.cik, unexpl.accession)))
    gates.record("D3.t0_accepted_after_filing_date", True, "evidence", int(accepted_late.sum()),
                 detail="; ".join(diff[accepted_late].accession.head(10)), kind="evidence")
    return {"t0_ne_filing_date": int(len(diff)), "distribution_days": {int(k): int(v) for k, v in sorted(dist.items())},
            "by_form": by_form, "unexplained": int(len(unexpl)), "accepted_after_filing_date": int(accepted_late.sum()),
            "t0_rule_counts": dict(Counter(f.t0_rule))}


# --------------------------------------------------------------------------------------------------------- D4

def d4_mdna(run: RunDir, gates: Gates, f: pd.DataFrame, d: pd.DataFrame, exp: dict) -> dict:
    per = f[f.form != "8-K"].copy()
    failed = per[per.mdna_method == "FAILED"]
    gates.record("D4.mdna_failed", len(failed) == 0, 0, len(failed), detail="; ".join(failed.accession.head(10)),
                 held=by_cik(zip(failed.cik, failed.accession)))
    tick = dict(zip(d.cik, d.ticker_2015))
    per["ticker"] = per.cik.map(tick)
    # regression set: the documents the audit found a naive splitter fails on (97 for the 50)
    with open(auditrun.current().files["outliers"], newline="") as fh:
        outl = list(csv.DictReader(fh))
    names = [r["name"].strip() for r in outl]
    reg = per[per.raw_object.isin(names)]
    missing = sorted(set(names) - set(reg.raw_object))
    miss_held = by_cik((_cik_of_object(n), n) for n in missing) if len(names) == exp["mdna_regression_total"] else None
    gates.record("D4.regression_set_found", len(reg) == exp["mdna_regression_total"] == len(names), exp["mdna_regression_total"], len(reg),
                 held=miss_held)
    by_t = reg.groupby("ticker").size().to_dict()
    held_t = {tick.get(c) for c in (miss_held or {})}
    kept_t_ok = ({t: n for t, n in by_t.items() if t not in held_t}
                 == {t: n for t, n in exp["mdna_regression_by_ticker"].items() if t not in held_t})
    gates.record("D4.regression_by_ticker", by_t == exp["mdna_regression_by_ticker"], exp["mdna_regression_by_ticker"], by_t,
                 held=miss_held if kept_t_ok else None)
    reg_failed = reg[reg.mdna_method == "FAILED"]
    gates.record("D4.regression_failed", len(reg_failed) == 0, 0, len(reg_failed), held=by_cik(zip(reg_failed.cik, reg_failed.accession)))
    bad_method = reg[[exp["mdna_regression_expected_method"].get(t) not in (None, m) for t, m in zip(reg.ticker, reg.mdna_method)]]
    gates.record("D4.regression_expected_method", len(bad_method) == 0, exp["mdna_regression_expected_method"],
                 f"{len(bad_method)} mismatches", detail="; ".join(bad_method.accession.head(5)), held=by_cik(zip(bad_method.cik, bad_method.accession)))
    # "Management's Narrative Analysis" (reduced disclosure format): every such document is flagged; among the 50 only DISH has them,
    # exactly as many as the audit's regression count for DISH. An added company may have them too, flagged (ADR-0017 build item 3).
    narr = per[per.mdna_method == "narrative_analysis"]
    top50 = set(d.cik[d.universe_source == "top50_2015"])
    dish_cik = next((c for c, t in tick.items() if t == "DISH" and c in top50), None)
    n_dish = int(exp["mdna_regression_by_ticker"].get("DISH", 0))
    bad_narr = narr[(narr.mdna_flag != "reduced_disclosure_format") | (narr.cik.isin(top50) & (narr.cik != dish_cik))]
    dish_ok = int((narr.cik == dish_cik).sum()) == n_dish
    gates.record("D4.reduced_format_flagged", bad_narr.empty and dish_ok,
                 f"{n_dish} narrative-analysis docs of DISH (none of the other 50), every narrative-analysis doc flagged",
                 f"{int((narr.cik == dish_cik).sum())} of DISH, {len(narr)} in all, {(narr.mdna_flag == 'reduced_disclosure_format').sum()} flagged",
                 held=by_cik(zip(bad_narr.cik, bad_narr.accession)) if dish_ok else None)
    # readable excerpts: 2 per company (fixed seed), full start of the MD&A and the tail
    rng = random.Random(SEED)
    sdir = run.qc / "mdna_samples"
    sdir.mkdir(exist_ok=True)
    n_written = 0
    for cik, g in per.sort_values(["cik", "filing_date"]).groupby("cik"):
        ok = g[g.mdna_char_start.notna()]  # a located MD&A (FAILED and the no-MD&A methods have no span)
        pick = ok.iloc[sorted(rng.sample(range(len(ok)), min(exp["mdna_samples_per_company"], len(ok))))]
        for r in pick.itertuples():
            text = (run.root / r.text_path).read_text(encoding="utf-8")
            seg = text[int(r.mdna_char_start):int(r.mdna_char_end)]
            head = seg[:2500]
            tail = seg[-800:] if len(seg) > 3300 else ""
            hdr = (f"{tick[cik]} (CIK {cik}) {r.form} filed {r.filing_date} period {r.report_date}\naccession {r.accession}\n"
                   f"mdna_method={r.mdna_method} flag={r.mdna_flag} chars {int(r.mdna_char_start)}..{int(r.mdna_char_end)} (len {int(r.mdna_char_len)})\n"
                   f"{'=' * 78}\n")
            (sdir / f"{tick[cik]}_{r.form}_{r.filing_date}.txt").write_text(hdr + head + ("\n\n[... " + str(len(seg) - 3300) + " chars omitted ...]\n\n" + tail if tail else ""), encoding="utf-8")
            n_written += 1
    gates.record("D4.mdna_samples_written", n_written >= exp["n_companies"], f">= {exp['n_companies']}", n_written, kind="evidence")
    meth = per.mdna_method.value_counts().to_dict()
    ln = per.mdna_char_len.astype(float)
    reg_len = reg.mdna_char_len.astype(float)
    return {"mdna_method": meth, "flags": per.mdna_flag.fillna("").value_counts().to_dict(),
            "mdna_len_quantiles": {k: float(ln.quantile(q)) for k, q in (("min", 0), ("p5", .05), ("median", .5), ("p95", .95), ("max", 1))},
            "regression_min_len": float(reg_len.min()), "regression_median_len": float(reg_len.median()),
            "cover_reduced_disclosure_docs": int(per.cover_reduced_disclosure.fillna(False).astype(bool).sum()),
            "samples_written": n_written}


# --------------------------------------------------------------------------------------------------------- D5

def d5_8k(run: RunDir, gates: Gates, f: pd.DataFrame, exp: dict) -> dict:
    k8 = f[f.form == "8-K"]
    no_src = k8[k8.source_used.isna()]
    gates.record("D5.every_8k_has_source_used", bool(k8.source_used.notna().all()), "all", f"{int(k8.source_used.isna().sum())} missing",
                 held=by_cik(zip(no_src.cik, no_src.accession)))
    # the audit's exhibit table, per accession and per company
    with open(auditrun.current().files["exhibits_8k"], newline="") as fh:
        aud_rows = list(csv.DictReader(fh))
    aud = {r["accession"]: r["types"].split("|") for r in aud_rows}

    def audit_source(types: list[str]) -> str:
        if any(t.upper().startswith("EX-99") for t in types):
            return "ex99"
        if any(re.fullmatch(r"EX-1(\.\d+)?", t, re.I) for t in types):
            return "ex1"
        return "body_only"

    cnt = k8.source_used.value_counts().to_dict()
    aud_cnt = Counter((_cik_of_object(r["name"]), audit_source(aud[r["accession"]])) for r in aud_rows)
    our_cnt = Counter((c, s) for c, s in zip(k8.cik, k8.source_used) if s is not None and not pd.isna(s))
    diff = {}
    for cik in sorted({c for c, _ in aud_cnt} | {c for c, _ in our_cnt}):
        a = {k: n for (c, k), n in sorted(aud_cnt.items()) if c == cik}
        o = {k: n for (c, k), n in sorted(our_cnt.items()) if c == cik}
        if a != o:
            diff[cik] = f"release sources {o} vs the audit's {a}"
    h = frozenset(diff)
    srcs = set(cnt) | set(exp["source_used"])
    kept_ok = all(_total(our_cnt, h, {k}) == exp["source_used"].get(k, 0) - (_total(aud_cnt, keys={k}) - _total(aud_cnt, h, {k})) for k in srcs)
    gates.record("D5.source_used_counts_vs_audit", cnt == exp["source_used"], exp["source_used"], cnt, held=diff if kept_ok else None)
    # accession-level reconciliation with the audit's exhibit table
    mism = [(a, s, audit_source(aud[a])) for a, s in zip(k8.accession, k8.source_used) if a in aud and audit_source(aud[a]) != s]
    missing = [a for a in k8.accession if a not in aud]
    _csv(run.qc / "d5_source_used_vs_audit.csv", [{"accession": a, "ours": s, "audit": t} for a, s, t in mism] or [{"accession": "", "ours": "", "audit": ""}])
    acc_cik = dict(zip(k8.accession, k8.cik))
    gates.record("D5.source_used_per_accession_vs_audit", not mism and not missing, "0 differences", f"{len(mism)} differences, {len(missing)} not in audit table",
                 held=by_cik([(acc_cik[a], f"{a} ours {s}, audit {t}") for a, s, t in mism] + [(acc_cik[a], f"{a} not in the audit table") for a in missing]))
    return {"source_used": cnt, "differences_vs_audit": len(mism)}


# --------------------------------------------------------------------------------------------------------- D6

def d6_sentences(run: RunDir, gates: Gates, f: pd.DataFrame, exp: dict) -> dict:
    t = pq.read_table(run.table("sentences"), columns=["sent_id", "cik", "accession", "char_start", "char_end", "text", "section", "form", "block_type",
                                                       "is_candidate_fls", "pre_tier"]).to_pandas()
    n_bad, n_checked = 0, 0
    bad_examples, bad_items = [], []
    text_path = dict(zip(f.accession, f.text_path))
    acc_cik = dict(zip(f.accession, f.cik))
    for acc, g in t.groupby("accession", sort=False):
        full = (run.root / text_path[acc]).read_text(encoding="utf-8")
        for cs, ce, tx in zip(g.char_start.tolist(), g.char_end.tolist(), g.text.tolist()):
            n_checked += 1
            if full[cs:ce] != tx:
                n_bad += 1
                bad_items.append((acc_cik[acc], f"{acc}:{cs}-{ce}"))
                if len(bad_examples) < 5:
                    bad_examples.append(f"{acc}:{cs}-{ce}")
    gates.record("D6.offsets_roundtrip", n_bad == 0 and n_checked == len(t), f"{len(t)} of {len(t)}", f"{n_checked - n_bad} of {n_checked}", detail="; ".join(bad_examples),
                 held=by_cik(bad_items) if n_checked == len(t) else None)
    dup = t[t.sent_id.duplicated(keep=False)]
    gates.record("D6.sent_id_unique", bool(t.sent_id.is_unique), True, bool(t.sent_id.is_unique), held=by_cik(zip(dup.cik, dup.sent_id)))
    # 200 readable sentences (fixed seed), stratified lightly by section so tables / outlook are visible
    rng = np.random.RandomState(SEED)
    parts = []
    per = max(1, exp["sentence_sample_size"] // t.section.nunique())
    for sec, g in t.groupby("section"):
        parts.append(g.sample(min(per, len(g)), random_state=rng))
    smp = pd.concat(parts)
    if len(smp) < exp["sentence_sample_size"]:
        rest = t.drop(smp.index)
        smp = pd.concat([smp, rest.sample(exp["sentence_sample_size"] - len(smp), random_state=rng)])
    smp = smp.head(exp["sentence_sample_size"]).sort_values(["accession", "char_start"])
    smp[["sent_id", "cik", "accession", "form", "section", "block_type", "pre_tier", "is_candidate_fls", "char_start", "char_end", "text"]].to_csv(
        run.qc / "d6_sentence_sample_200.csv", index=False)
    return {"n_sentences": int(len(t)), "offsets_checked": n_checked, "offsets_bad": n_bad}


# --------------------------------------------------------------------------------------------------------- D7

def d7_xbrl(run: RunDir, gates: Gates, f: pd.DataFrame, d: pd.DataFrame, fin: pd.DataFrame, ctx: pd.DataFrame, exp: dict) -> dict:
    tick = dict(zip(d.cik, d.ticker_2015))
    fin = fin.assign(ticker=fin.cik.map(tick))
    win = dt.date(2016, 1, 1)
    ok = fin[fin.period_status == "ok"].copy()
    ok["in_window"] = [x >= win for x in ok.revenue_first_filed_date]
    tol = exp["sum_check_tolerance"]
    rows = []
    for cik, g in ok.groupby("cik"):  # years whose quarters disagree are no longer `ok` (xbrl.quarantine_sum_check_years, stage C)
        rows += [{"ticker": tick[cik], "cik": cik, **r} for r in xbrl.sum_check_rows(g, tol)]
    chk = pd.DataFrame(rows, columns=["ticker", "cik", "fiscal_year", "check", "sum_of_quarters", "ytd_first_reported", "rel_diff",
                                      "exceeds_tol", "any_component_restated", "in_window", "suspect_concept"])
    exc = chk[chk.exceeds_tol.astype(bool)]  # astype: an empty object column would select columns, not rows
    _csv(run.qc / "d7_sum_check_exceedances.csv", exc.sort_values("rel_diff", ascending=False).to_dict("records") or [{"ticker": ""}])
    in_win_unrestated = exc[exc.in_window & ~exc.any_component_restated]
    gates.record("D7.sum_checks_in_window_unrestated_exceedances", len(in_win_unrestated) == 0, 0, len(in_win_unrestated),
                 detail=f"{len(chk)} checks; {len(exc)} exceed {tol:.1%}; {int((exc.any_component_restated).sum())} of them restated; "
                        f"{int((~exc.in_window).sum())} are pre-2016 history (informational, listed in d7_sum_check_exceedances.csv)",
                 held=by_cik((r.cik, f"FY{r.fiscal_year} {r.check}") for r in in_win_unrestated.itertuples()))
    gm_bad = ok[(ok.gross_margin < -1) | (ok.gross_margin > 1)]
    _csv(run.qc / "d7_gross_margin_out_of_range.csv", gm_bad[["ticker", "period_type", "period_end", "revenue_concept", "revenue_first_reported", "gp_first_reported", "gross_margin", "in_window"]].to_dict("records") or [{"ticker": ""}])
    # A gross loss larger than revenue (gm < -1 on positive revenue) is a real number of a small company (ACTG, FCEL, LIND, TRXC ...;
    # 2026-11-04), listed as evidence. Gross profit above revenue, or revenue <= 0, is not usable: since ADR-0046 (2026-11-22) stage C
    # quarantines such periods (xbrl.quarantine_gross_margin_periods), so they are not `ok` here; one left `ok` still holds the company.
    gross_loss = (gm_bad.gross_margin < -1) & (gm_bad.revenue_first_reported > 0)
    gm_bad_win = gm_bad[gm_bad.in_window & ~gross_loss]
    gates.record("D7.gross_margin_in_range_in_window", len(gm_bad_win) == 0, 0, len(gm_bad_win),
                 detail=f"{len(gm_bad)} out-of-range row(s) in total, {int((gm_bad.in_window & gross_loss).sum())} in-window gross losses larger "
                        f"than revenue (evidence); pre-2016 ones listed in d7_gross_margin_out_of_range.csv",
                 held=by_cik((r.cik, f"{r.period_type} {r.period_end} gm {r.gross_margin:.3f}") for r in gm_bad_win.itertuples()))
    gates.record("D7.gross_loss_larger_than_revenue_in_window", True, "evidence", int((gm_bad.in_window & gross_loss).sum()),
                 detail="; ".join(sorted({tick[c] for c in gm_bad[gm_bad.in_window & gross_loss].cik})), kind="evidence")
    yoy = ok[ok.revenue_yoy.abs() > exp["yoy_review_threshold"]]
    _csv(run.qc / "d7_revenue_yoy_gt_200pct_review.csv",
         yoy[["ticker", "period_type", "period_end", "derived", "revenue_concept", "revenue_first_reported", "revenue_yoy", "revenue_concept_suspect", "in_window"]]
         .sort_values(["in_window", "ticker", "period_end"], ascending=[False, True, True]).to_dict("records") or [{"ticker": ""}])
    # point-in-time: nothing in filing_context may be newer than the filing's own t0
    ctx2 = ctx[ctx.asof_max_known_date.notna()]
    future = ctx2[[k > t for k, t in zip(ctx2.asof_max_known_date, ctx2.t0_date)]]
    gates.record("D7.filing_context_no_future_rows", len(future) == 0, 0, len(future), detail="; ".join(future.accession.head(5)),
                 held=by_cik(zip(future.cik, future.accession)))
    susp = ok[ok.revenue_concept_suspect]
    return {"sum_checks": int(len(chk)), "sum_exceed": int(len(exc)), "sum_exceed_restated": int(exc.any_component_restated.sum()),
            "sum_exceed_in_window": int(exc.in_window.sum()), "sum_exceed_in_window_unrestated": int(len(in_win_unrestated)),
            "gm_out_of_range_total": int(len(gm_bad)), "gm_out_of_range_in_window": int(gm_bad.in_window.sum()),
            "yoy_gt_200_total": int(len(yoy)), "yoy_gt_200_in_window": int(yoy.in_window.sum()),
            "revenue_concept_suspect_rows": int(len(susp)), "suspect_ciks": sorted(set(susp.ticker)),
            "period_status": fin.period_status.value_counts().to_dict(), "derived_q4_rows": int(fin.derived.sum())}


# --------------------------------------------------------------------------------------------------------- D9

def d9_known_gaps(run: RunDir, gates: Gates, f: pd.DataFrame, d: pd.DataFrame, fin: pd.DataFrame, exp: dict, scope: dict) -> dict:
    tick = dict(zip(d.cik, d.ticker_2015))
    rows = []
    have = set(f.accession)
    src = dict(zip(f.accession, f.source_type))
    for e in scope["f2_missing_earnings_8k"]:
        rows.append({"gap_id": "F2", "category": "earnings_8k_backfilled", "cik": e["cik"], "ticker_2015": tick.get(e["cik"]), "accession": e["accession"],
                     "detail": f"{e['note']}; in raw/ as {src.get(e['accession'])} since the edgar-v0.4 backfill (ADR-0018)",
                     "in_raw": e["accession"] in have, "source": "audit F2 (items other than 2.02)"})
    f2_ok = [r for r in rows if r["in_raw"] and src.get(r["accession"]) == "8-K-earnings"]
    # the named filings of a company the audit run held are absent by design (ADR-0017 D2): such a failure holds that company
    held_audit = set(auditrun.current().held)
    f2_miss = [r for r in rows if r not in f2_ok]
    gates.record("D9.f2_accessions_present", len(scope["f2_missing_earnings_8k"]) == exp["f2_accessions"] == len(f2_ok),
                 f"{exp['f2_accessions']} accessions, all in raw/ as 8-K-earnings", f"{len(rows)} listed, {len(f2_ok)} present as 8-K-earnings",
                 detail="; ".join(r["accession"] for r in f2_miss),
                 held=by_cik((r["cik"] if r["cik"] in held_audit else None, r["accession"]) for r in f2_miss)
                 if len(scope["f2_missing_earnings_8k"]) == exp["f2_accessions"] else None)
    dish = d[d.ticker_2015 == "DISH"]
    if len(dish):
        dish = dish.iloc[0]
        rows.append({"gap_id": "F2-DISH", "category": "no_earnings_8k", "cik": dish.cik, "ticker_2015": "DISH", "accession": "",
                     "detail": f"earnings_8k_available=False; {int(dish.n_8k)} 8-K-2.02 in raw/ in ten years (audit F2)", "in_raw": False, "source": "audit F2"})
    with open(auditrun.current().files["f2_sweep"], newline="") as fh:
        sweep = list(csv.DictReader(fh))
    aal = [r for r in sweep if r["ticker"] == "AAL" and re.search(r"investor relations update|investor update", r["opening_text"], re.I)]
    for r in sorted(aal, key=lambda r: r["filing_date"]):
        rows.append({"gap_id": "F2-AAL", "category": "ir_update_8k_backfilled", "cik": "0000006201", "ticker_2015": "AAL", "accession": r["accession"],
                     "detail": f"Item {r['items']} Investor Relations Update filed {r['filing_date']} (guidance, not an earnings release); "
                               f"in raw/ as {src.get(r['accession'])} (ADR-0018)",
                     "in_raw": r["accession"] in have, "source": "audit F2 sweep"})
    aal_ok = [r for r in aal if src.get(r["accession"]) == "8-K-guidance"]
    gates.record("D9.aal_ir_updates_present", len(aal) == exp["aal_ir_update_8ks"] == len(aal_ok), f"{exp['aal_ir_update_8ks']}, all in raw/ as 8-K-guidance",
                 f"{len(aal)} found, {len(aal_ok)} present as 8-K-guidance", detail="; ".join(r["accession"] for r in aal if r not in aal_ok),
                 held={"0000006201": "AAL held by the audit run"} if "0000006201" in held_audit and len(aal) == exp["aal_ir_update_8ks"] else None)
    out = f[(~f.in_scope)]
    for r in out.itertuples():
        rows.append({"gap_id": "F6-YHOO", "category": "yhoo_truncation", "cik": r.cik, "ticker_2015": "YHOO", "accession": r.accession,
                     "detail": f"{r.form} filed {r.filing_date} is after valid_until 2017-04-18 (Altaba); in_scope=false, kept in filings, excluded from stage B",
                     "in_raw": True, "source": "audit F6"})
    q = fin[(fin.period_type == "Q") & (fin.period_status == "ok") & (fin.revenue_first_filed_date >= dt.date(2016, 1, 1))]
    unres = d[d.gm_unresolvable_overall.fillna(False).astype(bool)]
    for r in unres.sort_values("ticker_2015").itertuples():
        g = q[q.cik == r.cik]
        rs = g.gm_reason.dropna().value_counts().to_dict()
        rows.append({"gap_id": "F3", "category": "gross_margin_unresolvable", "cik": r.cik, "ticker_2015": r.ticker_2015, "accession": "",
                     "detail": f"gm_resolvable={r.gm_resolvable:.3f} of {len(g)} quarters; reasons {json.dumps(rs, sort_keys=True)}", "in_raw": True, "source": "stage C"})
    # audit F3's list is of the 50; a company that is held is not in this run and not compared
    top = d[d.universe_source == "top50_2015"]
    exp_set = set(scope["expected_gm_unresolvable_overall"]) & set(top.ticker_2015)
    got = set(unres[unres.cik.isin(top.cik)].ticker_2015)
    diff = {"expected_not_found": sorted(exp_set - got), "found_not_expected": sorted(got - exp_set)}
    for t_ in diff["expected_not_found"] + diff["found_not_expected"]:
        r = d[d.ticker_2015 == t_].iloc[0]
        rows.append({"gap_id": "F3-DIFF", "category": "gm_unresolvable_set_differs_from_audit", "cik": r.cik, "ticker_2015": t_, "accession": "",
                     "detail": f"audit list says {'unresolvable' if t_ in exp_set else 'resolvable'}; stage C gm_resolvable={r.gm_resolvable:.3f}", "in_raw": True, "source": "stage C vs audit F3"})
    for r in fin[fin.revenue_concept_suspect].itertuples():
        rows.append({"gap_id": "C1-SUSPECT", "category": "revenue_priority_rule_picked_partial_concept", "cik": r.cik, "ticker_2015": tick[r.cik], "accession": r.revenue_first_accn,
                     "detail": f"{r.period_type} {r.period_end}: chosen {r.revenue_concept}={r.revenue_first_reported:,.0f}; another revenue concept in the same accession is {r.revenue_alt_ratio:.1f}x larger; row excluded from as_of()",
                     "in_raw": True, "source": "stage C"})
    _csv(run.qc / "known_gaps.csv", rows)
    return {"known_gaps_rows": len(rows), "gm_set_difference": diff, "n_gm_unresolvable": int(len(unres))}


# ------------------------------------------------------------------------------------------------- capex (ADR-0044)
def capex_gates(run: RunDir, gates: Gates, d: pd.DataFrame, fin: pd.DataFrame) -> dict:
    """G1 coverage and G2 unresolvable share (ADR-0044 item 7), both uncontained: a failure stops the run. Evidence in qc/capex_*."""
    tick = dict(zip(d.cik, d.ticker_2015))
    win = dt.date(2016, 1, 1)
    fin = fin.assign(ticker=fin.cik.map(tick))
    # G1: among the companies with an FY revenue row, those with a resolved FY capex value first filed from 2016
    fy = fin[fin.period_type == "FY"]
    den = sorted(set(fy.cik))
    in_win = np.array([x is not None and not pd.isna(x) and x >= win for x in fy.capex_first_filed_date], dtype=bool)
    hit = fy[(fy.capex_status == "resolved").to_numpy() & in_win]
    num = sorted(set(hit.cik))
    share1 = len(num) / len(den) if den else 0.0
    missing = sorted(tick.get(c, c) for c in set(den) - set(num))
    jdump_obj = {"numerator": len(num), "denominator": len(den), "share": round(share1, 4),
                 "min_share": capex.G1_MIN_COVERAGE_SHARE, "survey_reference": capex.SURVEY_REFERENCE, "companies_without": missing}
    (run.qc / "capex_g1_coverage.json").write_text(json.dumps(jdump_obj, indent=1) + "\n")
    gates.record("CAPEX.G1_fy_coverage_share", share1 >= capex.G1_MIN_COVERAGE_SHARE, f">= {capex.G1_MIN_COVERAGE_SHARE}",
                 round(share1, 4), detail=f"{len(num)} of {len(den)} companies with an FY revenue row; survey: {capex.SURVEY_REFERENCE}")
    # G2: the counted reasons among the ok periods first filed from 2016 that have a capex fact
    ok = fin[(fin.period_status == "ok").to_numpy() & np.array([x >= win for x in fin.revenue_first_filed_date], dtype=bool)]
    with_fact = ok[(ok.capex_status == "resolved") | (ok.capex_reason.notna() & (ok.capex_reason != capex.NO_CONCEPT))]
    counted = with_fact[with_fact.capex_reason.isin(capex.UNRESOLVABLE_COUNTED)]
    share2 = len(counted) / len(with_fact) if len(with_fact) else 0.0
    reasons = ok.assign(reason=ok.capex_reason.fillna(ok.capex_status)).groupby(["period_type", "reason"]).size().reset_index(name="n")
    _csv(run.qc / "capex_reasons.csv", reasons.to_dict("records"))
    unres = ok[ok.capex_reason.isin(capex.UNRESOLVABLE_COUNTED + (capex.PART_MISSING,))]
    _csv(run.qc / "capex_unresolvable_periods.csv",
         unres[["ticker", "cik", "period_type", "period_start", "period_end", "capex_reason"]].to_dict("records") or [{"ticker": ""}])
    sus = ok[ok.capex_concept_suspect.astype(bool)]
    _csv(run.qc / "capex_suspect_periods.csv",
         sus[["ticker", "cik", "period_type", "period_end", "capex_concept", "capex_first_reported", "capex_first_accn"]]
         .to_dict("records") or [{"ticker": ""}])
    gates.record("CAPEX.G2_unresolvable_share", share2 <= capex.G2_MAX_UNRESOLVABLE_SHARE, f"<= {capex.G2_MAX_UNRESOLVABLE_SHARE}",
                 round(share2, 4), detail=f"{len(counted)} of {len(with_fact)} ok periods with a capex fact (from 2016); "
                                           f"ytd_part_missing {int((with_fact.capex_reason == capex.PART_MISSING).sum())} reported, not counted")
    gates.record("CAPEX.suspect_periods", True, "evidence", int(len(sus)), detail=f"{sus.cik.nunique()} companies; qc/capex_suspect_periods.csv",
                 kind="evidence")
    return {"g1_numerator": len(num), "g1_denominator": len(den), "g1_share": round(share1, 4),
            "g2_counted": int(len(counted)), "g2_denominator": int(len(with_fact)), "g2_share": round(share2, 4),
            "ytd_part_missing": int((with_fact.capex_reason == capex.PART_MISSING).sum()),
            "suspect_periods": int(len(sus)), "suspect_companies": int(sus.cik.nunique())}
