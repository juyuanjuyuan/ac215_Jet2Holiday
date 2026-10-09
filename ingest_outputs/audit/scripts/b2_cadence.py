"""Phase B2 — cadence checks on stored filings (inventory metadata only; no bucket reads)."""
import csv
import json
from collections import Counter, defaultdict
from datetime import date, timedelta

from common import AUDIT, ROOT, load_inventory

raw = [r for r in load_inventory() if r["prefix"] == "raw" and r["source_type"] in ("10-K", "10-Q", "8-K-2.02")]
uni = {r["cik"]: r for r in csv.DictReader(open(f"{ROOT}/data/universe/universe.csv")) if r["included"] == "true"}
label = {r["cik"]: r["ticker"] for r in csv.DictReader(open(f"{ROOT}/data/universe/universe_ingest.csv"))}
RUN_DATE = date(2026, 9, 29)


def d(s):
    y, m, dd = map(int, s.split("-")); return date(y, m, dd)


by = defaultdict(list)
for r in raw:
    by[r["cik"]].append(r)
flags = []          # (ticker, check, detail)
per_co = []
eightk_close = []   # 8-Ks within 45 days after another
for cik in sorted(label, key=lambda c: label[c]):
    t = label[cik]; u = uni[cik]
    rs = by[cik]
    per = sorted([r for r in rs if r["source_type"] in ("10-K", "10-Q")], key=lambda r: (r["report_date"], r["filing_date"]))
    ks = [r for r in per if r["source_type"] == "10-K"]
    e8 = sorted([r for r in rs if r["source_type"] == "8-K-2.02"], key=lambda r: (r["filing_date"], r["accession"]))
    # --- periodic gaps
    gaps = []
    for a, b in zip(per, per[1:]):
        g = (d(b["report_date"]) - d(a["report_date"])).days
        if g > 130:
            gaps.append((a["report_date"], b["report_date"], g)); flags.append((t, "periodic_gap>130d", f"{a['source_type']} {a['report_date']} -> {b['source_type']} {b['report_date']} = {g}d"))
        if g < 60:
            flags.append((t, "periodic_gap<60d(dup/odd)", f"{a['source_type']} {a['report_date']} -> {b['source_type']} {b['report_date']} = {g}d"))
    # --- one 10-K per fiscal year: consecutive 10-K spacing
    kgaps = []
    for a, b in zip(ks, ks[1:]):
        g = (d(b["report_date"]) - d(a["report_date"])).days
        if not (350 <= g <= 380):
            kgaps.append((a["report_date"], b["report_date"], g)); flags.append((t, "10K_spacing_outside_350-380d", f"{a['report_date']} -> {b['report_date']} = {g}d"))
    # --- 10-Q count between consecutive 10-Ks (a fiscal year = 1 x 10-K + 3 x 10-Q); segment before first 10-K and after last are partial
    seg = 0; segs = []
    for r in per:
        if r["source_type"] == "10-Q":
            seg += 1
        else:
            segs.append((r["report_date"], seg)); seg = 0
    for rd, n in segs[1:]:
        if n != 3:
            flags.append((t, "10Qs_between_10Ks_ne_3", f"10-K {rd}: {n} 10-Qs since previous 10-K"))
    if segs and segs[0][1] > 3:
        flags.append((t, "10Qs_before_first_10K_gt_3", f"{segs[0]}"))
    if seg > 3:
        flags.append((t, "10Qs_after_last_10K_gt_3", f"{seg}"))
    # --- 8-K cadence
    eg = []
    prev = None
    for r in e8:
        if prev is not None:
            g = (d(r["filing_date"]) - d(prev["filing_date"])).days
            if g > 130:
                eg.append((prev["filing_date"], r["filing_date"], g)); flags.append((t, "8K202_gap>130d", f"{prev['filing_date']} -> {r['filing_date']} = {g}d"))
            if g <= 45:
                eightk_close.append([t, r["accession"], r["filing_date"], prev["accession"], prev["filing_date"], g, r["items"]])
        prev = r
    first_any = min((r["filing_date"] for r in rs), default="")
    last_any = max((r["filing_date"] for r in rs), default="")
    # head/tail gaps for 8-Ks
    end_ref = u["last_10k_10q"] if u["last_10k_10q"] != "NA" else last_any
    head_gap = (d(e8[0]["filing_date"]) - d("2016-01-01")).days if e8 else None
    tail_gap = (d(end_ref) - d(e8[-1]["filing_date"])).days if e8 else None
    if head_gap is not None and head_gap > 130: flags.append((t, "8K202_head_gap>130d", f"2016-01-01 -> {e8[0]['filing_date']} = {head_gap}d"))
    if tail_gap is not None and tail_gap > 130: flags.append((t, "8K202_tail_gap>130d", f"last 2.02 {e8[-1]['filing_date']} vs last 10-K/Q {end_ref} = {tail_gap}d"))
    # --- Jan-Apr 2016
    jan_apr = [r for r in rs if "2016-01-01" <= r["filing_date"] <= "2016-04-30"]
    first_pc = per and min(r["filing_date"] for r in per)
    exp_first = u["first_10k_10q_since_2016"]
    jan_apr_ok = bool(jan_apr) or (exp_first != "NA" and exp_first > "2016-04-30")
    if not jan_apr_ok:
        flags.append((t, "no_filing_Jan-Apr_2016", f"universe first_10k_10q={exp_first}"))
    # --- vs universe.csv
    last_pc = max((r["filing_date"] for r in per), default="")
    if first_pc != exp_first: flags.append((t, "first_10K10Q_ne_universe", f"stored {first_pc} vs universe {exp_first}"))
    if last_pc != u["last_10k_10q"]: flags.append((t, "last_10K10Q_ne_universe", f"stored {last_pc} vs universe {u['last_10k_10q']}"))
    stopped = u["stopped_sec_reporting_date"]
    if stopped != "NA" and last_any > stopped: flags.append((t, "stored_filing_after_stopped_date", f"last stored {last_any} > stopped {stopped}"))
    per_co.append({"ticker": t, "cik": cik, "n_10K": len(ks), "n_10Q": len(per) - len(ks), "n_8K202": len(e8), "first_filing": first_any, "last_filing": last_any,
                   "first_10K10Q": first_pc, "universe_first": exp_first, "last_10K10Q": last_pc, "universe_last": u["last_10k_10q"], "stopped": stopped,
                   "8K202_first": e8[0]["filing_date"] if e8 else "", "8K202_last": e8[-1]["filing_date"] if e8 else "",
                   "n_8K_within45d_of_prior": sum(1 for x in eightk_close if x[0] == t), "n_8K_gap>130": len(eg),
                   "8K_per_year_2016-2025": round(len([r for r in e8 if "2016" <= r["filing_date"][:4] <= "2025"]) / 10, 2),
                   "jan_apr_2016_filings": len(jan_apr), "periodic_gaps>130": len(gaps)})
with open(f"{AUDIT}/b2_cadence_flags.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["ticker", "check", "detail"]); w.writerows(flags)
with open(f"{AUDIT}/b2_cadence_by_company.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(per_co[0])); w.writeheader(); w.writerows(per_co)
with open(f"{AUDIT}/b2_8k_within45d.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["ticker", "accession", "filing_date", "prior_accession", "prior_filing_date", "days_after_prior", "items"]); w.writerows(eightk_close)
print("flags:", len(flags), dict(Counter(x[1] for x in flags)))
print("8-Ks within 45d after another 2.02:", len(eightk_close), "across", len({x[0] for x in eightk_close}), "companies")
for t, c, det in flags:
    if True:
        print(f"{t:6s} {c:32s} {det}")
print("--- 8-K per company per year (2016-2025):")
print(sorted([(p["8K_per_year_2016-2025"], p["ticker"], p["n_8K202"]) for p in per_co]))
