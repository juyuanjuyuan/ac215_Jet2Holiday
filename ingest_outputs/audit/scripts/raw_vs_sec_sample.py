"""Seeded byte-fidelity sample: raw/ objects vs live SEC bytes (20 10-K/10-Q + 20 8-K txt). seed 20260930."""
import hashlib, random, csv
import common
from common import AUDIT, load_inventory
common.check_account()
raw = sorted([r for r in load_inventory() if r["prefix"] == "raw"], key=lambda r: r["name"])
rng = random.Random(20260930)
s = rng.sample([r for r in raw if r["source_type"] in ("10-K", "10-Q")], 20) + rng.sample([r for r in raw if r["source_type"] == "8-K-2.02"], 20)
sec = common.sec(); rows = []
for r in s:
    body = b"".join(common.stream(r["name"], generation=r["generation"]))
    try:
        live = sec.get(r["source_url"])
        same = hashlib.sha256(body).hexdigest() == hashlib.sha256(live).hexdigest()
        rows.append([r["name"], r["source_type"], len(body), len(live), same])
    except Exception as e:
        rows.append([r["name"], r["source_type"], len(body), -1, f"ERR {e!r}"[:60]])
with open(f"{AUDIT}/raw_vs_sec_byte_fidelity.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["object", "type", "raw_bytes", "sec_live_bytes", "identical"]); w.writerows(rows)
print("identical:", sum(1 for x in rows if x[4] is True), "of", len(rows), "| non-identical:", [(x[0], x[2], x[3], x[4]) for x in rows if x[4] is not True])
print("SEC requests:", sec.n_requests)
