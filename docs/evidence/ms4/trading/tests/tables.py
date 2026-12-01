"""M4-04.5, M4-04.6: the tables of `README.md`, from a results file of `python -m src.eval.trading_tests`.

    python3 docs/evidence/ms4/trading/tests/tables.py docs/evidence/ms4/trading/tests/results_development.json

A file of `--families-only` (`results_heldout_families.json`, M4-04.9 (c)) has no registered rows: its tables hold V5 and V6 only.

Returns are printed in percent; b in percentage points of CAR for a probability higher by 0.1 (ten points). The sets of rows are
the registered ones (V1 to V4), each family of V5 and the two forms of V6. After the
tables of every set of rows come three tables of the registered rows only: the coefficients of Test 1's regression, the factor
loadings of Test 2's regressions, and the precision of both tests (written from the standard errors; no new estimate)."""
import json
import sys


def pct(x, digits=2):
    return "n/a" if x is None else f"{100 * x:+.{digits}f}"


def ci(pair, scale=100.0, digits=2):
    return "[" + ", ".join(f"{scale * v:+.{digits}f}" for v in pair) + "]"


def test1_row(name, x):
    if "not_run" in x:
        return f"| {name} | {x['claims']:,} | {x['events']:,} | {x['companies']} | not run: {x['not_run']} | | | | |"
    b, models = x["b"], x["car_model"]
    return (f"| {name} | {x['claims']:,} | {x['events']:,} | {x['companies']} | {pct(x['car_mean'])} | {10 * b['coef']:+.2f} | "
            f"{ci(b['ci95'], 10.0)} | {b['t']:+.2f} | {models.get('market_adjusted', 0) if 'ff3' in models else 'all'} |")


def test2_row(name, positions, x):
    held = positions["held"]
    if "not_run" in x:
        return f"| {name} | {held['long']:,} / {held['short']:,} | {x.get('days', 0):,} | {pct(x.get('mean_annual'))} | not run | | |"
    a = x["alpha_annual"]
    return (f"| {name} | {held['long']:,} / {held['short']:,} | {x['days']:,} | {pct(x['mean_annual'])} | {pct(a['coef'])} | "
            f"{ci(a['ci95'])} | {x['alpha_daily']['t']:+.2f} |")


def counts_row(name, x):
    c, pos = x["counts"], x["test2"]["positions"]
    not_held = ", ".join(f"{n} `{k}`" for k, n in pos["not_held"].items()) or "none"
    t1_out = ", ".join(f"{n} `{k}`" for k, n in c["t1_cov"].items() if k != "covered") or "none"
    return (f"| {name} | {c['claims']:,} | {c['status'].get('ok', 0):,} | {c['t1_cov'].get('covered', 0):,} | {t1_out} | "
            f"{pos['held']['long'] + pos['held']['short']:,} | {pos['middle_tercile']:,} | {not_held} | {pos['delisted_in_holding_period']} |")


POOLED = {"one_sort": "V6a all families, one sort (`p_families`)", "within_family": "V6b all families, within family (`p_families`)"}


def main(path):
    r = json.load(open(path))
    sets = [("registered (`p`)", r["registered"])] if "registered" in r else []                # none in a `--families-only` file
    sets += [(f"V5 {f} (`p_families`)", x) for f, x in r["families"].items()]
    sets += [(POOLED[k], x) for k, x in r.get("pooled", {}).items()]         # V6: the families in one test (addendum, section 3)
    print(f"split: {r['split']}; evidence: {r['evidence']}; code {r['code']['commit'][:8]}; events table {r['inputs']['events']['sha256'][:8]}\n")
    print("Claims\n")
    print("| Rows | Claims | With an event | Test 1 covered | Test 1 not covered | Test 2 held (long + short) | Middle tercile | Test 2 not held | Delisted while held |")
    print("|---|---:|---:|---:|---|---:|---:|---|---:|")
    for name, x in sets:
        print(counts_row(name, x))
    print("\nTest 1: CAR over day 0 to day +2 on the probability\n")
    print("| Rows, variant | Claims | Events | Companies | Mean CAR, % | b per 0.1 of p, pp | 95% interval | t | Market-adjusted events |")
    print("|---|---:|---:|---:|---:|---:|---|---:|---:|")
    for name, x in sets:
        for v, y in x["test1"].items():
            print(test1_row(f"{name}, {v}" if name.startswith("registered") else name, y))
    print("\nTest 2: long the top tercile, short the bottom one\n")
    print("| Rows, variant | Positions long / short | Days | Mean return, % a year | Alpha, % a year | 95% interval | t |")
    print("|---|---:|---:|---:|---:|---|---:|")
    labels = {("V1", "gross"): "V1 gross", ("V1", "net_10bps"): "V1 net of 10 bps", ("V3", "net_25bps"): "V3 net of 25 bps",
              ("V4", "gross"): "V4 gross, FF5 + momentum", ("V4", "net_10bps"): "V4 net of 10 bps, FF5 + momentum"}
    for name, x in sets:
        t2 = x["test2"]
        if "not_run" in t2:
            print(f"| {name} | 0 / 0 | | | not run: {t2['not_run']} | | |")
            continue
        for (v, k), label in labels.items():
            if v in t2 and k in t2[v]:
                print(test2_row(f"{name}, {label}" if name.startswith("registered") else f"{name}, {label[3:]}", t2["positions"], t2[v][k]))
    print("\nPortfolios\n")
    print("| Rows | First day | Last day | Days with both legs | Long only | Short only | Mean positions long / short | Mean daily turnover long / short | Median holding sessions |")
    print("|---|---|---|---:|---:|---:|---:|---:|---:|")
    for name, x in sets:
        s = x["test2"].get("portfolio")
        if s:
            print(f"| {name} | {s['first_day']} | {s['last_day']} | {s['days_both_legs']:,} | {s['days_long_only']} | {s['days_short_only']} | "
                  f"{s['mean_positions']['long']:.1f} / {s['mean_positions']['short']:.1f} | "
                  f"{s['mean_daily_turnover']['long']:.3f} / {s['mean_daily_turnover']['short']:.3f} | {s['median_holding_sessions']:.0f} |")

    if "registered" in r:
        registered_detail(r["registered"])


TERMS = {"p": "p (the probability, from 0 to 1)", "is_growth": "growth claim (`yoy_pct`), 0 or 1",
         "range_width": "guidance range width (% of the midpoint; points for a growth claim)",
         "log_revenue_q": "log of the last first-reported quarterly revenue", "track_mean_surprise": "track-record mean surprise, %",
         "const": "constant"}
FACTORS = {"mktrf": "Mkt-RF", "smb": "SMB", "hml": "HML", "mom": "Mom", "mktrf5": "Mkt-RF", "smb5": "SMB", "hml5": "HML", "rmw": "RMW",
           "cma": "CMA"}
POWER = 2.8        # 1.96 + 0.84: an effect of 2.8 standard errors is found at the 5% level, two-sided, with a probability of 80%


def registered_detail(x):
    t1, t2 = x["test1"], x["test2"]
    if "not_run" in t2 or any("not_run" in v for v in t1.values()):
        return
    print("\nTest 1, registered rows: every coefficient, in percentage points of CAR per unit of the term\n")
    print("| Term | V1 coefficient | 95% interval | t | V2 coefficient | 95% interval | t |")
    print("|---|---:|---|---:|---:|---|---:|")
    names = list(t1["V1"]["coefficients"])
    order = [n for n in TERMS if n in names] + sorted(n for n in names if n not in TERMS)
    for n in order:
        label = TERMS.get(n) or (f"{TERMS[n[:-8]].split(' (')[0].split(',')[0]}: missing, 0 or 1" if n.endswith("_missing") else n)
        cells = []
        for v in ("V1", "V2"):
            c = t1[v]["coefficients"].get(n)
            cells += [pct(c["coef"]), ci(c["ci95"]), f"{c['t']:+.2f}"] if c else ["left out", "", ""]
        print(f"| {label} | " + " | ".join(cells) + " |")
    print(f"\nR2: V1 {t1['V1']['r2']:.3f}, V2 {t1['V2']['r2']:.3f}. Standard deviation of the CAR: {pct(t1['V1']['car_sd'])[1:]}%; "
          f"of p: {t1['V1']['p_sd']:.3f} (mean {t1['V1']['p_mean']:.3f}).")
    print("\nTest 2, registered rows: factor loadings of the daily long-short return (gross)\n")
    print("| Regression | Factor | Loading | 95% interval | t |")
    print("|---|---|---:|---|---:|")
    for v, label in (("V1", "V1, FF3 + momentum"), ("V4", "V4, FF5 + momentum")):
        g = t2[v]["gross"]
        for f in g["factors"]:
            c = g["loadings"][f]
            print(f"| {label} | {FACTORS.get(f, f)} | {c['coef']:+.2f} | {ci(c['ci95'], 1.0)} | {c['t']:+.2f} |")
    print("\nPrecision, registered rows (from the standard errors of V1)\n")
    print("| Test | Unit | Estimate | Standard error | Half-width of the 95% interval | Effect found with a probability of 80% (2.8 standard errors) |")
    print("|---|---|---:|---:|---:|---:|")
    b = t1["V1"]["b"]
    print(f"| Test 1, V1 | points of CAR per 0.1 of p | {10 * b['coef']:+.2f} | {10 * b['se']:.2f} | "
          f"{5 * (b['ci95'][1] - b['ci95'][0]):.2f} | {10 * POWER * b['se']:.2f} |")
    g = t2["V1"]["gross"]
    se = 252 * g["alpha_daily"]["se"]
    a = g["alpha_annual"]
    print(f"| Test 2, V1 gross | alpha, % a year | {pct(a['coef'])} | {100 * se:.2f} | {50 * (a['ci95'][1] - a['ci95'][0]):.2f} | "
          f"{100 * POWER * se:.2f} |")


if __name__ == "__main__":
    main(sys.argv[1])
