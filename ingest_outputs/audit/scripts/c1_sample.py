"""C1 seeded sample of 300 raw/ objects: >=100 8-K .txt, >=100 10-K/10-Q, 50 companyfacts, 25 submissions."""
import csv, random
from common import AUDIT, load_inventory
SEED = 20260929
rng = random.Random(SEED)
raw = sorted([r for r in load_inventory() if r["prefix"] == "raw"], key=lambda r: r["name"])
pick = lambda pred, n: rng.sample([r for r in raw if pred(r)], n)
s = (pick(lambda r: r["source_type"] == "8-K-2.02", 100)
     + pick(lambda r: r["source_type"] in ("10-K", "10-Q"), 100)
     + pick(lambda r: r["source_type"] == "companyfacts", 50)
     + pick(lambda r: r["source_type"] == "submissions", 25))
chosen = {r["name"] for r in s}
s += rng.sample([r for r in raw if r["name"] not in chosen], 300 - len(s))  # top-up to 300, uniform over the rest of raw/
with open(f"{AUDIT}/c1_sample.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["seed", "name", "source_type", "size", "generation", "sha256"])
    for r in s: w.writerow([SEED, r["name"], r["source_type"], r["size"], r["generation"], r["sha256"]])
print(len(s), "sampled, seed", SEED, "bytes:", sum(int(r["size"]) for r in s))
