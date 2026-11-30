"""M4-04.5, M4-04.6: the tables of `README.md`, from a results file of `python -m src.eval.trading_tests`.

    python3 docs/evidence/ms4/trading/tests/tables.py docs/evidence/ms4/trading/tests/results_development.json

Returns are printed in percent; b in percentage points of CAR for a probability higher by 0.1 (ten points)."""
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


def main(path):
    r = json.load(open(path))
    sets = [("registered (`p`)", r["registered"])] + [(f"V5 {f} (`p_families`)", x) for f, x in r["families"].items()]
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


if __name__ == "__main__":
    main(sys.argv[1])
