"""M4-04.8: the two figures of `docs/experiments/ms4-trading.md`, drawn from the committed result files only.

    uv run --project src/eval --frozen --with matplotlib==3.11.2 python docs/evidence/ms4/trading/tests/figures.py [--png <a directory>]

Reads `results_heldout.json`, `results_development.json` and `results_heldout_families.json` next to this file and writes
`fig_heldout.svg`, `fig_families_development.svg` and `fig_families_heldout.svg` there: every estimate with its 95% interval. No price row is read, so the figures can be redrawn without
the licensed data. With `--png` the same figures are also written as PNG files to that directory (for a look; not committed).
matplotlib is not a dependency of any stage: `--with` adds it for this command only."""
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
SURFACE, INK, INK2, GRID, ZERO = "#fcfcfb", "#0b0b0b", "#52514e", "#e6e5e1", "#9b9a94"
EVIDENCE, DEVELOPMENT = "#2a78d6", "#7a7974"       # held-out rows; development rows (never evidence)
FAMILIES = [("revenue", "revenue"), ("gross_margin", "gross margin"), ("capex", "capex"), ("nongaap", "non-GAAP"),
            ("directional", "directional"), ("non_numeric", "non-numeric")]
POOLED = [("one_sort", "V6a  all {n}, one sort"), ("within_family", "V6b  all {n}, within family")]
NUMBER = {4: "four", 6: "six"}

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "svg.hashsalt": "m404", "axes.unicode_minus": True,
                     "text.color": INK, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK})


def signed(x):
    return f"{x:+.2f}".replace("-", "−")


def panel(ax, rows, colour, title, labels=True):
    """One row per estimate: a 2-point line over the 95% interval, a dot at the estimate, the numbers at the right. A row that is
    None leaves a gap (between the families of V5 and the two forms of V6)."""
    for i, row in enumerate(rows):
        if row is None:
            continue
        _, est, lo, hi = row
        ax.plot([lo, hi], [i, i], color=colour, lw=2, solid_capstyle="round", zorder=2)
        ax.plot([est], [i], marker="o", ms=9, mfc=colour, mec=SURFACE, mew=2, zorder=3)
        ax.text(1.03, i, f"{signed(est)}  [{signed(lo)}, {signed(hi)}]", transform=ax.get_yaxis_transform(), va="center", ha="left",
                color=INK2, fontsize=8.5)
    ax.axvline(0, color=ZERO, lw=1, zorder=1)
    ax.set_yticks(range(len(rows)), [(r[0] if r and labels else "") for r in rows])
    ax.set_ylim(len(rows) - 0.4, -0.6)
    ax.margins(x=0.08)
    if title:
        ax.set_title(title, loc="left", fontsize=9.5, color=INK, pad=8)
    ax.grid(axis="x", color=GRID, lw=1, zorder=0)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, labelsize=8.5)
    ax.tick_params(axis="y", labelsize=9, pad=8)
    ax.set_facecolor(SURFACE)
    for side in ax.spines.values():
        side.set_visible(False)


def heading(fig, ax, text):
    """A panel title that starts at the left edge of the figure, above the row labels."""
    fig.text(0.012, ax.get_position().y1 + 0.025, text, ha="left", va="bottom", fontsize=9.5, color=INK, linespacing=1.35)


def b_row(label, t1):
    b = t1["b"]
    return (label, 10 * b["coef"], 10 * b["ci95"][0], 10 * b["ci95"][1])


def alpha_row(label, t2):
    a = t2["alpha_annual"]
    return (label, 100 * a["coef"], 100 * a["ci95"][0], 100 * a["ci95"][1])


def heldout(res):
    x = res["registered"]
    t1, t2 = x["test1"], x["test2"]
    n1 = t1["V1"]
    fig, (a, b) = plt.subplots(2, 1, figsize=(8.6, 4.5), height_ratios=[2, 5], facecolor=SURFACE)
    panel(a, [b_row("V1  Fama-French 3-factor returns", t1["V1"]), b_row("V2  market-adjusted returns", t1["V2"])], EVIDENCE, None)
    held = t2["positions"]["held"]
    panel(b, [alpha_row("V1  gross", t2["V1"]["gross"]), alpha_row("V1  net of 10 bps a side", t2["V1"]["net_10bps"]),
              alpha_row("V3  net of 25 bps a side", t2["V3"]["net_25bps"]), alpha_row("V4  FF5 + momentum, gross", t2["V4"]["gross"]),
              alpha_row("V4  FF5 + momentum, net of 10 bps", t2["V4"]["net_10bps"])], EVIDENCE, None)
    fig.suptitle("Held-out rows: every registered estimate with its 95% interval", x=0.012, y=0.975, ha="left", fontsize=10.5,
                 fontweight="bold")
    fig.subplots_adjust(left=0.29, right=0.76, top=0.80, bottom=0.07, hspace=0.85)
    heading(fig, a, "Test 1: change in the three-day abnormal return for a probability higher by 0.1, in percentage points\n"
                    f"{n1['claims']} revenue claims issued from 2025-01-01, {n1['events']} events, {n1['companies']} companies")
    heading(fig, b, "Test 2: alpha of long the top tercile, short the bottom one, in % a year\n"
                    f"{t2['portfolio']['days']} days, {held['long']} long and {held['short']} short positions")
    return fig


def families(res, colour, title):
    """V5 (each family present) and V6 (the families in one test), Test 1 on the left and Test 2 on the right."""
    fam, pooled = res["families"], res.get("pooled", {})
    n = NUMBER.get(len(fam), str(len(fam)))
    sets = [(f"V5  {label}", fam[k]) for k, label in FAMILIES if k in fam] + [None] + [
        (label.format(n=n), pooled[k]) for k, label in POOLED if k in pooled]
    left = [s and b_row(f"{s[0]}  ({s[1]['test1']['V1']['claims']:,} claims)", s[1]["test1"]["V1"]) for s in sets]
    right = [s and alpha_row(s[0], s[1]["test2"]["V1"]["gross"]) for s in sets]
    height = 1.0 + 0.4 * len(sets)                         # 4.6 inches for the nine rows of the development figure
    fig, (a, b) = plt.subplots(1, 2, figsize=(11.2, height), facecolor=SURFACE)
    panel(a, left, colour, "Test 1: change in the three-day abnormal return\nfor a probability higher by 0.1, in percentage points")
    panel(b, right, colour, "Test 2: alpha of long the top tercile, short the\nbottom one, before costs, in % a year", labels=False)
    fig.suptitle(title.format(n=n), x=0.012, y=0.975, ha="left", fontsize=10.5, fontweight="bold")
    fig.subplots_adjust(left=0.255, right=0.845, top=1 - 0.92 / height, bottom=0.07, wspace=0.60)
    return fig


def families_development(res):
    return families(res, DEVELOPMENT, "Development rows, not evidence: each family on its own (V5) and all {n} in one test (V6), with 95% "
                                      "intervals")


def families_heldout(res):
    return families(res, EVIDENCE, "Held-out rows: each family on its own (V5) and all {n} in one test (V6), with 95% intervals")


def main(argv):
    png = Path(argv[argv.index("--png") + 1]) if "--png" in argv else None
    figures = {"fig_heldout": heldout(json.loads((HERE / "results_heldout.json").read_text())),
               "fig_families_development": families_development(json.loads((HERE / "results_development.json").read_text())),
               "fig_families_heldout": families_heldout(json.loads((HERE / "results_heldout_families.json").read_text()))}
    for name, fig in figures.items():
        fig.savefig(HERE / f"{name}.svg", format="svg", facecolor=SURFACE, metadata={"Date": None})
        if png:
            png.mkdir(parents=True, exist_ok=True)
            fig.savefig(png / f"{name}.png", dpi=170, facecolor=SURFACE)
        print(f"wrote {name}.svg")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
