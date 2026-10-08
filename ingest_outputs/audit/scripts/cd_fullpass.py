"""Combined single-pass content read of raw/: 10-K, 10-Q, 8-K-2.02 and companyfacts objects (everything except submissions).

Each object is streamed ONCE (pinned to the inventoried generation), never written to disk, and yields:
  * sha256 + byte count vs metadata/GCS size            (C1 -- computed for ALL objects; the seeded 300-object sample is a subset)
  * D1 markers for 10-K/10-Q primary documents
  * D2 <DOCUMENT>/<TYPE> parse + SGML header fields for 8-K .txt (header fields also feed C2)
  * D3 concept summaries for companyfacts
Results are appended to fullpass_results.jsonl (resumable). Only GET media reads are issued.
"""
import hashlib
import json
import os
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import date

import common
from common import AUDIT, load_inventory

OUT = f"{AUDIT}/fullpass_results.jsonl"
ERR = [b"request rate threshold exceeded", b"undeclared automated tool", b"access denied"]

# ------------------------------------------------------------------ text helpers
_ENT = [(re.compile(r"&nbsp;|&#160;|&#xa0;", re.I), " "),
        (re.compile(r"&rsquo;|&lsquo;|&#8217;|&#8216;|&#x2019;|&#x2018;|&#146;|&#145;|&apos;|&#39;", re.I), "'"),
        (re.compile(r"&ndash;|&mdash;|&#8211;|&#8212;|&#x2013;|&#x2014;|&#150;|&#151;", re.I), "-"),
        (re.compile(r"&amp;", re.I), "&")]
_HDR = re.compile(r"<ix:header>.*?</ix:header>", re.S)
_SCRIPT = re.compile(r"<(script|style)\b.*?</\1>", re.S)
_TAG = re.compile(r"<[^>]{0,4000}>")
_WS = re.compile(r"\s+")


def to_text(low_str):
    s = _HDR.sub(" ", low_str)
    s = _SCRIPT.sub(" ", s)
    s = _TAG.sub(" ", s)
    for rx, rep in _ENT:
        s = rx.sub(rep, s)
    s = s.replace("’", "'").replace("‘", "'").replace(" ", " ").replace("–", "-").replace("—", "-")
    return _WS.sub(" ", s)


SEP = r"\s*[\.\-:]?\s*"
H7 = re.compile(r"item\s*7" + SEP + r"management\W{0,3}s\s+discussion")
B7 = re.compile(r"item\s*(?:7a|8)" + SEP + r"(?:quantitative|financial\s+statements|consolidated|report|controls)")
H2 = re.compile(r"item\s*2" + SEP + r"management\W{0,3}s\s+discussion")
B2 = re.compile(r"item\s*(?:3|4)" + SEP + r"(?:quantitative|controls|mine)")
TITLE = re.compile(r"management\W{0,3}s\s+discussion\s+and\s+analysis")
IBR = re.compile(r"incorporated\s+(?:herein\s+)?by\s+reference|exhibit\s*13|annual\s+report\s+to\s+(?:share|stock)holders|set\s+forth\s+(?:in|under)\s+the\s+(?:caption|heading)")


def mdna_span(text, h, b):
    heads = [m.start() for m in h.finditer(text)]
    bounds = [m.start() for m in b.finditer(text)]
    best, best_h = 0, None
    for s in heads:
        nxt = next((e for e in bounds if e > s), None)
        span = (nxt - s) if nxt is not None else len(text) - s
        if span > best:
            best, best_h = span, s
    return len(heads), best, best_h


def periodic(data, form):
    low_b = data.lower()
    out = {"err_strings": [e.decode() for e in ERR if e in low_b],
           "has_ix": (b"<ix:" in low_b) or (b"xmlns:ix=" in low_b),
           "has_html_tag": b"<html" in low_b[:20000],
           "tail_has_html_close": b"</html>" in low_b[-3000:],
           "head": None}
    s = low_b.decode("utf-8", "ignore")
    text = to_text(s)
    out["text_len"] = len(text)
    fm = re.compile(r"form\s*10\s*-?\s*" + ("k" if form == "10-K" else "q") + r"(?![a-z0-9])")
    out["form_marker"] = bool(fm.search(text[:20000])) or bool(fm.search(text))
    out["form_marker_in_first_20k"] = bool(fm.search(text[:20000]))
    out["n_title"] = len(TITLE.findall(text))
    if form == "10-K":
        out["item_marker"] = bool(re.search(r"item\s*7(?![0-9a-z])", text))
        nh, span, pos = mdna_span(text, H7, B7)
    else:
        out["item_marker"] = bool(re.search(r"item\s*2(?![0-9a-z])", text))
        nh, span, pos = mdna_span(text, H2, B2)
    out["n_mdna_heading"] = nh
    out["mdna_span_chars"] = span
    if pos is not None:
        seg = text[pos:pos + 700]
        out["mdna_head_snip"] = seg[:300] if (span < 6000) else ""
        out["mdna_ibr_hint"] = bool(IBR.search(seg))
    else:
        out["mdna_head_snip"] = ""
        out["mdna_ibr_hint"] = False
    if out["err_strings"] or len(data) < 50_000 or not out["form_marker"]:
        out["head"] = text[:300]
    # any IBR statement near ANY Item 7/2 mention
    out["ibr_near_item"] = bool(re.search(r"item\s*" + ("7" if form == "10-K" else "2") + r"[^a-z0-9].{0,400}?(?:incorporated\s+(?:herein\s+)?by\s+reference|exhibit\s*13)", text))
    return out


HDR_ACC = re.compile(r"<ACCEPTANCE-DATETIME>\s*(\d{8,14})")
HDR_FILED = re.compile(r"FILED AS OF DATE:\s*(\d{8})")
HDR_PERIOD = re.compile(r"CONFORMED PERIOD OF REPORT:\s*(\d{8})")
HDR_TYPE = re.compile(r"CONFORMED SUBMISSION TYPE:\s*(\S+)")
HDR_ACCNO = re.compile(r"ACCESSION NUMBER:\s*(\S+)")
HDR_CIK = re.compile(r"CENTRAL INDEX KEY:\s*(\d+)")
HDR_ITEMS = re.compile(r"ITEM INFORMATION:\s*([^\r\n]+)")
KW = ["results", "outlook", "guidance", "expects"]


def eightk(data):
    s = data.decode("latin-1")
    head = s[:8000]
    out = {"err_strings": [e.decode() for e in ERR if e in data.lower()] if len(data) < 5_000_000 else [],
           "hdr_acceptance": (HDR_ACC.search(head) or [None, None])[1],
           "hdr_filed": (HDR_FILED.search(head) or [None, None])[1],
           "hdr_period": (HDR_PERIOD.search(head) or [None, None])[1],
           "hdr_type": (HDR_TYPE.search(head) or [None, None])[1],
           "hdr_accession": (HDR_ACCNO.search(head) or [None, None])[1],
           "hdr_ciks": HDR_CIK.findall(head),
           "hdr_items": [x.strip() for x in HDR_ITEMS.findall(head)],
           "starts_sgml": s.lstrip()[:14].upper() == "<SEC-DOCUMENT>",
           "ends_sgml": s.rstrip()[-15:].upper() == "</SEC-DOCUMENT>"}
    docs = s.split("<DOCUMENT>")[1:]
    types, seqs, fns, sizes = [], [], [], []
    main_kw = None
    for d in docs:
        m = re.match(r"\s*<TYPE>([^\r\n<]+)", d)
        t = (m.group(1).strip().upper() if m else "?")
        types.append(t)
        sizes.append(len(d))
        fm = re.search(r"<FILENAME>([^\r\n<]+)", d)
        fns.append(fm.group(1).strip() if fm else "")
        if t == "8-K" and main_kw is None:
            body = d[d.find("<TEXT>"):] if "<TEXT>" in d else d
            txt = to_text(body.lower())
            main_kw = {k: txt.count(k) for k in KW}
            main_kw["text_len"] = len(txt)
    out["types"] = types
    out["filenames"] = fns
    out["doc_sizes"] = sizes
    out["main_kw"] = main_kw
    return out


CONCEPT_RE = re.compile(r"revenue|sales|grossprofit|costof|costsandexpenses", re.I)


def _days(a, b):
    y1, m1, d1 = map(int, a.split("-")); y2, m2, d2 = map(int, b.split("-"))
    return (date(y2, m2, d2) - date(y1, m1, d1)).days


def facts(data):
    j = json.loads(data)
    out = {"entityName": j.get("entityName"), "cik": j.get("cik"), "taxonomies": {}, "concepts": {}}
    tot = filed = accn = 0
    forms = {}
    for tax, cs in (j.get("facts") or {}).items():
        out["taxonomies"][tax] = len(cs)
        for name, c in cs.items():
            want = tax == "us-gaap" and CONCEPT_RE.search(name)
            for unit, arr in (c.get("units") or {}).items():
                tot += len(arr)
                for f in arr:
                    if f.get("filed"):
                        filed += 1
                    if f.get("accn"):
                        accn += 1
                    if tax == "us-gaap":
                        forms[f.get("form")] = forms.get(f.get("form"), 0) + 1
                if not want:
                    continue
                d = {"n": len(arr), "n_annual": 0, "n_qtr": 0, "n_other_dur": 0, "n_instant": 0, "n_filed": 0, "n_accn": 0,
                     "min_end": None, "max_end": None, "annual_by_end_year": {}, "qtr_by_end_year": {},
                     "filed_min": None, "filed_max": None, "n_frame": 0}
                for f in arr:
                    e = f.get("end"); s_ = f.get("start")
                    if e:
                        d["min_end"] = e if d["min_end"] is None or e < d["min_end"] else d["min_end"]
                        d["max_end"] = e if d["max_end"] is None or e > d["max_end"] else d["max_end"]
                    if f.get("filed"):
                        d["n_filed"] += 1
                        d["filed_min"] = f["filed"] if d["filed_min"] is None or f["filed"] < d["filed_min"] else d["filed_min"]
                        d["filed_max"] = f["filed"] if d["filed_max"] is None or f["filed"] > d["filed_max"] else d["filed_max"]
                    if f.get("accn"):
                        d["n_accn"] += 1
                    if f.get("frame"):
                        d["n_frame"] += 1
                    if s_ and e:
                        dd = _days(s_, e)
                        if 350 <= dd <= 380:
                            d["n_annual"] += 1; y = e[:4]; d["annual_by_end_year"][y] = d["annual_by_end_year"].get(y, 0) + 1
                        elif 80 <= dd <= 100:
                            d["n_qtr"] += 1; y = e[:4]; d["qtr_by_end_year"][y] = d["qtr_by_end_year"].get(y, 0) + 1
                        else:
                            d["n_other_dur"] += 1
                    else:
                        d["n_instant"] += 1
                out["concepts"][f"{tax}:{name}|{unit}"] = d
    out["total_facts"] = tot
    out["facts_with_filed"] = filed
    out["facts_with_accn"] = accn
    out["us_gaap_form_counts"] = forms
    return out


# ------------------------------------------------------------------ worker
def work(task):
    name, gen, size, sha, st, form = task
    before = dict(common._stats)
    h = hashlib.sha256()
    chunks = []
    t0 = time.time()
    try:
        for c in common.stream(name, generation=gen):
            h.update(c); chunks.append(c)
        data = b"".join(chunks); chunks = None
        rec = {"name": name, "generation": gen, "source_type": st, "n_bytes": len(data), "size_meta": int(size),
               "sha256_calc": h.hexdigest(), "sha_ok": h.hexdigest() == sha, "size_ok": len(data) == int(size)}
        if st in ("10-K", "10-Q"):
            rec["d1"] = periodic(data, form)
        elif st == "8-K-2.02":
            rec["d2"] = eightk(data)
        elif st == "companyfacts":
            rec["d3"] = facts(data)
        rec["secs"] = round(time.time() - t0, 2)
    except Exception as e:  # recorded, not fatal
        rec = {"name": name, "generation": gen, "source_type": st, "error": repr(e)[:500]}
    delta = {k: common._stats[k] - before[k] for k in before}
    return rec, delta


def main():
    common.check_account()
    inv = [r for r in load_inventory() if r["prefix"] == "raw" and r["source_type"] in ("10-K", "10-Q", "8-K-2.02", "companyfacts")]
    done = set()
    if os.path.exists(OUT):
        for line in open(OUT):
            try:
                r = json.loads(line)
                if "error" not in r:
                    done.add(r["name"])
            except Exception:
                pass
    todo = [(r["name"], r["generation"], r["size"], r["sha256"], r["source_type"], r["form"]) for r in inv if r["name"] not in done]
    # big first so stragglers do not dominate the tail
    todo.sort(key=lambda t: -int(t[2]))
    print(f"total {len(inv)}  already done {len(done)}  todo {len(todo)}  bytes todo {sum(int(t[2]) for t in todo)/1e9:.3f} GB", flush=True)
    nproc = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    t0 = time.time(); n = 0; nbytes = 0; errs = 0
    with ProcessPoolExecutor(max_workers=nproc) as ex, open(OUT, "a") as f:
        futs = [ex.submit(work, t) for t in todo]
        for fu in as_completed(futs):
            rec, delta = fu.result()
            common.bump(**delta)
            f.write(json.dumps(rec) + "\n"); f.flush()
            n += 1; nbytes += rec.get("n_bytes", 0); errs += "error" in rec
            if n % 100 == 0 or n == len(todo):
                el = time.time() - t0
                print(f"{n}/{len(todo)}  {nbytes/1e9:.2f} GB  {nbytes/1e6/el:.1f} MB/s  errors={errs}  gcs_media_bytes={common._stats['gcs_media_bytes']/1e9:.3f} GB  elapsed={el:.0f}s", flush=True)
    print("DONE", n, "errors", errs, flush=True)


if __name__ == "__main__":
    main()
