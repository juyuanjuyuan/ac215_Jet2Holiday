"""Chart of a scaling demonstration (M5-01.5): requests per second and latency over time, with the replica phases shaded.

    uv run --with matplotlib python deploy/loadtest/plot_scaling.py docs/evidence/ms5/scaling/20261208

Reads <dir>/intervals.csv (deploy/loadtest/load.py) and writes <dir>/scaling.png. Two panels, one axis each (no dual axis).
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

SERIES_1, SERIES_2 = "#257de0", "#f47230"          # categorical slots 1 and 2 (dataviz reference palette)
TEXT, TEXT_2, GRID = "#191919", "#666666", "#e6e6e6"
BAND = {"1": "#f4f4f4", "4": "#e3edf9"}            # replica phases: neutral for 1, a light step of slot 1 for 4


def main(d: Path) -> int:
    rows = list(csv.DictReader(open(d / "intervals.csv")))
    t = [int(r["elapsed_s"]) / 60 for r in rows]
    rps = [float(r["rps"]) for r in rows]
    p50 = [float(r["p50_ms"]) / 1000 for r in rows]
    p95 = [float(r["p95_ms"]) / 1000 for r in rows]
    req = sum(int(r["requests"]) for r in rows)
    err = sum(int(r["errors"]) for r in rows)
    summary = d / "summary.md"   # load.py's per-phase table also counts the last partial interval
    if summary.is_file():
        cells = [line.split("|")[2:4] for line in summary.read_text().splitlines() if line.startswith("| ") and line[2:7] != "phase"]
        req, err = sum(int(c[0]) for c in cells), sum(int(c[1]) for c in cells)

    # contiguous phases from the per-row phase label
    phases, start = [], 0.0
    for i, r in enumerate(rows):
        if i + 1 == len(rows) or rows[i + 1]["phase"] != r["phase"]:
            phases.append((start, t[i], r["phase"]))
            start = t[i]

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": TEXT_2,
                         "xtick.color": TEXT_2, "ytick.color": TEXT_2})
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 6.2), sharex=True, dpi=150)
    for ax in (a1, a2):
        for s, e, label in phases:
            n = "4" if label.startswith("4") else "1"
            ax.axvspan(s, e, color=BAND[n] if not label.startswith("scaling") else "#ffffff", lw=0, zorder=0)
        ax.grid(axis="y", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    for s, e, label in phases:
        a1.text((s + e) / 2, 1.02, label.replace(" (after scale-down)", ""), transform=a1.get_xaxis_transform(),
                ha="center", va="bottom", color=TEXT, fontsize=9)

    a1.plot(t, rps, color=SERIES_1, lw=2, solid_capstyle="round")
    a1.set_ylabel("requests per second")
    a1.set_ylim(0, max(rps) * 1.15)

    l95, = a2.plot(t, p95, color=SERIES_2, lw=2, solid_capstyle="round")
    l50, = a2.plot(t, p50, color=SERIES_1, lw=2, solid_capstyle="round")
    a2.text(t[-1] + 0.1, p95[-1], "p95", color=TEXT, va="center", fontsize=9)
    a2.text(t[-1] + 0.1, p50[-1], "p50", color=TEXT, va="center", fontsize=9)
    a2.legend([l95, l50], ["p95", "p50"], frameon=False, loc="upper right", fontsize=9, labelcolor=TEXT)
    a2.set_ylabel("latency, seconds")
    a2.set_ylim(0, max(p95) * 1.15)
    a2.set_xlabel("minutes since the load started (24 closed-loop workers over HTTPS; 10-second intervals)")

    fig.suptitle("Claim Ledger API on GKE: kubectl scale deployment/api 1 -> 4 -> 1 under steady load", x=0.01, ha="left",
                 color=TEXT, fontsize=12)
    fig.text(0.01, 0.925, f"{req:,} requests, {err} errors ({100 * err / req:.2f}%). Source: {d.as_posix()}/intervals.csv",
             color=TEXT_2, fontsize=9)
    fig.tight_layout(rect=(0, 0, 0.97, 0.91))
    out = d / "scaling.png"
    fig.savefig(out, facecolor="#ffffff")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
