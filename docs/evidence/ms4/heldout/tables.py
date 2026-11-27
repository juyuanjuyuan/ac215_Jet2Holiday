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


def main() -> int:
    runs = sorted(HERE.glob("*/run.json"))
    if not runs:
        print("no run record here", file=sys.stderr)
        return 1
    for p in runs:
        r = json.loads(p.read_text())
        if r.get("kind") == "quantile_model":
            print("\n".join(quantile_model(r)) + "\n")
        else:
            print(f"### `{r['candidate']}` attempt {r['attempt']} ({r['status']}): kind {r['kind']}, no table here yet\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
