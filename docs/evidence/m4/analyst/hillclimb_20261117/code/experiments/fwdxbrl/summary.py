"""Print the CHANGES.md eval table (selection folds) from each alias's metrics_selection.json (research, development only)."""
import json
import sys
from pathlib import Path

RUNS = Path(__file__).resolve().parents[2]
f = lambda v: f"{v[0]:+.4f} [{v[1]:+.4f}, {v[2]:+.4f}]"
for a in sys.argv[1:]:
    M = json.loads((RUNS / "outputs" / a / "metrics_selection.json").read_text())
    for g, pt in (("all", "t0"), ("all", "90"), ("all", "30"), ("all", "7"), ("single_quarter", "30"), ("full_year", "30")):
        m = M[g][pt]
        b, d = m["brier"], m["d_vs_consensus"]
        print(f"| {a} | {g} {pt} | {m['n_claims']} | {b['consensus']:.4f} | {b['dynamic']:.4f} | {b['dyn+x']:.4f} | {f(d['dyn+x'])} | "
              f"{b['both']:.4f} | {b['both+x']:.4f} | {f(d['both+x'])} |")
