"""Markdown tables for docs/experiments/analyst-benchmark.md, generated from the metrics files (no hand-typed numbers)."""
import json, sys
from pathlib import Path
R = Path(sys.argv[1])
S = json.loads((R / "outputs/ptstack/metrics_selection.json").read_text())
C = json.loads((R / "outputs/ptstack/metrics_confirmation.json").read_text())
d = lambda x: f"{x[0]:+.4f} [{x[1]:+.4f}, {x[2]:+.4f}]"
def cell(M, g, pt, m, ref):
    r = M[g].get(pt)
    if not r: return "", ""
    if m == ref: return f"{r['brier'][m]:.4f}", "-"
    x = r[f"d_vs_{ref}"][m]
    s = d(x); s = f"**{s}**" if x[2] < 0 else s
    return f"{r['brier'][m]:.4f}", s
NAMES = {"consensus": "B0 consensus-only (ADR-0041)", "tpf_cons": "B1 consensus-only, TabPFN", "tpfnt_dyn_px": "P1 no analyst data",
         "tpfnt_both": "P2 with consensus", "dx_xg": "17:20 P1 (dyn + xguide)", "stack_dx_xg": "17:20 P2 (stack_x)"}
print("### primary\n| Model | Split | n | Brier | minus B0 | minus B1 |\n|---|---|---|---|---|---|")
for m in ["consensus", "tpf_cons", "tpfnt_dyn_px", "tpfnt_both", "dx_xg", "stack_dx_xg"]:
    for name, M in (("selection", S), ("confirmation", C)):
        b, x0 = cell(M, "all", "30", m, "consensus"); _, x1 = cell(M, "all", "30", m, "tpf_cons")
        print(f"| {NAMES[m]} | {name} | {M['all']['30']['n_claims']:,} | {b} | {x0} | {x1} |")
for g, title in (("all", "by point, all claims"), ("full_year", "full-year"), ("single_quarter", "single-quarter")):
    print(f"\n### {title}\n| Point | Split | n | B0 | B1 | P1 | P1 minus B0 | P1 minus B1 | P2 | P2 minus B0 | P2 minus B1 |\n|---|---|---|---|---|---|---|---|---|---|---|")
    for pt in ("t0", "90", "30", "7"):
        for name, M in (("sel.", S), ("conf.", C)):
            r = M[g].get(pt)
            if not r: continue
            p1, a1 = cell(M, g, pt, "tpfnt_dyn_px", "consensus"); _, b1 = cell(M, g, pt, "tpfnt_dyn_px", "tpf_cons")
            p2, a2 = cell(M, g, pt, "tpfnt_both", "consensus"); _, b2 = cell(M, g, pt, "tpfnt_both", "tpf_cons")
            print(f"| {pt if pt == 't0' else pt + ' days'} | {name} | {r['n_claims']:,} | {r['brier']['consensus']:.4f} | {r['brier']['tpf_cons']:.4f} | {p1} | {a1} | {b1} | {p2} | {a2} | {b2} |")
print("\n### decomposition at 30 days (REL, RES)")
for name, M in (("selection", S), ("confirmation", C)):
    print(name, {m: (round(M['decomposition_30'][m]['rel'], 4), round(M['decomposition_30'][m]['res'], 4)) for m in ["consensus", "tpf_cons", "tpfnt_dyn_px", "tpfnt_both", "stack_dx_xg"]})
print("\n### by year at 30 days")
for name, M in (("selection", S), ("confirmation", C)):
    print(name, {y: {m: round(v[m], 4) for m in ["consensus", "tpf_cons", "tpfnt_dyn_px", "tpfnt_both"]} for y, v in M["by_year_30"].items()})
