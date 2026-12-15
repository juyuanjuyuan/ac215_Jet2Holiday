"""Build docs/report/numbers.md (M5-05.7): every number the video, the blog and the booth may quote, read from committed run records.

    python3 docs/report/build_numbers.py            # writes docs/report/numbers.md
    python3 docs/report/build_numbers.py --check    # exits 1 if numbers.md is not what the run records give

Standard library only. Each row names its source file; the commit column is the last commit that changed that file (empty when the
file is not committed yet). Intervals are company-clustered bootstrap 95% intervals unless the row says otherwise.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "docs" / "report" / "numbers.md"
MIN_CELL = 30  # protocol section 4: a smaller cell shows counts only

ROWS: list[dict] = []


def j(rel: str) -> dict:
    return json.loads((REPO / rel).read_text())


def commit_of(rel: str) -> str:
    r = subprocess.run(["git", "-C", str(REPO), "log", "-1", "--format=%h", "--", rel], capture_output=True, text=True)
    return r.stdout.strip()


def row(section: str, rid: str, name: str, value, src: str, n=None, ci=None, nd: int = 3, signed: bool = False, unit: str = "",
        note: str = "") -> None:
    def f(x):
        if x is None:
            return ""
        if isinstance(x, str):
            return x
        if isinstance(x, int):
            return f"{x:,}"
        d = Decimal(str(x)).quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP)  # half up, as the earlier reports round
        if d == 0:
            d = abs(d) if Decimal(str(x)) >= 0 else abs(d).copy_negate()  # keep the sign of a value that rounds to 0
        t = f"{d:.{nd}f}"
        return ("+" + t if signed and not t.startswith("-") else t)
    ROWS.append({"section": section, "id": rid, "name": name, "value": f(value) + unit,
                 "interval": f"[{f(ci[0])}, {f(ci[1])}]" if ci else "", "n": f"{n:,}" if isinstance(n, int) else (n or ""),
                 "source": src, "note": note})


def tri(v):
    """[estimate, low, high] -> (estimate, (low, high))."""
    return v[0], (v[1], v[2])


# ---- data ---------------------------------------------------------------------------------------------------------------------------

def data_rows() -> None:
    s = "Data"
    uni = "data/universe/universe_ingest_all.csv"
    with open(REPO / uni) as fh:
        n_uni = sum(1 for _ in csv.DictReader(fh))
    row(s, "D1", "Companies in the universe (50 largest Nasdaq at 2015-12-31 + 300 drawn by the D25 rule, ADR-0020)", n_uni, uni)
    man = "docs/evidence/ms5/prospective/manifest/run.json"
    lab = j(man)["labels"]
    row(s, "D2", "Cut-off label run (weekly run of 2026-12-07): its id", lab.get("label_run_id", "labels_20261207_r1"), man, nd=0)
    c = j(man)["counts"]
    row(s, "D3", "Held-out rows in the cut-off label run (claims issued from 2025-01-01, all families)", c["heldout_rows"], man)


# ---- preprocessing checks (M4-02.4 rerun on the frozen label run's inputs) ----------------------------------------------------------

def preprocessing_rows() -> None:
    s = "Extraction checks (automated only, no accuracy; M4-02.4 on the inputs of labels_20261123_r2)"
    src = "docs/evidence/ms4/preprocessing_labels_r2/checks.json"
    t = j(src)["totals"]
    for period, label, ids in (("development", "development (t0 before 2025)", ("E1", "E2", "E3", "E4")),
                               ("heldout_period", "held-out period (t0 from 2025)", ("E5", "E6", "E7", "E8"))):
        x = t[period]
        row(s, ids[0], f"Extracted records, {label}", x["records"], src, note=f"{x['filings_with_records']:,} filings with records")
        row(s, ids[1], f"Records that pass the schema, {label}", x["schema_ok"], src, n=x["records"])
        row(s, ids[2], f"Records whose quote is found in the filing's sentences, {label}", x["grounded"], src, n=x["records"])
        row(s, ids[3], f"Records added by the verifier call (the others were kept or fixed from the extraction call), {label}", x["origin_added"], src,
            n=x["records"], note=f"kept {x['origin_kept']:,}, fixed {x['origin_fixed']:,}")


# ---- M4-02 held-out (frozen 2026-11-24) -------------------------------------------------------------------------------------------

def m402_rows() -> None:
    s = "M4-02 held-out test (claims issued 2025-01-01 to the cut-off 2026-10-29; revenue level and YoY; one attempt per candidate)"
    src = "docs/evidence/ms4/heldout/a0/run.json"
    p = j(src)["metrics"]["main"]["pooled"]
    n = p["n"]
    row(s, "H1", "Claims scored (A0, the frozen t0 model)", n, src, note=f"{p['companies']} companies; {p['fulfilled']} fulfilled")
    row(s, "H2", "Share of held-out claims fulfilled", p["fulfilled"] / n, src, n=n, nd=3)
    v, ci = tri(p["candidate-b3.mae"])
    row(s, "H3", "A0 MAE minus guidance midpoint (B3), percentage points; negative = A0 better", v, src, n=n, ci=ci, nd=2, signed=True)
    v, ci = tri(p["candidate-b4.mae"])
    row(s, "H4", "A0 MAE minus prior surprise (B4), percentage points; negative = A0 better", v, src, n=n, ci=ci, nd=2, signed=True)
    v, ci = tri(p["candidate.coverage80"])
    row(s, "H5", "A0 80% interval: share of realized values inside (target 0.80)", v, src, n=n, ci=ci, nd=2)
    for yr, rid in (("2025", "H5a"), ("2026", "H5b")):
        q = j(src)["metrics"]["main"]["by_year"][yr]
        v, ci = tri(q["candidate.coverage80"])
        row(s, rid, f"A0 80% interval coverage, claims issued in {yr}", v, src, n=q["n"], ci=ci, nd=2)
    v, ci = tri(p["candidate.brier"])
    row(s, "H6", "A0 Brier of P(fulfilled) at t0 (lower is better)", v, src, n=n, ci=ci, nd=3)
    v, ci = tri(p["b2.brier"])
    row(s, "H7", "Development base rate (B2) Brier", v, src, n=n, ci=ci, nd=3)
    v, ci = tri(p["candidate-b2.brier"])
    row(s, "H8", "A0 Brier minus base rate (B2); positive = A0 worse", v, src, n=n, ci=ci, nd=3, signed=True,
        note="A0's probability is not better than the base rate")
    lc = j(src)["metrics"]["llm_common"]["pooled"]
    if "candidate-llm.mae" in lc:
        v, ci = tri(lc["candidate-llm.mae"])
        row(s, "H9", "A0 MAE minus gpt-oss-120b MAE, percentage points (claims the LLM answered validly)", v, src, n=lc["n"], ci=ci, nd=2,
            signed=True)
    if "candidate-llm.brier" in lc:
        v, ci = tri(lc["candidate-llm.brier"])
        row(s, "H10", "A0 Brier minus gpt-oss-120b Brier", v, src, n=lc["n"], ci=ci, nd=3, signed=True)

    src = "docs/evidence/ms4/heldout/b2/run.json"
    pts = j(src)["metrics"]["points"]
    for i, (pt, label) in enumerate([("t0", "at t0"), ("90", "90 days before the release"), ("30", "30 days before the release"),
                                     ("7", "7 days before the release")]):
        q = pts[pt]
        v, ci = tri(q["B2p"]["d_vs_b0"])
        row(s, f"H{11 + i}", f"Served dynamic model (B2p) Brier minus base rate (B0), {label}; negative = better", v, src,
            n=q["n_claims"], ci=ci, nd=3, signed=True)
    src = "docs/evidence/ms4/heldout/analyst/run.json"
    h = j(src)["metrics"]["headline_adr_0041"]
    v, ci = tri(h["B2p - consensus-only"])
    row(s, "H15", "B2p Brier minus the consensus-only model, 30 days, claims with a consensus (ADR-0041)", v, src, n=h["n_claims"], ci=ci,
        nd=3, signed=True, note="not better than the analysts' consensus")
    v, ci = tri(h["B2 - consensus-only"])
    row(s, "H16", "B2 (with consensus features) Brier minus the consensus-only model, 30 days", v, src, n=h["n_claims"], ci=ci, nd=3,
        signed=True)


# ---- M4-15 held-out (family bundle, frozen 2026-11-30) ----------------------------------------------------------------------------

def m415_rows() -> None:
    s = "M4-15 held-out test of the served family bundle (unified TabPFN 3.5, at t0, against each family's base rate B0)"
    src = "docs/evidence/ms4/heldout_m415/unified/run.json"
    m = j(src)["metrics"]
    p = m["pooled"]
    v, ci = tri(p["model_minus_b0 [mean, 95% low, high]"])
    row(s, "F1", "All families pooled: Brier minus B0; negative = better", v, src, n=p["n"], ci=ci, nd=3, signed=True,
        note=f"{p['companies']} companies")
    for i, fam in enumerate(["revenue", "gross_margin", "capex", "directional"]):
        q = m["by_family"].get(fam)
        if not q:
            continue
        v, ci = tri(q["model_minus_b0 [mean, 95% low, high]"])
        row(s, f"F{2 + i}", f"{fam.replace('_', ' ').capitalize()}: Brier minus B0", v, src, n=q["n"], ci=ci, nd=3, signed=True)


# ---- MS5 prospective set (frozen 2026-12-09) --------------------------------------------------------------------------------------

def prospective_rows() -> None:
    s = ("MS5 prospective set (held-out claims whose outcome was first reported after 2026-10-29 and before 2026-12-07; "
         "evaluated once, never merged into M4-02)")
    src = "docs/evidence/ms5/prospective/manifest/run.json"
    mm = j(src)["metrics"]
    row(s, "P1", "Held-out rows in the window, all families", mm["rows"], src, note=f"{mm['companies']} companies")
    a = "docs/evidence/ms5/prospective/a0/run.json"
    if not (REPO / a).exists():
        return
    p = j(a)["metrics"]["main"]["pooled"]
    n = p["n"]
    row(s, "P2", "Revenue claims scored (A0)", n, a, note=f"{p['companies']} companies; {p['fulfilled']} fulfilled")
    if n >= MIN_CELL:
        for rid, key, name, nd in [("P3", "candidate-b3.mae", "A0 MAE minus guidance midpoint (B3), percentage points", 2),
                                   ("P4", "candidate-b4.mae", "A0 MAE minus prior surprise (B4), percentage points", 2),
                                   ("P5", "candidate.coverage80", "A0 80% interval coverage", 2),
                                   ("P6", "candidate-b2.brier", "A0 Brier minus base rate (B2); positive = A0 worse", 3)]:
            v, ci = tri(p[key])
            row(s, rid, name, v, a, n=n, ci=ci, nd=nd, signed=key.startswith("candidate-"))
    llm = j(a)["metrics"]["llm"]
    row(s, "P7", "Prospective claims with a pinned gpt-oss-120b response", llm["matched_claims"], a, note="LLM baseline not reported")
    b = "docs/evidence/ms5/prospective/b2/run.json"
    if (REPO / b).exists():
        pts = j(b)["metrics"]["points"]
        for i, pt in enumerate(["t0", "90", "30", "7"]):
            q = pts.get(pt)
            if not q:
                continue
            if q["n_claims"] >= MIN_CELL:
                v, ci = tri(q["B2p"]["d_vs_b0"])
                row(s, f"P{8 + i}", f"B2p Brier minus base rate (B0) at {pt if pt == 't0' else pt + ' days'}", v, b, n=q["n_claims"], ci=ci,
                    nd=3, signed=True)
            else:
                row(s, f"P{8 + i}", f"B2p at {pt if pt == 't0' else pt + ' days'}: claims (below the minimum cell of 30, counts only)",
                    q["n_claims"], b)
    c = "docs/evidence/ms5/prospective/analyst/run.json"
    if (REPO / c).exists():
        h = j(c)["metrics"]["headline_adr_0041"]
        if h["n_claims"] >= MIN_CELL:
            v, ci = tri(h["B2p - consensus-only"])
            row(s, "P12", "B2p Brier minus the consensus-only model, 30 days, claims with a consensus", v, c, n=h["n_claims"], ci=ci, nd=3,
                signed=True)
        else:
            row(s, "P12", "Claims with a consensus at 30 days (below the minimum cell of 30, counts only)", h["n_claims"], c)
    u = "docs/evidence/ms5/prospective/unified/run.json"
    if (REPO / u).exists():
        m = j(u)["metrics"]
        p = m["pooled"]
        if p["n"] >= MIN_CELL:
            v, ci = tri(p["model_minus_b0 [mean, 95% low, high]"])
            row(s, "P13", "Family bundle, all families pooled: Brier minus B0", v, u, n=p["n"], ci=ci, nd=3, signed=True)
        else:
            row(s, "P13", "Family bundle: claims scored (below the minimum cell of 30, counts only)", p["n"], u)
        for i, (fam, q) in enumerate(sorted(m["by_family"].items())):
            if q["n"] >= MIN_CELL:
                v, ci = tri(q["model_minus_b0 [mean, 95% low, high]"])
                row(s, f"P{14 + i}", f"Family bundle: {fam.replace('_', ' ')}, Brier minus B0", v, u, n=q["n"], ci=ci, nd=3, signed=True)
            else:
                row(s, f"P{14 + i}", f"Family bundle: {fam.replace('_', ' ')} claims scored (below the minimum cell of 30, counts only)",
                    q["n"], u)


# ---- pooled view (M5-05.3) ----------------------------------------------------------------------------------------------------------

def pooled_rows() -> None:
    src = "docs/evidence/ms5/pooled/pooled.json"
    if not (REPO / src).exists():
        return
    s = ("POOLED: M4-02 held-out test + MS5 prospective set (disjoint claims; `scripts/pool_heldout.py`). Quote it only next to its two "
         "parts (H and P rows)")
    d = j(src)
    p, pn = d["a0"]["pooled"], d["a0"]["parts_n"]
    parts = f"{pn['m4_02']} M4-02 + {pn['ms5_prospective']} prospective"
    row(s, "Q1", "Pooled: revenue claims scored (A0)", p["n"], src, note=f"{parts}; {p['companies']} companies")
    for rid, key, name, nd in [("Q2", "candidate-b3.mae", "Pooled: A0 MAE minus guidance midpoint (B3), percentage points", 2),
                               ("Q3", "candidate-b4.mae", "Pooled: A0 MAE minus prior surprise (B4), percentage points", 2),
                               ("Q4", "candidate.coverage80", "Pooled: A0 80% interval coverage", 2),
                               ("Q5", "candidate-b2.brier", "Pooled: A0 Brier minus base rate (B2); positive = A0 worse", 3)]:
        v, ci = tri(p[key])
        row(s, rid, name, v, src, n=p["n"], ci=ci, nd=nd, signed=key.startswith("candidate-"), note=parts)
    for i, pt in enumerate(["t0", "90", "30", "7"]):
        q, bn = d["b2"]["points"][pt], d["b2"]["parts_n"]
        v, ci = tri(q["B2p"]["d_vs_b0"])
        row(s, f"Q{6 + i}", f"Pooled: B2p Brier minus base rate (B0) at {pt if pt == 't0' else pt + ' days'}", v, src, n=q["n_claims"],
            ci=ci, nd=3, signed=True, note=f"{bn['m4_02'][pt]} M4-02 + {bn['ms5_prospective'][pt]} prospective")


# ---- selection (M4-03, development) -----------------------------------------------------------------------------------------------

def selection_rows() -> None:
    s = "Selection bias (M4-03, development revenue claims; the development rows did not change through the cut-off run)"
    src = "docs/evidence/ms4/m4-03_selection/summary.csv"
    with open(REPO / src) as fh:
        r = next(r for r in csv.DictReader(fh) if r["family"] == "revenue")
    f = float
    row(s, "S1", "Revenue claims in the population (tier >= 1, development)", int(r["rows_N"]), src, note=f"{r['companies']} companies")
    row(s, "S2", "Share of them scored", f(r["coverage"]), src, n=int(r["rows_N"]), nd=3)
    row(s, "S3", "Naive fulfilment rate (scored claims; Wilson interval)", f(r["naive"]), src, n=int(r["scored_n"]),
        ci=(f(r["naive_low"]), f(r["naive_high"])), nd=3)
    row(s, "S4", "IPW fulfilment rate, logistic (missing at random given the observed fields)", f(r["ipw_logistic"]), src,
        n=int(r["checkable_rows"]), ci=(f(r["ipw_logistic_low"]), f(r["ipw_logistic_high"])), nd=3)
    row(s, "S5", "Worst-case bounds on the fulfilment rate, all claims (no assumption)", None, src, n=int(r["rows_N"]),
        ci=(f(r["manski_low"]), f(r["manski_high"])), nd=3)
    src = "docs/evidence/ms4/m4-03_selection/ladder.csv"
    with open(REPO / src) as fh:
        for t in csv.DictReader(fh):
            if t["family"] != "revenue":
                continue
            row(s, f"S{5 + int(t['tier'])}", f"Fulfilment rate of tier-{t['tier']} claims (the ladder; tier 3 = most specific)", f(t["rate"]),
                src, n=int(t["scored"]), ci=(f(t["low"]), f(t["high"])), nd=3)
    # M5-05.4: the same tables once on the held-out claims (protocol ms5_selection_v1, one attempt)
    s = "Selection bias on the held-out claims (M5-05.4, protocol ms5_selection_v1; revenue, issued from 2025-01-01, outcomes to 2026-12-07)"
    src = "docs/evidence/ms5/selection/heldout/run.json"
    h = j(src)["metrics"]["summary"][0]
    row(s, "S9", "Held-out revenue claims in the population (tier >= 1)", int(h["rows_N"]), src, note=f"{h['companies']} companies")
    row(s, "S10", "Share of them scored", h["coverage"], src, n=int(h["rows_N"]), nd=3)
    row(s, "S11", "Share that this method cannot verify", h["unverifiable_share"], src, n=int(h["rows_N"]), nd=3)
    row(s, "S12", "Naive fulfilment rate (scored claims; Wilson interval)", h["naive"], src, n=int(h["scored_n"]),
        ci=(h["naive_low"], h["naive_high"]), nd=3)
    row(s, "S13", "IPW fulfilment rate, logistic (missing at random given the observed fields)", h["ipw_logistic"], src,
        n=int(h["checkable_rows"]), ci=(h["ipw_logistic_low"], h["ipw_logistic_high"]), nd=3,
        note=f"{int(h['data_missing'])} checkable claims without an outcome, so IPW is close to naive")
    row(s, "S14", "Worst-case bounds on the fulfilment rate, all claims (no assumption)", None, src, n=int(h["rows_N"]),
        ci=(h["manski_low"], h["manski_high"]), nd=3)


# ---- trading test (M4-04, owner juyuanjuyuan; ADR-0031 go; every variant ran once on its held-out rows) -------------------------------

def trading_rows() -> None:
    s = ("Trading test (M4-04; held-out claims, prices to 2026-09-30; Test 1 errors clustered by company, Test 2 Newey-West with 5 lags; "
         "not investment advice)")
    src = "docs/evidence/ms4/trading/tests/results_heldout.json"
    r = j(src)["registered"]
    t1 = r["test1"]["V1"]
    pts = 10  # b is the change in the 3-day CAR from p = 0 to p = 1, as a fraction; x 10 = percentage points per 0.1 of p

    def slope(rid, name, b, n, srcf, note=""):
        row(s, rid, name, b["coef"] * pts, srcf, n=n, ci=(b["ci95"][0] * pts, b["ci95"][1] * pts), nd=2, signed=True, note=note)

    slope("T1", "Test 1 (V1): 3-day abnormal return per 0.1 higher probability, percentage points (A0, revenue)", t1["b"], t1["claims"], src,
          note=f"{t1['events']} events, {t1['companies']} companies; p = {t1['b']['p_value']:.2f}")
    t1m = r["test1"]["V2"]
    slope("T2", "Test 1 (V2): the same with market-adjusted returns", t1m["b"], t1m["claims"], src)
    t2 = r["test2"]
    days = t2["portfolio"]["days"]
    held = t2["positions"]["held"]
    for rid, v, k, name in (("T3", "V1", "gross", "Test 2 (V1): long-short alpha, % a year, before costs (FF3 + momentum)"),
                            ("T4", "V1", "net_10bps", "Test 2 (V1): the same net of 10 bps a side"),
                            ("T5", "V3", "net_25bps", "Test 2 (V3): net of 25 bps a side"),
                            ("T6", "V4", "gross", "Test 2 (V4): alpha on FF5 + momentum, before costs"),
                            ("T7", "V4", "net_10bps", "Test 2 (V4): FF5 + momentum, net of 10 bps a side")):
        a = t2[v][k]["alpha_annual"]
        row(s, rid, name, a["coef"] * 100, src, n=f"{days} days", ci=(a["ci95"][0] * 100, a["ci95"][1] * 100), nd=1, signed=True,
            note=f"{held['long']} long, {held['short']} short positions" if rid == "T3" else "")
    src = "docs/evidence/ms4/trading/tests/results_heldout_families.json"
    f = j(src)
    o = f["pooled"]["one_sort"]
    row(s, "T8", "V5/V6: held-out claims of four families with M4-15's probability at t0", o["counts"]["claims"], src,
        note="revenue, gross margin, capex, directional")
    slope("T9", "Test 1 (V6a, four families, one sort): percentage points per 0.1 of p", o["test1"]["V1"]["b"], o["test1"]["V1"]["claims"], src)
    w = f["pooled"]["within_family"]
    slope("T10", "Test 1 (V6b, four families, within family): percentage points per 0.1 of p", w["test1"]["V1"]["b"],
          w["test1"]["V1"]["claims"], src)
    n_cis, n_excl = 0, 0
    for blk in list(f["families"].values()) + [o, w]:
        ests = [blk["test1"]["V1"]["b"]["ci95"], blk["test2"]["V1"]["gross"]["alpha_annual"]["ci95"]]
        for lo, hi in ests:
            n_cis += 1
            n_excl += int(lo > 0 or hi < 0)
    row(s, "T11", "V5/V6 held-out intervals (Test 1 and Test 2 per family and pooled) that exclude zero", f"{n_excl} of {n_cis}", src)


# ---- deployment (M5-01, juyuanjuyuan) ---------------------------------------------------------------------------------------------

def deployment_rows() -> None:
    s = "Deployment (M5-01 scaling demonstration on GKE, 2026-12-08; owner juyuanjuyuan)"
    src = "docs/evidence/ms5/scaling/20261208/summary.md"
    phases = {}
    for line in (REPO / src).read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 7 and cells[1].isdigit():
            phases[cells[0]] = cells
    req = sum(int(c[1]) for c in phases.values())
    err = sum(int(c[2]) for c in phases.values())
    row(s, "G1", "Requests during the scaling run (24 workers, 1 -> 4 -> 1 replicas)", req, src)
    row(s, "G2", "Failed requests during the scaling run (HTTP 502)", err, src, n=req)
    row(s, "G3", "Median latency with 1 replica, ms", float(phases["1 replica"][4]), src, n=int(phases["1 replica"][1]), nd=1)
    row(s, "G4", "Median latency with 4 replicas, ms", float(phases["4 replicas"][4]), src, n=int(phases["4 replicas"][1]), nd=1)


# ---- costs (M5-05.6): docs/report/costs.csv lists each recorded amount with the file that recorded it ----------------------------------

def cost_rows() -> None:
    s = ("Costs (USD; from the documents that recorded them, listed in docs/report/costs.csv; no figure is from the billing console; "
         "pilots and items with no recorded amount are left out)")
    led = "docs/report/costs.csv"
    with open(REPO / led, newline="") as fh:
        items = list(csv.DictReader(fh))
    total = {"llm": Decimal(0), "gcp": Decimal(0)}
    for it in items:
        text = (REPO / it["source"]).read_text()
        if it["quote"] not in text or it["usd"].replace(",", "") not in it["quote"].replace(",", ""):
            raise SystemExit(f"costs.csv {it['id']}: the quote or its amount is not in {it['source']}")
        nd = len(it["usd"].split(".")[1]) if "." in it["usd"] else 0
        row(s, it["id"], it["item"], float(it["usd"]), it["source"], nd=nd, note=it["basis"])
        total[it["group"]] += Decimal(it["usd"])
    n_llm = sum(it["group"] == "llm" for it in items)
    row(s, "C20", f"Sum of the {n_llm} LLM items above (list price; subscription quota, not money billed to the project)",
        float(total["llm"]), led, nd=2)
    row(s, "C21", f"Sum of the {len(items) - n_llm} GCP items above (estimates at list price)", float(total["gcp"]), led, nd=2)


# ---- blog example (M5-07.4): the weekly probability of two live claims, replayed by the served B2p (dynamic.history, ADR-0051) ----------

def blog_example_rows() -> None:
    src = "docs/evidence/ms5/blog_dynamic/api_capture.json"
    cap = j(src)
    s = ("Blog example (M5-07.4): weekly probability that FY2026 revenue guidance is met, replayed by the served B2p from the filings "
         f"public at each date (dynamic.history, not values shown at the time; ADR-0051); label run {cap['claims'][0]['label_run_id']}; "
         "two live claims whose guidance never changed")
    by = {c["ticker"]: c for c in cap["claims"]}

    def p(tk: str, day: str) -> float:
        return next(x[2] for x in by[tk]["history"] if x[0] == day)

    mkc, pega = by["MKC"], by["PEGA"]
    row(s, "X1", "McCormick (MKC): guided FY2026 net sales growth, low end", mkc["guidance"]["low"] / 100, src, nd=2,
        note=f"claim {mkc['claim_id']}, issued {mkc['t0_date']}")
    row(s, "X2", "McCormick (MKC): guided FY2026 net sales growth, high end", mkc["guidance"]["high"] / 100, src, nd=2)
    row(s, "X3", "MKC probability on the claim date (2026-01-22)", p("MKC", "2026-01-22"), src, nd=2)
    row(s, "X4", "MKC probability the week before its Q1 report (2026-03-26)", p("MKC", "2026-03-26"), src, nd=2)
    row(s, "X5", "MKC probability after its Q1 report, outlook reaffirmed (2026-04-02)", p("MKC", "2026-04-02"), src, nd=2)
    row(s, "X6", "MKC probability after its Q2 report, outlook reaffirmed (2026-06-25)", p("MKC", "2026-06-25"), src, nd=2)
    row(s, "X7", "MKC probability after its Q3 report, outlook reaffirmed (2026-10-01)", p("MKC", "2026-10-01"), src, nd=2)
    row(s, "X8", "Pegasystems (PEGA): guided FY2026 revenue, USD billion", pega["guidance"]["value"] / 1e9, src, nd=1,
        note=f"claim {pega['claim_id']}, issued {pega['t0_date']}")
    row(s, "X9", "PEGA probability on the claim date (2026-02-10)", p("PEGA", "2026-02-10"), src, nd=2)
    row(s, "X10", "PEGA probability the week before its Q1 report (2026-04-14)", p("PEGA", "2026-04-14"), src, nd=2)
    row(s, "X11", "PEGA probability after its Q1 report (2026-04-21)", p("PEGA", "2026-04-21"), src, nd=2)
    row(s, "X12", "PEGA probability after its Q2 report (2026-07-21)", p("PEGA", "2026-07-21"), src, nd=2)
    row(s, "X13", "PEGA probability after its Q3 report (2026-10-20)", p("PEGA", "2026-10-20"), src, nd=2)


def render() -> str:
    for f in (data_rows, preprocessing_rows, m402_rows, m415_rows, prospective_rows, pooled_rows, selection_rows, trading_rows, deployment_rows, cost_rows,
              blog_example_rows):
        f()
    out = ["# Numbers for the video, the blog and the booth (M5-05.7)", "",
           "Generated by `python3 docs/report/build_numbers.py` from committed run records; do not edit by hand. The video script, the "
           "blog and the booth card take numbers only from this table, and `python3 scripts/check_numbers.py <draft>` checks a draft "
           "against it.", "",
           "Rules: every number has its n; intervals are company-clustered bootstrap 95% intervals (S3: Wilson; S5: bounds; T: regression intervals, see that section; C: no intervals, amounts as recorded); a cell under "
           f"{MIN_CELL} scored claims gives counts only (`docs/experiments/ms5-final-protocol.md` section 4). Brier: lower is better. "
           "Not investment advice; a guidance miss is not an accusation of bad faith.", ""]
    sec = None
    for r in ROWS:
        if r["section"] != sec:
            sec = r["section"]
            out += ["", f"## {sec}", "", "| Id | Number | Value | 95% interval | n | Source | Commit | Note |", "|---|---|---|---|---|---|---|---|"]
        out.append(f"| {r['id']} | {r['name']} | {r['value']} | {r['interval']} | {r['n']} | `{r['source']}` | {commit_of(r['source'])} | "
                   f"{r['note']} |")
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="exit 1 if numbers.md differs from what the run records give")
    a = ap.parse_args()
    text = render()
    if a.check:
        same = OUT.exists() and OUT.read_text() == text
        print("numbers.md is current" if same else "numbers.md is stale: run python3 docs/report/build_numbers.py")
        return 0 if same else 1
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(REPO)}: {len(ROWS)} numbers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
