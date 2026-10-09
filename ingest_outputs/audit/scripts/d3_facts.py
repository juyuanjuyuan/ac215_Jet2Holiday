"""D3 — companyfacts coverage against each company's OWN stored 10-K/10-Q period ends. Re-streams the 50 companyfacts (183 MB)."""
import csv
import json
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import common
from common import AUDIT, ROOT, load_inventory

common.check_account()
inv = load_inventory()
raw = [r for r in inv if r["prefix"] == "raw"]
label = {r["cik"]: r["ticker"] for r in csv.DictReader(open(f"{ROOT}/data/universe/universe_ingest.csv"))}


def D(s):
    y, m, d = map(int, s[:10].split("-")); return date(y, m, d)


targets = defaultdict(lambda: {"annual": [], "qtr": []})   # cik -> period-end dates from OUR stored filings (report_date)
for r in raw:
    if r["source_type"] == "10-K": targets[r["cik"]]["annual"].append(r["report_date"])
    if r["source_type"] == "10-Q": targets[r["cik"]]["qtr"].append(r["report_date"])

REV = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet",
       "RevenuesNetOfInterestExpense", "SalesRevenueGoodsNet", "RegulatedAndUnregulatedOperatingRevenue", "SalesRevenueServicesNet", "RevenuesExcludingInterestAndDividends"]
COST = ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold", "CostOfServices", "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization", "CostOfPurchasedOilAndGas"]
GP = ["GrossProfit"]
INTEREST = re.compile(r"revenue|sales|grossprofit|costof|costsandexpenses", re.I)


# our stored periodic filings per CIK: accession -> (form, report_date, filing_date)
filings = defaultdict(dict)
for r in raw:
    if r["source_type"] in ("10-K", "10-Q"):
        filings[r["cik"]][r["accession"]] = (r["form"], r["report_date"], r["filing_date"])
PRIORITY = REV  # order = preference when several concepts cover the same filing


def work(r):
    cik = r["cik"]
    data = b"".join(common.stream(r["name"], generation=r["generation"]))
    j = json.loads(data)
    us = (j.get("facts") or {}).get("us-gaap", {})
    tot = filed = accn = 0
    for tax, cs in j["facts"].items():
        for c in cs.values():
            for arr in c["units"].values():
                for f in arr:
                    tot += 1; filed += bool(f.get("filed")); accn += bool(f.get("accn"))
    F = filings[cik]
    # per concept: accession -> {(dur_type, end)} plus filed dates
    by = {}
    span = {}
    for name in REV + COST + GP:
        c = us.get(name)
        if not c or "USD" not in c["units"]:
            continue
        d = defaultdict(set); filed_map = defaultdict(set); mn = mx = None; na = nq = 0
        for f in c["units"]["USD"]:
            if "start" not in f or "end" not in f:
                continue
            e, s_ = D(f["end"]), D(f["start"]); dd = (e - s_).days
            mn = e if mn is None or e < mn else mn; mx = e if mx is None or e > mx else mx
            typ = "A" if 350 <= dd <= 380 else ("Q" if 80 <= dd <= 100 else None)
            if typ:
                d[f.get("accn")].add((typ, e)); filed_map[f.get("accn")].add(f.get("filed"))
                na += typ == "A"; nq += typ == "Q"
        by[name] = (d, filed_map); span[name] = (mn.isoformat(), mx.isoformat(), na, nq)
    rows = []
    for acc, (form, rd, fd) in F.items():
        typ = "A" if form == "10-K" else "Q"; end = D(rd)
        def has(names, prior=False):
            hit = []
            for n in names:
                if n not in by: continue
                tgt = (end - timedelta(days=365)) if prior else end
                for (t2, e2) in by[n][0].get(acc, ()):
                    if t2 == typ and abs((e2 - tgt).days) <= (4 if not prior else 8):
                        hit.append(n); break
            return hit
        rv, rvp = has(REV), has(REV, True)
        gp, gpp = has(GP), has(GP, True)
        cs, csp = has(COST), has(COST, True)
        filed_ok = None
        for n in rv[:1]:
            filed_ok = by[n][1].get(acc) == {fd}
        rows.append({"accession": acc, "form": form, "report_date": rd, "filing_date": fd,
                     "rev_now": rv, "rev_prior": rvp, "gp_now": gp, "gp_prior": gpp, "cost_now": cs, "cost_prior": csp, "filed_eq_filing_date": filed_ok})
    return cik, {"entity": j.get("entityName"), "total_facts": tot, "with_filed": filed, "with_accn": accn, "span": span, "rows": rows,
                 "taxonomies": {k: len(v) for k, v in j["facts"].items()}}


cf = [r for r in raw if r["source_type"] == "companyfacts"]
with ThreadPoolExecutor(6) as ex:
    res = dict(ex.map(work, cf))

rows, per_filing = [], []
for cik in sorted(res, key=lambda c: label[c]):
    t = label[cik]; R = res[cik]; fr = R["rows"]; n = len(fr)
    rev_ok = [x for x in fr if x["rev_now"] and x["rev_prior"]]
    gm_ok = [x for x in fr if (x["gp_now"] and x["gp_prior"]) or (x["rev_now"] and x["cost_now"] and x["rev_prior"] and x["cost_prior"])]
    gp_ok = [x for x in fr if x["gp_now"] and x["gp_prior"]]
    rc_ok = [x for x in fr if x["rev_now"] and x["cost_now"] and x["rev_prior"] and x["cost_prior"]]
    def primary(x): return next((c for c in REV if c in x["rev_now"]), "")
    seq = [(x["filing_date"], primary(x)) for x in sorted(fr, key=lambda x: x["filing_date"]) if x["rev_now"]]
    changes = [(seq[i][0], seq[i - 1][1], seq[i][1]) for i in range(1, len(seq)) if seq[i][1] != seq[i - 1][1]]
    pre18 = {c for d, c in seq if d < "2018-01-01"}; post19 = {c for d, c in seq if d >= "2019-01-01"}
    all_concepts = sorted({c for d, c in seq})
    gm_conc = sorted({c for x in fr for c in (x["gp_now"] + x["cost_now"])})
    filed_chk = [x["filed_eq_filing_date"] for x in fr if x["filed_eq_filing_date"] is not None]
    rows.append({"ticker": t, "cik": cik, "entity": R["entity"], "n_10K": sum(1 for x in fr if x["form"] == "10-K"), "n_10Q": sum(1 for x in fr if x["form"] == "10-Q"),
                 "total_facts": R["total_facts"], "share_with_filed": round(R["with_filed"] / R["total_facts"], 5), "share_with_accn": round(R["with_accn"] / R["total_facts"], 5),
                 "revenue_concepts_and_end_span": ";".join(f"{c}[{v[0][:4]}-{v[1][:4]}]" for c, v in R["span"].items() if c in REV),
                 "gross_profit_span": "%s-%s" % (R["span"]["GrossProfit"][0][:4], R["span"]["GrossProfit"][1][:4]) if "GrossProfit" in R["span"] else "",
                 "cost_concepts_and_end_span": ";".join(f"{c}[{v[0][:4]}-{v[1][:4]}]" for c, v in R["span"].items() if c in COST),
                 "filings_with_revenue_now+prior_by_accn": f"{len(rev_ok)}/{n}", "filings_with_GrossProfit_now+prior": f"{len(gp_ok)}/{n}",
                 "filings_with_revenue&cost_now+prior": f"{len(rc_ok)}/{n}", "filings_gross_margin_derivable": f"{len(gm_ok)}/{n}",
                 "revenue_concepts_used_by_filing_time": ";".join(all_concepts), "primary_concept_switches(date,from,to)": json.dumps(changes),
                 "series_break_2018": bool(pre18 and post19 and not (pre18 & post19)), "facts_filed_eq_filing_date_share": round(sum(filed_chk) / len(filed_chk), 4) if filed_chk else "",
                 "revenue_resolvable": "Y" if len(rev_ok) / n >= 0.9 else "N", "gross_margin_resolvable": "Y" if len(gm_ok) / n >= 0.9 else "N",
                 "gm_route": ("GrossProfit" if len(gp_ok) / n >= 0.9 else ("Revenue-Cost" if len(gm_ok) / n >= 0.9 else "")),
                 "gm_concepts_seen": ";".join(gm_conc), "taxonomies": json.dumps(R["taxonomies"])})
    for x in fr:
        per_filing.append({"ticker": t, **{k: (";".join(v) if isinstance(v, list) else v) for k, v in x.items()}})
with open(f"{AUDIT}/companyfacts_coverage.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
with open(f"{AUDIT}/companyfacts_per_filing.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(per_filing[0])); w.writeheader(); w.writerows(per_filing)
from collections import Counter
print("revenue resolvable:", Counter(r["revenue_resolvable"] for r in rows), " GM resolvable:", Counter(r["gross_margin_resolvable"] for r in rows), " GM route:", Counter(r["gm_route"] for r in rows))
print("share filed min / accn min:", min(r["share_with_filed"] for r in rows), min(r["share_with_accn"] for r in rows))
print("2018 series break (no concept spans both eras):", [r["ticker"] for r in rows if r["series_break_2018"]])
print("filed==filing_date share min:", min(r["facts_filed_eq_filing_date_share"] for r in rows if r["facts_filed_eq_filing_date_share"] != ""))
for r in rows:
    if r["revenue_resolvable"] == "N" or r["gross_margin_resolvable"] == "N":
        print(f"{r['ticker']:6s} REV={r['revenue_resolvable']} {r['filings_with_revenue_now+prior_by_accn']} GM={r['gross_margin_resolvable']} GP {r['filings_with_GrossProfit_now+prior']} rev&cost {r['filings_with_revenue&cost_now+prior']} | cost concepts: {r['cost_concepts_and_end_span'][:110]}")
