"""Phase B1 + B4: expected filing set from the stored submissions snapshots vs stored filings (both directions); entity continuity.

Reads all 83 submissions objects (17 MB) fully, verifies their sha256 vs metadata (covers the C1 'submissions' sample).
"""
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import date

import common
from common import AUDIT, ROOT, load_inventory

common.check_account()
inv = load_inventory()
raw = [r for r in inv if r["prefix"] == "raw"]
uni = {r["cik"]: r for r in csv.DictReader(open(f"{ROOT}/data/universe/universe.csv")) if r["included"] == "true"}
label = {r["cik"]: r["ticker"] for r in csv.DictReader(open(f"{ROOT}/data/universe/universe_ingest.csv"))}
START = "2016-01-01"

# ---------------------------------------------------------------- read submissions
subs = defaultdict(lambda: {"main": None, "pages": {}})
sha_bad = []
for r in raw:
    if r["source_type"] != "submissions":
        continue
    h = hashlib.sha256(); buf = []
    for c in common.stream(r["name"], generation=r["generation"]):
        h.update(c); buf.append(c)
    data = b"".join(buf)
    if h.hexdigest() != r["sha256"] or len(data) != int(r["size"]):
        sha_bad.append(r["name"])
    j = json.loads(data)
    fn = r["name"].rsplit("/", 1)[-1]
    if fn == f"CIK{r['cik']}.json":
        subs[r["cik"]]["main"] = j
    else:
        subs[r["cik"]]["pages"][fn] = j
print("submissions read:", sum(1 + len(v["pages"]) for v in subs.values()), "sha mismatches:", len(sha_bad), sha_bad)


def rows_of(block):
    keys = list(block)
    n = len(block["accessionNumber"])
    for i in range(n):
        yield {k: block[k][i] for k in keys}


index = {}  # cik -> {acc: row}
page_cov = []
page_rows = []
for cik, v in subs.items():
    m = v["main"]
    allrows = {}
    for row in rows_of(m["filings"]["recent"]):
        allrows[row["accessionNumber"]] = row
    listed = [f["name"] for f in m["filings"].get("files", [])]
    stored_pages = sorted(v["pages"])
    for fn, pj in v["pages"].items():
        for row in rows_of(pj):
            allrows[row["accessionNumber"]] = row
    index[cik] = allrows
    for fmeta in m["filings"].get("files", []):
        page_rows.append({"cik": cik, "ticker": label[cik], "page": fmeta["name"], "filingFrom": fmeta.get("filingFrom"), "filingTo": fmeta.get("filingTo"),
                          "stored": fmeta["name"] in v["pages"]})
    ds = sorted(x["filingDate"] for x in allrows.values())
    page_cov.append({"cik": cik, "ticker": label[cik], "pages_listed_in_main": len(listed), "pages_stored": len(stored_pages),
                     "listed_eq_stored": sorted(listed) == stored_pages, "n_index_rows": len(allrows),
                     "earliest_index_filing": ds[0], "latest_index_filing": ds[-1], "recent_rows": len(m["filings"]["recent"]["accessionNumber"])})
bad_pages = [p for p in page_cov if not p["listed_eq_stored"]]
print("CIKs where listed pages != stored pages:", len(bad_pages))
with open(f"{AUDIT}/b1_index_pages.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(page_rows[0])); w.writeheader(); w.writerows(page_rows)
unstored_in_window = [p for p in page_rows if not p["stored"] and (p["filingTo"] or "") >= START]
print("unstored pages:", sum(1 for p in page_rows if not p["stored"]), "of", len(page_rows), "| unstored pages whose newest filing >= 2016-01-01:", len(unstored_in_window), unstored_in_window[:5])
# stored pages must be a contiguous prefix of the listed order (no hole between recent block and oldest stored page)
holes = []
for cik in label:
    lst = [p for p in page_rows if p["cik"] == cik]
    flags = [p["stored"] for p in lst]
    if flags != sorted(flags, reverse=True):
        holes.append((label[cik], flags))
print("CIKs with a hole (stored page after an unstored one):", holes)

# ---------------------------------------------------------------- expected set
def has202(items):
    return "2.02" in [x.strip() for x in (items or "").split(",")]


def meets(row):
    f = row["form"]
    if row["filingDate"] < START:
        return False
    if not row.get("primaryDocument"):
        return False
    if f in ("10-K", "10-Q"):
        return True
    return f == "8-K" and has202(row.get("items"))


stored = defaultdict(dict)
for r in raw:
    if r["source_type"] in ("10-K", "10-Q", "8-K-2.02"):
        stored[r["cik"]][r["accession"]] = r
missing, extra, fieldmm = [], [], []
n_expected = 0
excluded_counts = Counter()
nopd = []
for cik in sorted(label):
    exp = {a: row for a, row in index[cik].items() if meets(row)}
    n_expected += len(exp)
    st = stored[cik]
    for a in sorted(set(exp) - set(st)):
        row = exp[a]
        missing.append([cik, label[cik], "MISSING_in_raw", a, row["form"], row["filingDate"], row.get("items", ""), row.get("primaryDocument", "")])
    for a in sorted(set(st) - set(exp)):
        r = st[a]
        row = index[cik].get(a)
        note = "not in SEC index" if row is None else f"index says form={row['form']} filed={row['filingDate']} items={row.get('items','')!r} primaryDoc={row.get('primaryDocument','')!r}"
        extra.append([cik, label[cik], "EXTRA_in_raw", a, r["form"], r["filing_date"], r["items"], r["name"].rsplit("/", 1)[-1], note])
    for a in sorted(set(st) & set(exp)):
        r, row = st[a], exp[a]
        for name_, s_, e_ in (("form", r["form"], row["form"]), ("filing_date", r["filing_date"], row["filingDate"]),
                              ("report_date", r["report_date"], row.get("reportDate", "")), ("items(8-K)", r["items"] if r["form"] == "8-K" else "", row.get("items", "") if r["form"] == "8-K" else ""),
                              ("published_at_vs_acceptanceDateTime", r["published_at"], row.get("acceptanceDateTime", "")),
                              ("primary_document(10-K/Q)", r["name"].rsplit("/", 1)[-1] if r["form"] != "8-K" else "", row.get("primaryDocument", "") if r["form"] != "8-K" else "")):
            if s_ != e_:
                fieldmm.append([cik, label[cik], a, name_, s_, e_])
    # what the index holds in the window that we intentionally do not store
    for a, row in index[cik].items():
        if row["filingDate"] >= START and a not in exp:
            k = row["form"] + (" (2.02)" if row["form"] in ("8-K", "8-K/A") and has202(row.get("items")) else "")
            excluded_counts[k] += 1
            if row["form"] in ("10-K", "10-Q") or (row["form"] == "8-K" and has202(row.get("items"))):
                nopd.append([cik, label[cik], a, row["form"], row["filingDate"], row.get("items", ""), "no primaryDocument"])

with open(f"{AUDIT}/b1_missing_extra.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["cik", "ticker", "direction", "accession", "form", "filing_date", "items", "primary/stored_file", "note"])
    for m in missing:
        w.writerow(m + [""])
    for e in extra:
        w.writerow(e)
with open(f"{AUDIT}/b1_field_mismatches.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["cik", "ticker", "accession", "field", "stored_metadata", "sec_index"]); w.writerows(fieldmm)
with open(f"{AUDIT}/b1_index_coverage.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(page_cov[0])); w.writeheader(); w.writerows(page_cov)

stored_n = sum(len(v) for v in stored.values())
print(f"expected={n_expected} stored={stored_n} missing={len(missing)} extra={len(extra)} field_mismatch_rows={len(fieldmm)}")
print("field mismatch by field:", Counter(x[3] for x in fieldmm))
print("index forms in window NOT stored (by design):", dict(excluded_counts.most_common(15)))
print("in-scope forms lacking primaryDocument:", len(nopd))
print("earliest index filing per CIK > 2016-01-04 :", [(p["ticker"], p["earliest_index_filing"]) for p in page_cov if p["earliest_index_filing"] > "2016-01-04"])
print("pages listed != stored:", bad_pages[:5])

with open(f"{AUDIT}/b1_index_rows_8k_10x.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["cik", "ticker", "accession", "form", "filingDate", "reportDate", "acceptanceDateTime", "items", "primaryDocument", "primaryDocDescription"])
    for cik in sorted(label):
        for a, row in index[cik].items():
            if row["filingDate"] >= START and (row["form"].startswith("8-K") or row["form"].startswith("10-K") or row["form"].startswith("10-Q")):
                w.writerow([cik, label[cik], a, row["form"], row["filingDate"], row.get("reportDate", ""), row.get("acceptanceDateTime", ""), row.get("items", ""), row.get("primaryDocument", ""), row.get("primaryDocDescription", "")])

# ---------------------------------------------------------------- B4 entity continuity
INVEST_FORMS = {"N-CSR", "N-CSRS", "N-PORT", "N-CEN", "N-Q", "NSAR-A", "NSAR-B", "N-30B-2", "N-30D", "N-8F", "24F-2NT", "N-2"}  # N-PX excluded: filed by ordinary operating companies (say-on-pay votes)
import re


def norm_name(n):
    n = re.sub(r"[^a-z0-9 ]", "", (n or "").lower())
    return " ".join(w for w in n.split() if w not in ("inc", "corp", "mo", "de", "new", "co", "company"))

cont = []
for cik in sorted(label):
    m = subs[cik]["main"]
    fn = [x for x in m.get("formerNames", [])]
    in_win = [x for x in fn if (x.get("to") or "")[:10] >= START]
    cosmetic = all(norm_name(x["name"]) == norm_name(m.get("name")) for x in in_win) if in_win else None
    rows = index[cik].values()
    inv_forms = Counter(r["form"] for r in rows if r["form"] in INVEST_FORMS and r["filingDate"] >= START)
    u = uni[cik]
    sic_changed = str(m.get("sic")) != u["sic"] and u["sic"] != "NA"
    name_changed = m.get("name", "").lower() != u["sec_name"].lower()
    change_date = max([(x.get("to") or "")[:10] for x in in_win], default="")
    if inv_forms and not change_date:
        change_date = min(r["filingDate"] for r in rows if r["form"] in INVEST_FORMS and r["filingDate"] >= START)
    if not (in_win or inv_forms or sic_changed):
        continue
    st = stored[cik]
    before = Counter(); after = Counter()
    for a, r in st.items():
        (before if r["filing_date"] <= change_date else after)[r["source_type"]] += 1
    cont.append({"cik": cik, "ticker": label[cik], "sec_name_now": m.get("name"), "universe_sec_name": u["sec_name"],
                 "formerNames_in_window": json.dumps([{"name": x["name"], "to": (x.get("to") or "")[:10]} for x in in_win]), "name_change_cosmetic_only": cosmetic,
                 "sic_now": m.get("sic"), "sic_universe": u["sic"], "entityType": m.get("entityType"),
                 "investment_company_forms_in_window": json.dumps(dict(inv_forms)), "change_date": change_date,
                 "stored_before_10K": before["10-K"], "stored_before_10Q": before["10-Q"], "stored_before_8K": before["8-K-2.02"],
                 "stored_after_10K": after["10-K"], "stored_after_10Q": after["10-Q"], "stored_after_8K": after["8-K-2.02"],
                 "universe_stopped": u["stopped_sec_reporting_date"], "universe_last_10k_10q": u["last_10k_10q"]})
with open(f"{AUDIT}/b4_entity_continuity.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(cont[0])); w.writeheader(); w.writerows(cont)
print("B4 rows:", len(cont))
for c in cont:
    print(c["ticker"], c["sec_name_now"], "| former in window:", c["formerNames_in_window"][:160], "| cosmetic:", c["name_change_cosmetic_only"], "| invest forms:", c["investment_company_forms_in_window"], "| change", c["change_date"],
          "| before 10K/10Q/8K", c["stored_before_10K"], c["stored_before_10Q"], c["stored_before_8K"], "after", c["stored_after_10K"], c["stored_after_10Q"], c["stored_after_8K"])
# other name/entity information for all 50 for context
json.dump({cik: {"name": subs[cik]["main"].get("name"), "formerNames": subs[cik]["main"].get("formerNames"), "sic": subs[cik]["main"].get("sic"),
                 "tickers": subs[cik]["main"].get("tickers"), "exchanges": subs[cik]["main"].get("exchanges"), "entityType": subs[cik]["main"].get("entityType"),
                 "fiscalYearEnd": subs[cik]["main"].get("fiscalYearEnd")} for cik in label}, open(f"{AUDIT}/b4_submissions_entities.json", "w"), indent=1)
