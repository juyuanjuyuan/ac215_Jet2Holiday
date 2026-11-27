"""Markdown tables of docs/experiments/ms4-heldout.md (M4-02.9) from the run records in this directory. Reads only the records the
one attempt per candidate wrote (`<candidate>/run.json`, byte-identical to the ledger's `attempt_<n>.result.json`); reads no held-out
row and computes no new metric.

    python3 docs/evidence/ms4/heldout/tables.py            # prints the tables for every candidate that has run
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = [("candidate", "A0"), ("b1", "B1 always fulfilled"), ("b2", "B2 development base rate"), ("b3", "B3 guidance midpoint"),
          ("b4", "B4 prior surprise")]
VALUE = [("pinball", "Pinball"), ("mae", "MAE"), ("rmse", "RMSE"), ("coverage80", "80% cov."), ("width80", "Width")]
PROB = [("brier", "Brier"), ("ece", "ECE")]


def ci(v, nd=4, sign=False) -> str:
    """`est [lo, hi]` of a metric triple, or '' when the model has no such metric."""
    if not v:
        return ""
    f = f"{{:+.{nd}f}}" if sign else f"{{:.{nd}f}}"
    est, lo, hi = v
    return f"{f.format(est)} [{f.format(lo)}, {f.format(hi)}]"


def est(v, nd=4) -> str:
    return "" if not v else f"{v[0]:.{nd}f}"


def row(cells) -> str:
    return "| " + " | ".join(str(c) for c in cells) + " |"


def header(cols) -> list[str]:
    return [row(cols), row(["---"] * len(cols))]


def models_table(c: dict, models) -> list[str]:
    out = header(["Model", *[n for _, n in VALUE], *[n for _, n in PROB]])
    for key, name in models:
        out.append(row([name, *[ci(c.get(f"{key}.{m}")) for m, _ in VALUE], *[ci(c.get(f"{key}.{m}")) for m, _ in PROB]]))
    return out


def murphy_table(c: dict, models) -> list[str]:
    out = header(["Model", "Brier", "Reliability", "Resolution", "Uncertainty", "Within-bin"])
    for key, name in models:
        if c.get(f"{key}.brier"):
            out.append(row([name, *[est(c.get(f"{key}.{m}")) for m in ("brier", "reliability", "resolution", "uncertainty",
                                                                       "within_bin")]]))
    return out


def breakdown_table(main: dict) -> list[str]:
    out = header(["Cell", "n (value)", "Companies", "Fulfilled / withdrawn", "A0 pinball", "A0 MAE - B3", "A0 80% cov.",
                  "A0 Brier - B2"])
    cells = [("pooled", main["pooled"])]
    cells += [(f"kind `{k}`", v) for k, v in main["by_quantity"].items()]
    cells += [(f"issue year {k}", v) for k, v in main["by_year"].items()]
    names = {"original_50": "the 50", "added_300_weighted": "the 300, weighted by `inclusion_prob`",
             "all_350_unweighted": "the 350, unweighted (reference)"}
    cells += [(names[k], v) for k, v in main["by_company_group"].items()]
    for name, c in cells:
        counts = [name, f"{c['n']} ({c['n_value']})", c["companies"], f"{c['fulfilled']} / {c['withdrawn']}"]
        if "candidate.pinball" not in c:          # a sparse cell (fewer than 30 claims): counts only
            out.append(row([*counts, "counts only", "", "", ""]))
            continue
        out.append(row([*counts, ci(c["candidate.pinball"]), ci(c["candidate-b3.mae"], sign=True), ci(c["candidate.coverage80"]),
                        ci(c["candidate-b2.brier"], sign=True)]))
    return out


def reliability_table(rel: dict, models) -> list[str]:
    out = header(["Model", "Bin of p", "n", "Mean p", "Share fulfilled"])
    for key, name in models:
        for b in rel.get(key, []):
            out.append(row([name, f"{b['bin'][0]:.1f}-{b['bin'][1]:.1f}", b["n"], f"{b['mean_p']:.4f}", f"{b['share_fulfilled']:.4f}"]))
    return out


def llm_tables(m: dict) -> list[str]:
    out = []
    if "llm_common" in m:
        c = m["llm_common"]["pooled"]
        out += [f"Common set (claims A0 scores and the LLM answered validly): n = {c['n']}, {c['companies']} companies.", ""]
        out += header(["Model", "MAE", "RMSE", "Brier", "ECE"])
        for key, name in (("candidate", "A0"), ("llm", "gpt-oss-120b"), ("b2", "B2"), ("b3", "B3")):
            out.append(row([name, ci(c.get(f"{key}.mae")), ci(c.get(f"{key}.rmse")), ci(c.get(f"{key}.brier")), ci(c.get(f"{key}.ece"))]))
        out += ["", *header(["Paired difference (common set)", "Estimate [95%]"])]
        for k in ("candidate-llm.mae", "candidate-llm.brier", "candidate-b3.mae", "candidate-b2.brier"):
            out.append(row([f"`{k}`", ci(c.get(k), sign=True)]))
    if "llm_full" in m:
        f = m["llm_full"]["pooled"]
        out += ["", f"LLM full set (every scored claim it answered validly): n = {f['n']}, {f['companies']} companies.", ""]
        out += header(["Paired difference (full set)", "Estimate [95%]"])
        for k in ("llm-b3.mae", "llm-b2.brier"):
            out.append(row([f"`{k}`", ci(f.get(k), sign=True)]))
    return out


def quantile_model(r: dict) -> list[str]:
    m = r["metrics"]
    main = m["main"]
    out = [f"### `{r['candidate']}` attempt {r['attempt']} ({r['status']})", "", "Pooled, every model on the same claims:", ""]
    out += models_table(main["pooled"], MODELS)
    out += ["", "Paired differences, pooled:", "", *header(["Difference", "Estimate [95%]"])]
    for k in main["settings"]["pairs"]:
        out.append(row([f"`{k}`", ci(main["pooled"].get(k), sign=True)]))
    out += ["", "Breakdowns:", "", *breakdown_table(main), "", "Murphy decomposition, pooled:", ""]
    out += murphy_table(main["pooled"], MODELS)
    out += ["", "Reliability, pooled (10 equal-width bins; empty bins left out):", ""]
    out += reliability_table(main["reliability"], [("candidate", "A0"), ("b2", "B2")])
    out += ["", "gpt-oss-120b (M4-02.8):", "", *llm_tables(m)]
    return out


# ---- group B: `dynamic_model` (B2, B2p against B0) and `analyst_benchmark` (ADR-0041 item 4) -----------------------------------------

POINTS = [("t0", "t0"), ("90", "90 days"), ("30", "30 days"), ("7", "7 days")]
GROUP_B = [("B0", "B0 development base rate"), ("B2", "B2 dynamic, I/B/E/S + CRSP"), ("B2p", "B2p dynamic, served")]
SPARSE = 30                                     # protocol section 6: a cell under 30 claims shows its counts only


def dynamic_model(r: dict) -> list[str]:
    m = r["metrics"]
    c = m["counts"]
    out = [f"### `{r['candidate']}` attempt {r['attempt']} ({r['status']})", "",
           f"Models: B2 `{m['models']['B2']}`, B2p `{m['models']['B2p']}`. {c['claims']} claims, {c['companies']} companies, "
           f"{c['rows']} snapshots; excluded {m['claims']['excluded_by_reason']}.", "",
           "Brier by point (claims still open at the point; differences with company-clustered 95% intervals):", ""]
    out += header(["Point", "Claims", "Companies", "Fulfilled", "Withdrawn", "B0", "B2", "B2p", "B2 - B0", "B2p - B0"])
    for k, name in POINTS:
        p = m["points"][k]
        out.append(row([name, p["n_claims"], p["n_companies"], f"{p['fulfilled_rate']:.3f}", c["withdrawn_by_point"][k],
                        f"{p['B0']['brier']:.4f}", f"{p['B2']['brier']:.4f}", f"{p['B2p']['brier']:.4f}",
                        ci(p["B2"]["d_vs_b0"], sign=True), ci(p["B2p"]["d_vs_b0"], sign=True)]))
    mb = m["mean4_brier"]
    out += ["", f"Mean of the four points' Brier: B0 {mb['B0']:.4f}, B2 {mb['B2']:.4f}, B2p {mb['B2p']:.4f}.", "",
            "Murphy decomposition and ECE:", "", *header(["Point", "Model", "Brier", "Reliability", "Resolution", "Uncertainty", "ECE"])]
    for k, name in POINTS:
        for key, mname in GROUP_B:
            v = m["points"][k][key]
            mu = v["murphy"]
            out.append(row([name, mname, f"{v['brier']:.4f}", f"{mu['rel']:.4f}", f"{mu['res']:.4f}", f"{mu['unc']:.4f}",
                            f"{v['ece']:.4f}"]))
    out += ["", "Breakdowns (difference with B0; a cell under 30 claims shows counts only):", "",
            *header(["Cell", "Point", "Claims", "Fulfilled", "B0", "B2 - B0", "B2p - B0"])]
    names = {"quantity": "kind", "test_year": "issue year", "company_group": "companies", "claim_kind": "period"}
    for dim, cells in m["breakdowns"].items():
        for cell, pts in cells.items():
            for k, name in POINTS:
                v = pts[k]
                lead = [f"{names[dim]} `{cell}`", name, v["n_claims"], f"{v['fulfilled_rate']:.3f}"]
                if v["n_claims"] < SPARSE or "B2" not in v:
                    out.append(row([*lead, "counts only", "", ""]))
                    continue
                out.append(row([*lead, f"{v['brier_b0']:.4f}", ci(v["B2"]["d_vs_b0"], sign=True), ci(v["B2p"]["d_vs_b0"], sign=True)]))
    out += ["", "Reliability (10 equal-width bins; empty bins left out):", "",
            *header(["Point", "Model", "Bin of p", "n", "Mean p", "Share fulfilled"])]
    for k, name in POINTS:
        for key, mname in GROUP_B[1:]:
            for b in m["points"][k][key]["reliability"]:
                out.append(row([name, mname, f"{b['bin'][0]:.1f}-{b['bin'][1]:.1f}", b["n"], f"{b['mean_p']:.3f}", f"{b['observed']:.3f}"]))
    cov = m["claims"]
    out += ["", "Share of snapshots with a price / a consensus: " + ", ".join(
        f"{name} {cov['price_coverage'][k]:.3f} / {cov['consensus_coverage'][k]:.3f}" for k, name in POINTS), ""]
    out += [f"Disclosure: {m['disclosure']}"]
    return out


def analyst_benchmark(r: dict) -> list[str]:
    m = r["metrics"]
    cons, b2, b2p = m["models"]
    h = m["headline_adr_0041"]
    out = [f"### `{r['candidate']}` attempt {r['attempt']} ({r['status']})", "",
           f"Headline (ADR-0041 item 4), {h['point']} days before the release, {h['n_claims']} claims {h['claims']}:", "",
           *header(["Difference", "Estimate [95%]", "Beats the consensus-only model"])]
    for k in ("B2 - consensus-only", "B2p - consensus-only"):
        out.append(row([k, ci(h[k], sign=True), "yes" if h["beats"][k] else "no"]))
    models = [(cons, "consensus-only"), (b2, "B2"), (b2p, "B2p"), ("base", "base rate by kind")]
    for subset, title in (("all", "Snapshots with a consensus"), ("full_year", "Full-year guidance, with a consensus"),
                          ("single_quarter", "Single-quarter guidance, with a consensus"),
                          ("not_revised", "Guidance not revised before the snapshot, with a consensus")):
        out += ["", f"{title}: Brier, and each minus the consensus-only model:", "",
                *header(["Point", "Claims", "Fulfilled", *[n for _, n in models], *[f"{n} - cons." for _, n in models[1:]]])]
        for k, name in POINTS:
            v = m[subset][k]
            if v["n_claims"] < SPARSE:
                out.append(row([name, v["n_claims"], f"{v['fulfilled_rate']:.3f}", "counts only", *[""] * (2 * len(models) - 2)]))
                continue
            out.append(row([name, v["n_claims"], f"{v['fulfilled_rate']:.3f}", *[f"{v['brier'][key]:.4f}" for key, _ in models],
                            *[ci(v["d_vs_consensus"][key], sign=True) for key, _ in models[1:]]]))
    out += ["", "Murphy decomposition at 30 days (snapshots with a consensus):", "",
            *header(["Model", "Brier", "Reliability", "Resolution", "Uncertainty"])]
    for key, name in models[:3]:
        d = m["decomposition_30"][key]
        out.append(row([name, f"{d['brier']:.4f}", f"{d['rel']:.4f}", f"{d['res']:.4f}", f"{d['unc']:.4f}"]))
    out += ["", "Brier at 30 days by issue year (snapshots with a consensus): " + "; ".join(
        f"{y}: " + ", ".join(f"{name} {v[key]:.4f}" for key, name in models[:3]) for y, v in m["by_year_30"].items()), ""]
    out += ["Claims without a consensus at the snapshot, against the base rate by kind:", "",
            *header(["Point", "Claims", "Fulfilled", "B2", "B2p", "base rate by kind", "B2 - base", "B2p - base"])]
    for k, v in m["without_consensus"].items():
        out.append(row([f"{k} days", v["n_claims"], f"{v['fulfilled_rate']:.3f}", *[f"{v['brier'][x]:.4f}" for x in ("B2", "B2p", "base")],
                        ci(v["B2 - base"], sign=True), ci(v["B2p - base"], sign=True)]))
    out += ["", "Share of snapshots with a consensus: " + ", ".join(f"{name} {m['consensus_share'][k]:.3f}" for k, name in POINTS), "",
            f"Disclosure: {m['disclosure']}"]
    return out


DEV_GROUP_B = HERE.parent / "predictor" / "m401r2_20261123" / "groupb_metrics.json"   # development, rolling folds 2019-2024 (M4-01)


def group_b_dev_vs_heldout(r: dict) -> list[str]:
    """B2 and B2p minus B0 on development (the M4-01 group B run the freeze selected on) next to the held-out run."""
    dev = json.loads(DEV_GROUP_B.read_text())
    out = ["Development (`predictor/m401r2_20261123/groupb_metrics.json`) and held-out, difference with B0:", "",
           *header(["Point", "Claims dev / held-out", "B2 - B0 dev", "B2 - B0 held-out", "B2p - B0 dev", "B2p - B0 held-out",
                    "ECE B0 / B2 / B2p dev", "ECE B0 / B2 / B2p held-out"])]
    for k, name in POINTS:
        d, h = dev["points"][k], r["metrics"]["points"][k]
        out.append(row([name, f"{d['n_claims']} / {h['n_claims']}", ci(d["B2"]["d_vs_b0"], sign=True), ci(h["B2"]["d_vs_b0"], sign=True),
                        ci(d["B2p"]["d_vs_b0"], sign=True), ci(h["B2p"]["d_vs_b0"], sign=True),
                        " / ".join(f"{d[x]['ece']:.3f}" for x in ("B0", "B2", "B2p")),
                        " / ".join(f"{h[x]['ece']:.3f}" for x in ("B0", "B2", "B2p"))]))
    return out


def dynamic_model_with_dev(r: dict) -> list[str]:
    return [*dynamic_model(r), "", *group_b_dev_vs_heldout(r)]


TABLES = {"quantile_model": quantile_model, "dynamic_model": dynamic_model_with_dev, "analyst_benchmark": analyst_benchmark}


def main() -> int:
    runs = sorted(HERE.glob("*/run.json"))
    if not runs:
        print("no run record here", file=sys.stderr)
        return 1
    for p in runs:
        r = json.loads(p.read_text())
        if r.get("kind") in TABLES:
            print("\n".join(TABLES[r["kind"]](r)) + "\n")
        else:
            print(f"### `{r['candidate']}` attempt {r['attempt']} ({r['status']}): kind {r['kind']}, no table here yet\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
