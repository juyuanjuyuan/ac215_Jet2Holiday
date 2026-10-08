"""Misc independent checks: live SEC API vs stored snapshot (source of the 'Z' mislabel), DST ambiguity for the proposed rule,
pilot-vs-raw comparison, hosts, JSON cik-vs-path, largest objects."""
import csv
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import common
from common import AUDIT, ROOT, load_inventory

common.check_account()
ET = ZoneInfo("America/New_York")
inv = load_inventory()
raw = [r for r in inv if r["prefix"] == "raw"]
pilot = [r for r in inv if r["prefix"] == "pilot"]
out = {}

# 1) live SEC submissions API vs stored snapshot for a (b) company (DISH) and an (a) company (FISV)
sec = common.sec()
res = {}
for t, cik in (("DISH", "0001001082"), ("FISV", "0000798354")):
    stored = next(r for r in raw if r["name"] == f"raw/edgar-index/submissions/{cik}/2026-09-29/CIK{cik}.json")
    snap = json.loads(b"".join(common.stream(stored["name"], generation=stored["generation"])))
    live = json.loads(sec.get(f"https://data.sec.gov/submissions/CIK{cik}.json"))
    a = dict(zip(snap["filings"]["recent"]["accessionNumber"], snap["filings"]["recent"]["acceptanceDateTime"]))
    b = dict(zip(live["filings"]["recent"]["accessionNumber"], live["filings"]["recent"]["acceptanceDateTime"]))
    common_acc = set(a) & set(b)
    res[t] = {"snapshot_rows": len(a), "live_rows": len(b), "overlap": len(common_acc), "acceptanceDateTime_differs": sum(1 for k in common_acc if a[k] != b[k]),
              "example": [(k, a[k]) for k in list(common_acc)[:2]], "json_cik_field": snap.get("cik"), "path_cik": cik}
out["live_vs_snapshot"] = res

# 2) JSON cik vs path (submissions main + companyfacts) -- companyfacts from the full pass
cf_bad = []
for l in open(f"{AUDIT}/fullpass_results.jsonl"):
    r = json.loads(l)
    if r["source_type"] == "companyfacts":
        cik_path = r["name"].split("/")[3]
        if int(r["d3"]["cik"]) != int(cik_path): cf_bad.append((r["name"], r["d3"]["cik"]))
out["companyfacts_json_cik_ne_path"] = cf_bad
sub_bad = []
for r in raw:
    if r["source_type"] == "submissions" and r["name"].endswith(f"CIK{r['cik']}.json"):
        j = json.loads(b"".join(common.stream(r["name"], generation=r["generation"])))
        if int(j["cik"]) != int(r["cik"]): sub_bad.append(r["name"])
out["submissions_json_cik_ne_path"] = sub_bad

# 3) DST ambiguity: (b)-group naive wall-clock times that are ambiguous/non-existent in America/New_York
c2 = list(csv.DictReader(open(f"{AUDIT}/c2_published_at_classification.csv")))
amb = []
for r in c2:
    if r["class"].startswith("(b)"):
        n = datetime.strptime(r["published_at"], "%Y-%m-%dT%H:%M:%S.000Z")
        a0 = n.replace(tzinfo=ET, fold=0).astimezone(timezone.utc); a1 = n.replace(tzinfo=ET, fold=1).astimezone(timezone.utc)
        rt = a0.astimezone(ET).replace(tzinfo=None)
        if a0 != a1 or rt != n: amb.append((r["ticker"], r["accession"], r["published_at"]))
out["b_group_dst_ambiguous_or_nonexistent"] = amb
out["b_group_counts_by_type"] = Counter(r["source_type"] for r in c2 if r["ticker"] in {"ALXN", "ATVI", "CELG", "CERN", "DISH", "ESRX", "FOXA", "SIRI", "WBA"})
out["b_group_referee_verified_by_type"] = Counter(r["source_type"] for r in c2 if r["ticker"] in {"ALXN", "ATVI", "CELG", "CERN", "DISH", "ESRX", "FOXA", "SIRI", "WBA"} and r["basis"])
out["one_pub_date_later_than_filing_date"] = [r for r in c2 if int(r["pub_date_minus_filing_date_days"]) > 0]

# 4) pilot vs raw
rawp = {r["name"][len("raw/"):]: r for r in raw}
same_path = [(p, rawp[p["name"][len("pilot/"):]]) for p in pilot if p["name"][len("pilot/"):] in rawp]
diff = Counter()
for p, r in same_path:
    for k in ("sha256", "ticker", "published_at", "source_url", "filing_date", "cik", "accession", "form", "items", "report_date", "license", "size"):
        if p[k] != r[k]: diff[k] += 1
out["pilot_objects"] = len(pilot); out["pilot_same_relative_path_in_raw"] = len(same_path); out["pilot_vs_raw_field_differences"] = dict(diff)
out["pilot_labels_for_shared_ciks"] = sorted({(p["cik"], p["ticker"], r["ticker"]) for p, r in same_path})
out["raw_metadata_referencing_pilot_or_gs"] = sum(1 for r in raw for k in ("source_url", "ticker", "fetcher", "sha256", "accession", "form", "items") if "pilot" in r[k].lower() or "gs://" in r[k].lower())
out["raw_extra_meta_keys"] = sum(1 for r in raw if r["extra_meta_keys"])
out["pilot_only_paths_not_in_raw"] = len(pilot) - len(same_path)
out["pilot_ciks_not_in_universe"] = sorted({p["cik"] for p in pilot} - {r["cik"] for r in raw})

# 5) hosts (raw + pilot)
out["source_url_hosts_raw"] = Counter(urlparse(r["source_url"]).hostname for r in raw)
out["source_url_hosts_pilot"] = Counter(urlparse(r["source_url"]).hostname for r in pilot)
out["license_values"] = Counter(r["prefix"] + "|" + r["license"] for r in inv if r["prefix"] != "runs")

# 6) largest 10
big = sorted(inv, key=lambda r: -int(r["size"]))[:10]
out["largest10"] = [(r["name"], int(r["size"])) for r in big]
with open(f"{AUDIT}/largest_10_objects.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["rank", "name", "size_bytes", "source_type", "ticker"])
    for i, r in enumerate(big, 1): w.writerow([i, r["name"], r["size"], r["source_type"], r["ticker"]])
sz = sorted(int(r["size"]) for r in raw)
out["raw_size_min_median_max"] = [sz[0], sz[len(sz) // 2], sz[-1]]
json.dump(out, open(f"{AUDIT}/misc_checks.json", "w"), indent=1, default=lambda o: dict(o) if isinstance(o, Counter) else str(o))
print(json.dumps(out, indent=1, default=lambda o: dict(o) if isinstance(o, Counter) else str(o)))
print("SEC requests this process:", sec.n_requests)
