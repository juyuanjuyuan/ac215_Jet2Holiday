"""Evidence for ext_doc_v1_d25d (M3-02.10, the 5 companies proc_20261122_r1 brought back): cost by company and the upload read-back check (name, size, MD5).

From the repo root, with the run's local outputs in ingest_outputs/extractions/ext_doc_v1_d25d/:
    gcloud storage objects list "gs://claimledger/extractions/ext_doc_v1_d25d/**" --format=json > objects.json
    python3 docs/evidence/d25_run/ext_doc_v1_d25d_evidence.py objects.json
Writes ext_doc_v1_d25d_cost_by_company.csv and ext_doc_v1_d25d_upload_readback.log next to this file.
"""
import base64
import csv
import hashlib
import json
import pathlib
import sys
from collections import defaultdict

base = pathlib.Path("ingest_outputs/extractions/ext_doc_v1_d25d")
ev = pathlib.Path("docs/evidence/d25_run")
objs = json.load(open(sys.argv[1]))

# cost by company
rows = defaultdict(lambda: {"filings": 0, "10-K": 0, "10-Q": 0, "8-K": 0, "records": 0, "rejected": 0, "cost": 0.0, "seconds": 0.0})
tick = {}
for p in sorted((base / "shard_1").glob("*.json")):
    d = json.loads(p.read_text())
    m = d["meta"]
    r = rows[m["cik"]]
    tick[m["cik"]] = m["ticker"]
    r["filings"] += 1
    r[m["form"]] += 1
    r["records"] += len(d["records"])
    r["rejected"] += len(d["rejected"])
    r["cost"] += d["cost_usd"]
    r["seconds"] += d["seconds"]
with open(ev / "ext_doc_v1_d25d_cost_by_company.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["cik", "ticker_2015", "filings", "filings_10k", "filings_10q", "filings_8k", "records", "rejected", "cost_usd_list", "over_40"])
    for cik, r in sorted(rows.items(), key=lambda kv: -kv[1]["cost"]):
        w.writerow([cik, tick[cik], r["filings"], r["10-K"], r["10-Q"], r["8-K"], r["records"], r["rejected"], round(r["cost"], 2), "yes" if r["cost"] > 40 else ""])
tot = {k: sum(r[k] for r in rows.values()) for k in ("filings", "records", "rejected", "cost", "seconds")}
print("totals", {k: round(v, 2) for k, v in tot.items()})

# read-back check
pre = "extractions/ext_doc_v1_d25d/shard_1/"
local = {"shard_1.records.jsonl": base / "shard_1.records.jsonl", "shard_1.manifest.json": base / "shard_1.manifest.json"}
for p in sorted((base / "shard_1").iterdir()):
    local["shard_1/" + p.name] = p
remote = {o["name"][len(pre):]: o for o in objs}
missing = sorted(set(local) - set(remote))
extra = sorted(set(remote) - set(local))
neq = []
for k, p in local.items():
    o = remote.get(k)
    if o is None:
        continue
    b = p.read_bytes()
    if int(o["size"]) != len(b) or o.get("md5_hash") != base64.b64encode(hashlib.md5(b).digest()).decode():
        neq.append(k)
eq = len(local) - len(missing) - len(neq)
created = sorted(o["creation_time"] for o in objs)
lines = [f"local {len(local)} remote {len(remote)} missing {len(missing)} {missing[:5]} extra {len(extra)} {extra[:5]}",
         f"equal in name, size and MD5: {eq}; not equal {len(neq)} {neq[:5]}",
         f"created {created[0]} .. {created[-1]}",
         "ALL EQUAL" if not (missing or extra or neq) else "NOT EQUAL"]
(ev / "ext_doc_v1_d25d_upload_readback.log").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
