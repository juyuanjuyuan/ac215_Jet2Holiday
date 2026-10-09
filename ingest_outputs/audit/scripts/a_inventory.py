"""Phase A.1/A.2 — bucket config via API (read-only) + full object inventory (listing only, no content reads)."""
import csv
import gzip
import json

from common import AUDIT, check_account, get_bucket, list_objects

print("account:", check_account())

# --- bucket config (API view, complements gcloud describe)
b = get_bucket()
json.dump(b, open(f"{AUDIT}/bucket_api.json", "w"), indent=1)
print({k: b.get(k) for k in ("location", "storageClass", "versioning", "retentionPolicy", "softDeletePolicy",
                             "iamConfiguration", "lifecycle", "labels", "defaultEventBasedHold", "encryption")})

META_KEYS = ["source_type", "source_url", "cik", "ticker", "license", "sha256", "retrieved_at", "fetcher",
             "accession", "form", "items", "filing_date", "report_date", "published_at"]
SYS = ["name", "bucket", "size", "generation", "metageneration", "timeCreated", "updated", "storageClass",
       "timeStorageClassUpdated", "contentType", "contentEncoding", "cacheControl", "md5Hash", "crc32c",
       "customTime", "retentionExpirationTime", "temporaryHold", "eventBasedHold", "kmsKeyName", "componentCount",
       "softDeleteTime", "hardDeleteTime", "timeDeleted"]


def dump(items, csv_path, raw_path):
    with gzip.open(raw_path, "wt") as raw:
        for it in items:
            raw.write(json.dumps(it) + "\n")
    with open(csv_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["prefix"] + SYS + META_KEYS + ["extra_meta_keys"])
        n = 0
        for it in items:
            m = it.get("metadata") or {}
            extra = {k: v for k, v in m.items() if k not in META_KEYS}
            w.writerow([it["name"].split("/")[0] if "/" in it["name"] else "(root)"] + [it.get(k, "") for k in SYS]
                       + [m.get(k, "") for k in META_KEYS] + [json.dumps(extra) if extra else ""])
            n += 1
    return n


live = list(list_objects())
print("live objects:", len(live))
dump(live, f"{AUDIT}/inventory.csv", f"{AUDIT}/inventory_raw.jsonl.gz")

# noncurrent generations (versioning off => should equal live); soft-deleted (deleted within retention window)
allv = list(list_objects(versions=True))
print("objects incl. noncurrent generations:", len(allv))
sd = list(list_objects(soft_deleted=True))
print("soft-deleted listing (softDeleted=true) returned:", len(sd))
soft = [i for i in sd if i.get("softDeleteTime")]
print("  of which carry softDeleteTime:", len(soft))
dump(soft, f"{AUDIT}/inventory_soft_deleted.csv", f"{AUDIT}/inventory_soft_deleted_raw.jsonl.gz")
json.dump({"live": len(live), "with_noncurrent": len(allv), "soft_deleted": len(soft)},
          open(f"{AUDIT}/inventory_counts.json", "w"))
