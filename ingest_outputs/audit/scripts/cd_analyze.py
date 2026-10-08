"""Analyse fullpass_results.jsonl: C1 (sha256), D1 (10-K/10-Q content), D2 (8-K exhibits -> 8k_exhibits.csv)."""
import csv
import json
from collections import Counter, defaultdict

from common import AUDIT, ROOT, load_inventory

inv = {r["name"]: r for r in load_inventory() if r["prefix"] == "raw"}
res = {}
for line in open(f"{AUDIT}/fullpass_results.jsonl"):
    r = json.loads(line)
    res[r["name"]] = r
label = {r["cik"]: r["ticker"] for r in csv.DictReader(open(f"{ROOT}/data/universe/universe_ingest.csv"))}
expected = {n for n, r in inv.items() if r["source_type"] in ("10-K", "10-Q", "8-K-2.02", "companyfacts")}
print("objects expected", len(expected), "results", len(res), "errors", sum("error" in r for r in res.values()), "missing", len(expected - set(res)))
out = {}

# ---------------------------------------------------------------- C1
sample = [r for r in csv.DictReader(open(f"{AUDIT}/c1_sample.csv"))]
s_non_sub = [s for s in sample if s["source_type"] != "submissions"]
bad_all = [n for n, r in res.items() if not r.get("sha_ok") or not r.get("size_ok")]
out["C1"] = {"streamed_objects": len(res), "sha_mismatch_or_size_mismatch_all": bad_all,
             "sample_total": len(sample), "sample_by_type": Counter(s["source_type"] for s in sample),
             "sample_non_submissions_verified_in_pass": sum(1 for s in s_non_sub if s["name"] in res),
             "sample_sha_mismatch": [s["name"] for s in s_non_sub if not res[s["name"]].get("sha_ok")],
             "sample_size_mismatch": [s["name"] for s in s_non_sub if not res[s["name"]].get("size_ok")],
             "bytes_streamed": sum(r.get("n_bytes", 0) for r in res.values())}

# ---------------------------------------------------------------- D1
d1rows = []
by_reason = defaultdict(list)
for n, r in sorted(res.items()):
    if r["source_type"] not in ("10-K", "10-Q"):
        continue
    x = r["d1"]; m = inv[n]; form = m["form"]
    row = {"name": n, "ticker": m["ticker"], "form": form, "filing_date": m["filing_date"], "report_date": m["report_date"], "size": int(m["size"]),
           "text_len": x["text_len"], "has_ix": x["has_ix"], "form_marker": x["form_marker"], "err_strings": "|".join(x["err_strings"]),
           "item_marker": x["item_marker"], "n_title": x["n_title"], "n_mdna_heading": x["n_mdna_heading"], "mdna_span_chars": x["mdna_span_chars"],
           "ibr_hint": x["mdna_ibr_hint"], "ibr_near_item": x["ibr_near_item"], "tail_html_close": x["tail_has_html_close"], "head": x.get("head") or "", "mdna_head_snip": x["mdna_head_snip"]}
    d1rows.append(row)
    if row["size"] <= 50_000: by_reason["size<=50KB"].append(row)
    if not (x["form_marker"] or x["has_ix"]): by_reason["no_cover_marker_and_no_ix"].append(row)
    if not x["form_marker"]: by_reason["no_FORM10-x_text_marker"].append(row)
    if x["err_strings"] if False else x["err_strings"]: by_reason["sec_error_string"].append(row)
    if not x["item_marker"]: by_reason["no_Item7/Item2_marker"].append(row)
    if x["n_title"] == 0: by_reason["no_MD&A_title"].append(row)
    if x["mdna_span_chars"] < 6000: by_reason["mdna_span<6000chars"].append(row)
    if not x["tail_has_html_close"]: by_reason["no_</html>_at_tail"].append(row)
out["D1_counts"] = {k: len(v) for k, v in by_reason.items()}
out["D1_n"] = len(d1rows)
out["D1_by_form"] = Counter(r["form"] for r in d1rows)
sizes = sorted(r["size"] for r in d1rows)
out["D1_size_min_median_max"] = [sizes[0], sizes[len(sizes) // 2], sizes[-1]]
with open(f"{AUDIT}/d1_periodic_docs.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(d1rows[0])); w.writeheader(); w.writerows(d1rows)

# MD&A suspects by company/year
susp = [r for r in d1rows if r["mdna_span_chars"] < 6000]
out["D1_suspects_by_company"] = Counter(r["ticker"] for r in susp).most_common()
with open(f"{AUDIT}/d1_mdna_suspects.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["ticker", "form", "filing_date", "report_date", "size", "n_mdna_title", "n_mdna_heading", "mdna_span_chars", "ibr_hint", "ibr_near_item", "name", "mdna_head_snip"])
    for r in sorted(susp, key=lambda r: (r["ticker"], r["filing_date"])):
        w.writerow([r["ticker"], r["form"], r["filing_date"], r["report_date"], r["size"], r["n_title"], r["n_mdna_heading"], r["mdna_span_chars"], r["ibr_hint"], r["ibr_near_item"], r["name"], r["mdna_head_snip"][:250]])

# ---------------------------------------------------------------- D2
d2rows = []
cls_count = Counter(); variants = Counter(); type_all = Counter()
for n, r in sorted(res.items()):
    if r["source_type"] != "8-K-2.02":
        continue
    x = r["d2"]; m = inv[n]
    types = x["types"]
    ex99 = [t for t in types if t.startswith("EX-99")]
    if "EX-99.1" in types: cls = "EX-99.1"
    elif ex99: cls = "other EX-99.x"
    else: cls = "no EX-99"
    cls_count[cls] += 1
    for t in ex99: variants[t] += 1
    for t in set(types): type_all[t] += 1
    kw = x["main_kw"] or {}
    body_results = bool(kw) and any(kw.get(k, 0) > 0 for k in ("results", "outlook", "guidance", "expects"))
    d2rows.append({"accession": m["accession"], "ticker": m["ticker"], "filing_date": m["filing_date"], "types": "|".join(types), "class": cls,
                   "ex99_variants": "|".join(ex99), "n_docs": len(types), "main_body_len": kw.get("text_len", ""), "main_kw_results": kw.get("results", ""), "main_kw_outlook": kw.get("outlook", ""),
                   "main_kw_guidance": kw.get("guidance", ""), "main_kw_expects": kw.get("expects", ""), "main_body_has_results_text": body_results if cls == "no EX-99" else "",
                   "hdr_type": x["hdr_type"], "hdr_accession_ok": x["hdr_accession"] == m["accession"], "hdr_cik_ok": m["cik"] in x["hdr_ciks"], "starts_sgml": x["starts_sgml"], "ends_sgml": x["ends_sgml"],
                   "err_strings": "|".join(x["err_strings"]), "hdr_items": "|".join(x["hdr_items"]), "size": m["size"], "name": n})
with open(f"{AUDIT}/8k_exhibits.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(d2rows[0])); w.writeheader(); w.writerows(d2rows)
noex = [r for r in d2rows if r["class"] == "no EX-99"]
out["D2"] = {"n": len(d2rows), "class_counts": cls_count, "class_pct": {k: round(100 * v / len(d2rows), 2) for k, v in cls_count.items()},
             "other_ex99_variants": {k: v for k, v in variants.items() if k != "EX-99.1"}, "ex99.1_present": variants["EX-99.1"],
             "no_ex99_count": len(noex), "no_ex99_body_has_results_text": sum(1 for r in noex if r["main_body_has_results_text"]),
             "no_ex99_body_no_results_text": sum(1 for r in noex if not r["main_body_has_results_text"]),
             "no_ex99_by_ticker": Counter(r["ticker"] for r in noex).most_common(),
             "no_ex99_types_examples": Counter(r["types"] for r in noex).most_common(8),
             "hdr_type_not_8K": sum(1 for r in d2rows if r["hdr_type"] != "8-K"), "hdr_accession_mismatch": sum(1 for r in d2rows if not r["hdr_accession_ok"]),
             "hdr_cik_mismatch": sum(1 for r in d2rows if not r["hdr_cik_ok"]), "not_starting_sgml": sum(1 for r in d2rows if not r["starts_sgml"]),
             "not_ending_sgml": sum(1 for r in d2rows if not r["ends_sgml"]), "err_strings": [r["accession"] for r in d2rows if r["err_strings"]],
             "hdr_missing_acceptance": sum(1 for n_, r in res.items() if r["source_type"] == "8-K-2.02" and not r["d2"]["hdr_acceptance"]),
             "hdr_items_missing_2.02_text": sum(1 for r in d2rows if "Results of Operations" not in r["hdr_items"]),
             "size_lt_5KB": sum(1 for r in d2rows if int(r["size"]) < 5000)}
out["D2_by_ticker_class"] = {t: dict(Counter(r["class"] for r in d2rows if r["ticker"] == t)) for t in sorted({r["ticker"] for r in d2rows})}

json.dump(out, open(f"{AUDIT}/cd_summary.json", "w"), indent=1, default=lambda o: dict(o) if isinstance(o, Counter) else str(o))
print(json.dumps({k: v for k, v in out.items() if k != "D2_by_ticker_class"}, indent=1, default=lambda o: dict(o) if isinstance(o, Counter) else str(o)))
