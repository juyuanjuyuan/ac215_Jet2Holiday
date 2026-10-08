"""Phase A.3–A.7 — analyse inventory.csv (no bucket reads at all)."""
import csv
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from urllib.parse import urlparse

from common import AUDIT, ROOT, load_inventory

inv = load_inventory()
uni = {r["cik"]: r["ticker"] for r in csv.DictReader(open(f"{ROOT}/data/universe/universe_ingest.csv"))}
uni_rows = list(csv.DictReader(open(f"{ROOT}/data/universe/universe_ingest.csv")))
runs = json.load(open(f"{AUDIT}/runs_reports.json"))
out = {}
anom = []  # (check, name, detail)


def A(check, name, detail=""):
    anom.append((check, name, detail))


def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


# ---------------------------------------------------------------- A.3
by_prefix = Counter(); by_prefix_b = Counter()
by_pt = Counter(); by_pt_b = Counter()
for r in inv:
    p = r["prefix"]; sz = int(r["size"] or 0)
    by_prefix[p] += 1; by_prefix_b[p] += sz
    by_pt[(p, r["source_type"] or "(none)")] += 1; by_pt_b[(p, r["source_type"] or "(none)")] += sz
out["by_prefix"] = {p: [by_prefix[p], by_prefix_b[p]] for p in by_prefix}
out["by_prefix_source_type"] = {f"{p}|{t}": [by_pt[(p, t)], by_pt_b[(p, t)]] for (p, t) in sorted(by_pt)}
out["unexpected_prefixes"] = sorted(set(by_prefix) - {"raw", "pilot", "runs"})
out["zero_byte"] = [r["name"] for r in inv if int(r["size"] or 0) == 0]
out["trailing_slash"] = [r["name"] for r in inv if r["name"].endswith("/")]
out["nonstandard_class"] = Counter(r["storageClass"] for r in inv)
out["content_encoding"] = Counter(r["contentEncoding"] or "(none)" for r in inv)
out["content_type"] = Counter((r["prefix"], r["contentType"]) for r in inv).most_common()
out["retention_holds"] = sum(1 for r in inv if r["temporaryHold"] or r["eventBasedHold"] or r["retentionExpirationTime"])
out["customTime"] = sum(1 for r in inv if r["customTime"])
out["kms"] = sum(1 for r in inv if r["kmsKeyName"])
out["extra_meta_keys"] = Counter(r["extra_meta_keys"] for r in inv if r["extra_meta_keys"]).most_common(5)

BASE_REQ = ["source_type", "source_url", "cik", "ticker", "license", "sha256", "retrieved_at", "fetcher"]
FILING_REQ = ["accession", "form", "items", "filing_date", "report_date", "published_at"]
FILING_TYPES = {"10-K", "10-Q", "8-K-2.02"}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$")
ACC = re.compile(r"^\d{10}-\d{2}-\d{6}$")
missing = Counter(); empty = Counter(); malformed = Counter()
scoped = [r for r in inv if r["prefix"] in ("raw", "pilot")]
for r in scoped:
    st = r["source_type"]
    req = BASE_REQ + (FILING_REQ if st in FILING_TYPES else [])
    for k in req:
        if r[k] == "":
            # can't distinguish absent from empty in CSV; use raw listing below for absent vs empty
            empty[(r["prefix"], st or "(none)", k)] += 1
    def bad(k, why):
        malformed[(r["prefix"], st, k, why)] += 1; A("malformed", r["name"], f"{k}: {why} = {r[k]!r}")
    if r["cik"] and not re.fullmatch(r"\d{10}", r["cik"]): bad("cik", "not 10 digits")
    if r["accession"] and not ACC.match(r["accession"]): bad("accession", "bad pattern")
    for k in ("filing_date", "report_date"):
        if r[k] and not DATE.match(r[k]): bad(k, "not ISO date")
    for k in ("published_at", "retrieved_at"):
        if r[k] and not DT.match(r[k]): bad(k, "not ISO datetime")
    if r["license"] != "sec_public": bad("license", "not sec_public")
    if r["source_url"]:
        u = urlparse(r["source_url"]); h = (u.hostname or "")
        if not (h == "sec.gov" or h.endswith(".sec.gov")) or u.scheme != "https": bad("source_url", "host/scheme not SEC")
    if r["sha256"] and not re.fullmatch(r"[0-9a-f]{64}", r["sha256"]): bad("sha256", "not 64 hex")
    if st not in ("10-K", "10-Q", "8-K-2.02", "submissions", "companyfacts"): bad("source_type", "unexpected value")
out["empty_required_by(prefix,type,key)"] = {"|".join(k): v for k, v in sorted(empty.items())}
out["malformed"] = {"|".join(map(str, k)): v for k, v in sorted(malformed.items())}

# absent-vs-empty from the raw listing
import gzip
absent = Counter()
for line in gzip.open(f"{AUDIT}/inventory_raw.jsonl.gz", "rt"):
    it = json.loads(line)
    if it["name"].split("/")[0] not in ("raw", "pilot"): continue
    m = it.get("metadata") or {}
    st = m.get("source_type")
    req = BASE_REQ + (FILING_REQ if st in FILING_TYPES else [])
    for k in req:
        if k not in m: absent[(it["name"].split("/")[0], st or "(none)", k)] += 1
out["ABSENT_required_keys"] = {"|".join(k): v for k, v in sorted(absent.items())}

# ---------------------------------------------------------------- A.4  R1
raw = [r for r in inv if r["prefix"] == "raw"]
pilot = [r for r in inv if r["prefix"] == "pilot"]
def path_cik(name):
    p = name.split("/")
    if p[1] == "edgar" and len(p) > 2: return p[2]
    if p[1] == "edgar-index": return p[3] if len(p) > 3 else None
    if p[1] == "edgar-xbrl": return p[3] if len(p) > 3 else None
raw_subprefixes = Counter("/".join(r["name"].split("/")[:2]) for r in raw)
out["raw_subprefixes"] = dict(raw_subprefixes)
pilot_subprefixes = Counter("/".join(r["name"].split("/")[:2]) for r in pilot)
out["pilot_subprefixes"] = dict(pilot_subprefixes)
ciks = defaultdict(set)
for r in raw:
    ciks[r["name"].split("/")[1]].add(path_cik(r["name"]))
allc = set().union(*ciks.values())
out["R1"] = dict(
    universe_ciks=len(uni), universe_csv_rows=len(uni_rows), csv_dup_cik=[k for k, v in Counter(x["cik"] for x in uni_rows).items() if v > 1],
    csv_dup_ticker=[k for k, v in Counter(x["ticker"] for x in uni_rows).items() if v > 1],
    ciks_per_tree={k: len(v) for k, v in ciks.items()},
    missing_vs_universe={k: sorted(set(uni) - v) for k, v in ciks.items()},
    extra_vs_universe={k: sorted(v - set(uni)) for k, v in ciks.items()},
    union_missing=sorted(set(uni) - allc), union_extra=sorted(allc - set(uni)),
)
tick_mismatch = [(r["name"], r["cik"], r["ticker"], uni.get(r["cik"])) for r in raw if uni.get(r["cik"]) != r["ticker"]]
cikpath_mismatch = [(r["name"], r["cik"], path_cik(r["name"])) for r in raw if r["cik"] != path_cik(r["name"])]
out["R1"]["ticker_mismatch_objects"] = len(tick_mismatch)
out["R1"]["ticker_mismatch_sample"] = tick_mismatch[:10]
out["R1"]["cik_meta_vs_path_mismatch"] = len(cikpath_mismatch)
for t in tick_mismatch: A("R1-ticker", t[0], f"meta cik={t[1]} ticker={t[2]!r} csv={t[3]!r}")
for t in cikpath_mismatch: A("R1-cikpath", t[0], f"meta cik={t[1]} path cik={t[2]}")
pilot_labels = sorted({(r["cik"], r["ticker"]) for r in pilot})
out["pilot_cik_ticker_labels"] = pilot_labels
raw_labels = {(r["cik"], r["ticker"]) for r in raw}
out["pilot_labels_in_raw_with_same_label"] = [x for x in pilot_labels if x in raw_labels]
out["pilot_ciks_not_in_universe"] = [x for x in pilot_labels if x[0] not in uni]
out["pilot_tickers_appearing_as_raw_ticker"] = sorted({r["ticker"] for r in raw} & {t for _, t in pilot_labels})
out["raw_tickers_not_in_csv_labels"] = sorted({r["ticker"] for r in raw} - set(uni.values()))

# ---------------------------------------------------------------- A.5  R2/R3
fil = [r for r in raw if r["source_type"] in FILING_TYPES]
out["raw_filings"] = len(fil)
fd = sorted(r["filing_date"] for r in fil if r["filing_date"])
out["filing_date_min_max"] = [fd[0], fd[-1]] if fd else None
out["by_form"] = Counter(r["form"] for r in fil)
out["by_source_type_x_form"] = Counter((r["source_type"], r["form"]) for r in fil)
bad8 = [r["name"] for r in fil if r["source_type"] == "8-K-2.02" and "2.02" not in [x.strip() for x in r["items"].split(",")]]
out["8K_without_2.02_in_items"] = bad8
amend = [r["name"] for r in fil if r["form"].endswith("/A") or "/A" in r["form"]]
out["amendments"] = amend
out["form_vs_source_type_inconsistent"] = [r["name"] for r in fil if {"10-K": "10-K", "10-Q": "10-Q", "8-K-2.02": "8-K"}[r["source_type"]] != r["form"]]
out["filing_date_before_2016"] = [r["name"] for r in fil if r["filing_date"] < "2016-01-01"]
run_end = max(ts(v["run_at"]) for k, v in runs.items() if v["args"]["prefix"] == "raw/")
out["filing_date_after_run_date"] = [r["name"] for r in fil if r["filing_date"] > run_end.date().isoformat()]
cf = [r for r in raw if r["source_type"] == "companyfacts"]
cf_by = defaultdict(list)
for r in cf: cf_by[path_cik(r["name"])].append(r["name"])
out["companyfacts_per_cik_hist"] = Counter(len(v) for v in cf_by.values())
out["companyfacts_missing_ciks"] = sorted(set(uni) - set(cf_by))
out["companyfacts_dates"] = Counter(v[0].split("/")[-1] for v in cf_by.values())
sub = [r for r in raw if r["source_type"] == "submissions"]
sub_by = defaultdict(list)
for r in sub: sub_by[path_cik(r["name"])].append(r["name"])
out["submissions_files_per_cik_hist"] = Counter(len(v) for v in sub_by.values())
out["submissions_snapshot_dates_per_cik_hist"] = Counter(len({n.split("/")[4] for n in v}) for v in sub_by.values())
out["submissions_dates"] = Counter(n.split("/")[4] for v in sub_by.values() for n in v)
out["submissions_missing_main_file"] = [c for c, v in sub_by.items() if not any(n.endswith(f"CIK{c}.json") for n in v)]
out["submissions_ciks_missing"] = sorted(set(uni) - set(sub_by))
out["submissions_ciks_with_extra_pages"] = {c: len(v) for c, v in sub_by.items() if len(v) > 1}
out["submissions_filenames_examples"] = sorted({n.split("/")[-1].replace(c, "<CIK>") for c, v in sub_by.items() for n in v})[:8]
out["raw_edgar_files_per_accession_hist"] = Counter(Counter("/".join(r["name"].split("/")[:4]) for r in raw if r["name"].startswith("raw/edgar/")).values())
out["raw_edgar_file_extensions"] = Counter((r["source_type"], r["name"].rsplit(".", 1)[-1]) for r in raw if r["name"].startswith("raw/edgar/"))
# duplicate accessions
acc_paths = defaultdict(set)
for r in fil: acc_paths[r["accession"]].add(r["name"])
out["accession_stored_more_than_once"] = {a: sorted(v) for a, v in acc_paths.items() if len(v) > 1}

# ---------------------------------------------------------------- A.6  R5 metadata-level
out["raw_metageneration_not_1"] = [r["name"] for r in raw if r["metageneration"] != "1"]
out["all_metageneration_not_1"] = [r["name"] for r in inv if r["metageneration"] != "1"]
out["raw_updated_ne_created"] = [(r["name"], r["timeCreated"], r["updated"]) for r in raw if r["updated"] != r["timeCreated"]]
out["all_updated_ne_created"] = sum(1 for r in inv if r["updated"] != r["timeCreated"])
def window(prefix_arg):
    return sorted((ts(v["run_at"]), k, v) for k, v in runs.items() if v["args"]["prefix"] == prefix_arg)
rw = window("raw/"); pw = window("pilot/")
def spans(rows):
    t = sorted(ts(r["timeCreated"]) for r in rows)
    return [t[0].isoformat(), t[-1].isoformat()] if t else None
out["raw_timeCreated_span"] = spans(raw)
out["pilot_timeCreated_span"] = spans(pilot)
out["runs_timeCreated_span"] = spans([r for r in inv if r["prefix"] == "runs"])
out["run_report_run_at"] = {k: [v["args"]["prefix"], v["run_at"], v["sec_requests"], v["stats"]] for _, k, v in sorted(rw + pw)}
# windows: run_at is when the report was written (== report object timeCreated to the second) i.e. run END.
rep_created = {r["name"]: r["timeCreated"] for r in inv if r["prefix"] == "runs"}
out["run_at_vs_report_object_timeCreated"] = {k: [v["run_at"], rep_created.get(k)] for _, k, v in sorted(rw + pw)}
full_end = rw[0][0]  # first raw/ run = the creating run
full_start_lb = full_end.timestamp() - rw[0][2]["sec_requests"] / 5.0
out["raw_created_run_start_lower_bound_(end-requests/5rps)"] = datetime.fromtimestamp(full_start_lb, timezone.utc).isoformat()
out["raw_created_after_creating_run_end"] = [r["name"] for r in raw if ts(r["timeCreated"]) > full_end.replace(microsecond=0).replace(second=full_end.second) + __import__("datetime").timedelta(seconds=2)]
out["raw_created_before_start_lb"] = [r["name"] for r in raw if ts(r["timeCreated"]).timestamp() < full_start_lb]
pil_end = pw[0][0]
out["pilot_created_after_first_pilot_run_end"] = [r["name"] for r in pilot if ts(r["timeCreated"]) > pil_end + __import__("datetime").timedelta(seconds=2)]
# retrieved_at vs timeCreated
lag = []
for r in scoped:
    if r["retrieved_at"]:
        try: lag.append((ts(r["timeCreated"]) - ts(r["retrieved_at"])).total_seconds())
        except Exception: pass
lag.sort()
out["retrieved_at_to_timeCreated_lag_s_min_med_max"] = [lag[0], lag[len(lag) // 2], lag[-1]] if lag else None
out["retrieved_at_after_timeCreated"] = sum(1 for x in lag if x < -1)
out["fetcher_values"] = Counter(r["fetcher"] for r in scoped)

# ---------------------------------------------------------------- A.7  R6 path/url consistency
def unpad(c): return str(int(c))
r6 = Counter()
for r in fil:
    p = r["name"].split("/")
    cikp, accp, fn = p[2], p[3], p[-1]
    acc = r["accession"]; nodash = acc.replace("-", "")
    url = r["source_url"]
    acc_dir_ok = accp in (acc, nodash)
    if not acc_dir_ok: r6["path_accession_ne_meta"] += 1; A("R6-acc-path", r["name"], f"path={accp} meta={acc}")
    if cikp != r["cik"]: r6["path_cik_ne_meta"] += 1
    if nodash not in url.replace("-", ""): r6["url_missing_accession"] += 1; A("R6-url-acc", r["name"], url)
    if f"/data/{unpad(r['cik'])}/" not in url: r6["url_missing_cik"] += 1; A("R6-url-cik", r["name"], url)
    if url.rsplit("/", 1)[-1] != fn: r6["url_basename_ne_filename"] += 1; A("R6-url-file", r["name"], f"{url} vs {fn}")
    if accp != acc: r6["path_accession_dir_nodash_form"] += 1
    if r["source_type"] == "8-K-2.02" and not fn.endswith(".txt"): r6["8k_not_txt"] += 1
    if r["source_type"] in ("10-K", "10-Q") and fn.endswith(".txt"): r6["10x_is_txt"] += 1
for r in sub:
    if f"CIK{r['cik']}" not in r["source_url"] and "submissions" not in r["source_url"]: r6["sub_url_odd"] += 1
    if r["cik"] != path_cik(r["name"]): r6["sub_cik_path"] += 1
for r in cf:
    if r["source_url"] != f"https://data.sec.gov/api/xbrl/companyfacts/CIK{r['cik']}.json": r6["cf_url_odd"] += 1; A("R6-cf-url", r["name"], r["source_url"])
out["R6_path_url_consistency"] = dict(r6)
out["source_url_patterns"] = Counter((r["source_type"], re.sub(r"\d+", "#", urlparse(r["source_url"]).path) if r["source_url"] else "") for r in raw).most_common(12)
# filings: dates vs. run
out["filing_meta_empty_counts"] = {k: sum(1 for r in fil if r[k] == "") for k in FILING_REQ}
out["published_at_format_examples"] = Counter(re.sub(r"\d", "#", r["published_at"]) for r in fil)
out["report_date_empty_by_type"] = Counter(r["source_type"] for r in fil if not r["report_date"])
out["items_examples_by_type"] = {t: Counter(r["items"] for r in fil if r["source_type"] == t).most_common(4) for t in FILING_TYPES}

def norm(o):
    if isinstance(o, dict):
        return {("|".join(map(str, k)) if isinstance(k, tuple) else str(k)): norm(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [norm(x) for x in o]
    return o


out = norm(out)
json.dump(out, open(f"{AUDIT}/phaseA_summary.json", "w"), indent=1, default=str)
with open(f"{AUDIT}/phaseA_anomalies.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["check", "object", "detail"]); w.writerows(anom)
print(json.dumps(out, indent=1, default=str))
print("anomalies:", len(anom), Counter(a[0] for a in anom))
