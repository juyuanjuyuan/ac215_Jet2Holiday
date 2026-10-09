"""Re-stream ONLY the D1 suspects (MD&A heuristic < 6000 chars, no MD&A title, or no cover marker) and measure MD&A presence
independently of the 'Item N' prefix: distance from each MD&A title to the next market-risk heading. Read-only."""
import csv
import hashlib
import re
from concurrent.futures import ThreadPoolExecutor

import common
from common import AUDIT, load_inventory
from cd_fullpass import to_text, TITLE

common.check_account()
inv = {r["name"]: r for r in load_inventory() if r["prefix"] == "raw"}
rows = list(csv.DictReader(open(f"{AUDIT}/d1_periodic_docs.csv")))
sus = [r for r in rows if int(r["mdna_span_chars"]) < 6000 or r["n_title"] == "0" or r["form_marker"] == "False"]
print("suspects to re-stream:", len(sus), "bytes:", sum(int(r["size"]) for r in sus) / 1e6, "MB", flush=True)
BOUND = re.compile(r"quantitative\s+and\s+qualitative\s+disclosures?\s+(?:about|of|regarding|on)\s+market\s+risks?")
NARR = re.compile(r"management\W{0,3}s\s+narrative\s+analysis")
FORM = re.compile(r"f\s*o\s*r\s*m\s*10\s*-?\s*[kq](?![a-z0-9])")


def work(r):
    m = inv[r["name"]]
    data = b"".join(common.stream(m["name"], generation=m["generation"]))
    text = to_text(data.lower().decode("utf-8", "ignore"))
    titles = [x.start() for x in TITLE.finditer(text)] + [x.start() for x in NARR.finditer(text)]
    bounds = [x.start() for x in BOUND.finditer(text)]
    best, bp = 0, None
    for p in titles:
        q = next((b for b in bounds if b > p), None)
        span = (q - p) if q is not None else len(text) - p
        if span > best:
            best, bp = span, p
    seg = text[bp:bp + 260] if bp is not None else ""
    res_ops = len(re.findall(r"results of operations", text[bp:bp + best])) if bp is not None else 0
    compared = len(re.findall(r"compared (?:to|with)|increase[ds]? (?:of|by)|decrease[ds]? (?:of|by)", text[bp:bp + best])) if bp is not None else 0
    return {"name": r["name"], "ticker": r["ticker"], "form": r["form"], "filing_date": r["filing_date"], "span2": best, "n_title_or_narr": len(titles),
            "results_of_ops_mentions_in_span": res_ops, "compared_increase_mentions": compared, "narr_title": len(NARR.findall(text)),
            "form_marker_loose": bool(FORM.search(text[:30000])), "snip": seg, "first500": text[:200]}


with ThreadPoolExecutor(6) as ex:
    out = list(ex.map(work, sus))
with open(f"{AUDIT}/d1_recheck.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
from collections import defaultdict
by = defaultdict(list)
for o in out: by[o["ticker"]].append(o)
still = [o for o in out if o["span2"] < 6000]
print("still < 6000 chars after title-based measure:", len(still))
for t, v in sorted(by.items()):
    print(f"{t:6s} n={len(v):2d} span2 min/max = {min(x['span2'] for x in v)}/{max(x['span2'] for x in v)}  narr_title_docs={sum(1 for x in v if x['narr_title'])}  cmp_mentions_min={min(x['compared_increase_mentions'] for x in v)}")
for o in still:
    print("STILL:", o["ticker"], o["form"], o["filing_date"], o["span2"], o["n_title_or_narr"], "|", o["snip"][:200])
print("form marker loose (INCY):", [(o["ticker"], o["filing_date"], o["form_marker_loose"]) for o in out if o["ticker"] == "INCY"])
