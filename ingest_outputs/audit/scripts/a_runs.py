"""Read runs/ reports (bucket content) — tiny objects, full read."""
import csv, json
from common import AUDIT, check_account, stream, load_inventory
check_account()
inv = [r for r in load_inventory() if r["name"].startswith("runs/")]
out = {}
for r in inv:
    body = b"".join(stream(r["name"], generation=r["generation"]))
    out[r["name"]] = json.loads(body)
    print("=====", r["name"], r["size"], "created", r["timeCreated"], "meta:", {k: r[k] for k in ("source_type","license","sha256") if r[k]})
    j = out[r["name"]]
    print(json.dumps(j, indent=1)[:2500])
json.dump(out, open(f"{AUDIT}/runs_reports.json", "w"), indent=1)
