import csv, json, sys, datetime as dt
rep = json.load(open(sys.argv[1]))
uni = {r["ticker_2015"]: r for r in csv.DictReader(open("data/universe/universe.csv")) if r["included"] == "true"}
ing = list(csv.DictReader(open("data/universe/universe_ingest.csv")))
today = dt.date(2026, 9, 28)
print(f"fetcher={rep['fetcher']} prefix={rep['args']['prefix']} universe_csv={rep['args'].get('universe_csv')} stats={rep['stats']} failures={len(rep['failures'])} sec_requests={rep['sec_requests']}")
print(f"{'tkr':5} {'cik':>10} {'10-K':>4} {'10-Q':>4} {'8-K':>4} {'tot':>4} | {'first_1016':10} {'last_1016':10} {'stopped':10} | yrs  exp10K exp10Q exp8K | flags")
tot = 0; flagged = []
for r in ing:
    t = r["ticker"]; e = rep["expected"].get(t, {}); u = uni[t]
    k, q, x = e.get("10-K", 0), e.get("10-Q", 0), e.get("8-K-2.02", 0); tot += k + q + x
    stop = u["stopped_sec_reporting_date"]; end = dt.date.fromisoformat(stop) if stop != "NA" else today
    yrs = (end - dt.date(2016, 1, 1)).days / 365.25
    ek, eq, ex = yrs, 3 * yrs, 4 * yrs
    fl = []
    for name, a, b in (("10-K", k, ek), ("10-Q", q, eq), ("8-K", x, ex)):
        if a == 0: fl.append(f"ZERO-{name}")
        elif abs(a - b) / b > 0.20: fl.append(f"{name}{(a-b)/b:+.0%}")
    if fl: flagged.append(t)
    print(f"{t:5} {r['cik']:>10} {k:4} {q:4} {x:4} {k+q+x:4} | {u['first_10k_10q_since_2016']:10} {u['last_10k_10q']:10} {stop:10} | {yrs:4.1f} {ek:6.1f} {eq:6.1f} {ex:5.1f} | {' '.join(fl)}")
print("companies in report:", len(rep["expected"]), "| filings total:", tot, "| non-filing would_create:", rep["stats"]["would_create"] - tot, "| flagged:", len(flagged))
print("missing from report:", [r["ticker"] for r in ing if r["ticker"] not in rep["expected"]])
