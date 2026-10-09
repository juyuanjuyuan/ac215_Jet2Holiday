"""Final read-only re-listing: compare the bucket now with the 2026-09-29 inventory (generation, metageneration, updated, size, sha256)."""
import csv, json
import common
from common import AUDIT, load_inventory, list_objects, get_bucket
common.check_account()
old = {r["name"]: r for r in load_inventory()}
new = {}
for it in list_objects():
    new[it["name"]] = it
b = get_bucket(fields="updated,metageneration,versioning,softDeletePolicy,iamConfiguration,storageClass")
diff = {"added": sorted(set(new) - set(old)), "removed": sorted(set(old) - set(new)), "changed": []}
for n in set(old) & set(new):
    o, w = old[n], new[n]
    m = w.get("metadata") or {}
    if (o["generation"], o["metageneration"], o["updated"], o["size"]) != (w["generation"], w["metageneration"], w["updated"], w["size"]) or o["sha256"] != m.get("sha256", ""):
        diff["changed"].append(n)
print("objects now:", len(new), "| in 09-29 inventory:", len(old))
print("added:", len(diff["added"]), "removed:", len(diff["removed"]), "changed:", len(diff["changed"]))
print("bucket now: updated", b.get("updated"), "metageneration", b.get("metageneration"), "versioning", b.get("versioning"), "soft delete", b.get("softDeletePolicy", {}).get("retentionDurationSeconds"), "PAP", b.get("iamConfiguration", {}).get("publicAccessPrevention"), "class", b.get("storageClass"))
json.dump(diff, open(f"{AUDIT}/relist_diff.json", "w"), indent=1)
