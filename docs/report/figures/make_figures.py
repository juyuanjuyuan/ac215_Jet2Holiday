"""Figures for the video and the blog (M5-05.8), drawn from the committed run records that numbers.md reads.

    uv run --no-project --with matplotlib==3.10.7 python docs/report/figures/make_figures.py

Every figure states n. Alt text: docs/report/figures/README.md. Palette: blue #257de0, orange #f47230 (validated for colour-vision
deficiency; orange is below 3:1 contrast, so every orange mark is labelled in text).
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
FOOT = "Not investment advice. A guidance miss is not an accusation of bad faith."

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True})


def j(rel: str) -> dict:
    return json.loads((REPO / rel).read_text())


def finish(fig, name: str, source: str, note: str = "") -> None:
    fig.text(0.01, -0.06, f"{note}Source: {source}.\n{FOOT}", fontsize=8, color=MUTED, ha="left", va="top")
    fig.savefig(OUT / name, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("wrote", (OUT / name).relative_to(REPO))


def dynamic() -> None:
    src = "docs/evidence/ms4/heldout/b2/run.json"
    pts = j(src)["metrics"]["points"]
    keys, labels = ["t0", "90", "30", "7"], ["At the claim\n(t0)", "90 days\nbefore", "30 days\nbefore", "7 days\nbefore"]
    fig, ax = plt.subplots(figsize=(7, 4))
    for i, k in enumerate(keys):
        m, lo, hi = pts[k]["B2p"]["d_vs_b0"]
        ax.plot([i, i], [lo, hi], color=BLUE, lw=2, solid_capstyle="round")
        ax.plot(i, m, "o", color=BLUE, ms=9, mec="white", mew=2)
        ax.text(i + 0.08, m, f"{m:+.3f}\nn = {pts[k]['n_claims']}", va="center", fontsize=9, color=INK)
    ax.axhline(0, color=MUTED, lw=1)
    ax.text(3.45, 0.002, "same as the base rate", fontsize=8, color=MUTED, ha="right", va="bottom")
    ax.set_xticks(range(4), labels)
    ax.set_xlim(-0.4, 3.6)
    ax.set_ylabel("Brier: model minus base rate\n(below 0 = model better)")
    ax.set_title("The served probability beats the base rate as the release nears\n(held-out claims issued 2025-2026, 95% intervals)",
                 fontsize=12, color=INK, loc="left")
    finish(fig, "dynamic_vs_base_rate.png", src)


def reliability() -> None:
    a0 = j("docs/evidence/ms4/heldout/a0/run.json")["metrics"]["main"]
    b2 = j("docs/evidence/ms4/heldout/b2/run.json")["metrics"]["points"]["30"]
    panels = [("At the claim (t0 model A0)", [(r["mean_p"], r["share_fulfilled"], r["n"]) for r in a0["reliability"]["candidate"]],
               a0["pooled"]["n"]),
              ("30 days before the release (B2p)", [(r["mean_p"], r["observed"], r["n"]) for r in b2["B2p"]["reliability"]],
               b2["n_claims"])]
    fig, axes = plt.subplots(1, 2, figsize=(9, 4.4), sharey=True)
    for ax, (title, rows, n) in zip(axes, panels):
        ax.plot([0, 1], [0, 1], color=MUTED, lw=1, ls="--")
        ax.text(0.56, 0.40, "dashed line:\nperfectly calibrated", fontsize=8, color=MUTED, ha="left")
        for p, o, k in rows:
            ax.plot(p, o, "o", color=BLUE, ms=max(5, min(16, 4 + k ** 0.5)), mec="white", mew=1.5, alpha=0.9)
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1.03)
        ax.set_xlabel("Predicted probability of meeting the guidance")
        ax.set_title(f"{title}\nn = {n} claims; dot area grows with the bin's n", fontsize=10, color=INK, loc="left")
    axes[0].set_ylabel("Share that met the guidance")
    fig.suptitle("Calibration on the held-out test", x=0.01, y=1.06, ha="left", fontsize=12, color=INK)
    finish(fig, "reliability.png", "docs/evidence/ms4/heldout/a0/run.json, b2/run.json")


def coverage() -> None:
    a0 = j("docs/evidence/ms4/heldout/a0/run.json")["metrics"]["main"]
    pr = j("docs/evidence/ms5/prospective/a0/run.json")["metrics"]["main"]["pooled"]
    rows = [("Held-out,\nissued 2025", a0["by_year"]["2025"]), ("Held-out,\nissued 2026", a0["by_year"]["2026"]),
            ("Prospective set\n(outcomes after\n2026-10-29)", pr)]
    fig, ax = plt.subplots(figsize=(7, 4))
    for i, (lab, r) in enumerate(rows):
        m, lo, hi = r["candidate.coverage80"]
        ax.plot([i, i], [lo, hi], color=BLUE, lw=2, solid_capstyle="round")
        ax.plot(i, m, "o", color=BLUE, ms=9, mec="white", mew=2)
        ax.text(i, hi + 0.01, f"{m:.2f} (n = {r['n']})", ha="center", va="bottom", fontsize=9, color=INK)
    ax.axhline(0.8, color=ORANGE, lw=1.5)
    ax.text(2.55, 0.795, "target 0.80", color=INK, fontsize=9, ha="right", va="top")
    ax.set_xticks(range(len(rows)), [r[0] for r in rows])
    ax.set_xlim(-0.4, 2.6)
    ax.set_ylim(0.6, 1.05)
    ax.set_ylabel("Share of actual values inside\nthe model's 80% range")
    ax.set_title("The 80% range holds out of sample (A0, 95% intervals)", fontsize=12, color=INK, loc="left")
    finish(fig, "coverage.png", "docs/evidence/ms4/heldout/a0/run.json; docs/evidence/ms5/prospective/a0/run.json")


def ladder() -> None:
    src = "docs/evidence/ms4/m4-03_selection/ladder.csv"
    with open(REPO / src) as fh:
        rows = [r for r in csv.DictReader(fh) if r["family"] == "revenue"]
    with open(REPO / "docs/evidence/ms4/m4-03_selection/summary.csv") as fh:
        s = next(r for r in csv.DictReader(fh) if r["family"] == "revenue")
    names = {"1": "Tier 1\n(vague)", "2": "Tier 2", "3": "Tier 3\n(specific)"}
    fig, ax = plt.subplots(figsize=(7, 4))
    for i, r in enumerate(rows):
        m, lo, hi = float(r["rate"]), float(r["low"]), float(r["high"])
        ax.plot([i, i], [lo, hi], color=BLUE, lw=2, solid_capstyle="round")
        ax.plot(i, m, "o", color=BLUE, ms=9, mec="white", mew=2)
        ax.text(i + 0.08, m, f"{m:.1%}\nn = {int(r['scored']):,}", va="center", fontsize=9, color=INK)
    ipw = float(s["ipw_logistic"])
    ax.axhline(ipw, color=ORANGE, lw=1.5)
    ax.text(-0.35, ipw + 0.005, f"reweighted rate (IPW) {ipw:.1%}", color=INK, fontsize=9, va="bottom")
    ax.set_xticks(range(len(rows)), [names[r["tier"]] for r in rows])
    ax.set_xlim(-0.4, 2.6)
    ax.set_ylim(0.6, 0.95)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_ylabel("Share of scored revenue claims met")
    ax.set_title("Specific guidance is met more often than vague guidance\n(development claims, Wilson 95% intervals)", fontsize=12,
                 color=INK, loc="left")
    finish(fig, "ladder.png", src)


def dynamic_examples() -> None:
    """Blog (M5-07.4): two live claims whose guidance never changed, their weekly probability replayed (dynamic.history, ADR-0051)."""
    from datetime import date

    src = "docs/evidence/ms5/blog_dynamic/api_capture.json"
    by = {c["ticker"]: c for c in j(src)["claims"]}
    series = [  # ticker, colour, end label, reports: (week before, week of the report, label, label offset in points)
        ("MKC", BLUE, "McCormick: net sales\n+13% to +17%, kept\nall year",
         [("2026-03-26", "2026-04-02", "Q1 report", (4, 10)), ("2026-06-18", "2026-06-25", "Q2", (4, 10)),
          ("2026-09-24", "2026-10-01", "Q3", (4, 10))]),
        ("PEGA", ORANGE, "Pegasystems: revenue\nabout $2.0 billion,\nnever revised",
         [("2026-04-14", "2026-04-21", "Q1 report", (4, -12)), ("2026-07-14", "2026-07-21", "Q2", (4, -12)),
          ("2026-10-13", "2026-10-20", "Q3", (-8, 14))]),
    ]
    fig, ax = plt.subplots(figsize=(8.6, 4.6))
    for tk, col, name, reports in series:
        h = [(date.fromisoformat(d), hz, p) for d, hz, p in by[tk]["history"]]
        for hz, ls in (("90", "-"), ("30", (0, (3, 2)))):
            seg = [(d, p) for d, z, p in h if z == hz]
            ax.plot([d for d, _ in seg], [p for _, p in seg], color=col, lw=2, ls=ls, marker="o", ms=3, solid_capstyle="round")
        d0, _, p0 = h[0]
        ax.plot(d0, p0, "o", ms=7, mfc="white", mec=col, mew=1.8)
        get = {d.isoformat(): p for d, _, p in h}
        for before, after, lab, (dx, dy) in reports:
            pb, pa = get[before], get[after]
            ax.plot(date.fromisoformat(after), pa, "o", ms=8, color=col, mec="white", mew=1.5, zorder=3)
            txt = f"{lab}: {pb:.0%} → {pa:.0%}" if lab == "Q1 report" else f"{lab}: {pa:.0%}"
            ax.annotate(txt, (date.fromisoformat(after), pa), xytext=(dx, dy), textcoords="offset points", fontsize=9, color=INK,
                        va="bottom" if dy > 0 else "top", ha="left" if dx >= 0 else "right")
        de, _, pe = h[-1]
        ax.annotate(name, (de, pe), xytext=(10, 0), textcoords="offset points", fontsize=9, color=INK, va="center")
    ax.set_ylim(0, 1.04)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.xaxis.set_major_locator(matplotlib.dates.MonthLocator(bymonth=[1, 3, 5, 7, 9, 11]))
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%b %Y"))
    ax.set_xlim(date(2026, 1, 10), date(2026, 12, 20))
    ax.set_ylabel("Probability the FY2026\nrevenue guidance is met")
    ax.set_title("Same guidance, new results: the probability moves with each quarterly report\n(weekly, replayed by the served model "
                 "from the filings public at each date)", fontsize=12, color=INK, loc="left")
    note = ("Open dot: the day the guidance was given. Dashed: the 30-day model, used in the last weeks before the company reports "
            "the year.\nSmaller moves between reports have no news behind them; most come right after a quarter ends.\nThe app's claim page shows this replay too, labelled, next to the "
            "values it published from 2026-11-20 (ADR-0051, amended 2026-12-15).\n")
    finish(fig, "dynamic_examples.png", src, note)


FIGURES = {"dynamic": dynamic, "reliability": reliability, "coverage": coverage, "ladder": ladder, "dynamic_examples": dynamic_examples}

if __name__ == "__main__":
    import sys

    for name in sys.argv[1:] or list(FIGURES):  # name figures to draw only those
        FIGURES[name]()
