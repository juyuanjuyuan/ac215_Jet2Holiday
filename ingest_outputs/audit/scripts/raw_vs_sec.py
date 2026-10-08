"""Compare raw/ 10-K/10-Q bytes against the live SEC bytes for 3 filings whose pilot/ twin differs by +8 bytes. Streams raw; 1 SEC request each."""
import csv, hashlib
import common
from common import AUDIT, load_inventory
common.check_account()
inv = load_inventory()
raw = {r["name"]: r for r in inv if r["prefix"] == "raw"}
pil = {r["name"][6:]: r for r in inv if r["prefix"] == "pilot"}
picks = ["edgar/0000320193/0000320193-17-000009/a10-qq32017712017.htm", "edgar/0000789019/0001193983-17-000178/msft-10q_20170331.htm", "edgar/0001326801/0001326801-18-000014/fb-12312017x10k.htm"]
picks = [p for p in picks if "raw/" + p in raw]
if len(picks) < 3:  # fall back to any 3 differing 10-K/10-Q
    picks = [n for n in pil if "raw/" + n in raw and pil[n]["sha256"] != raw["raw/" + n]["sha256"]][:3]
sec = common.sec()
for p in picks:
    r = raw["raw/" + p]
    body = b"".join(common.stream(r["name"], generation=r["generation"]))
    live = sec.get(r["source_url"])
    sha = lambda b: hashlib.sha256(b).hexdigest()
    print(p, "| raw", len(body), "sec_live", len(live), "pilot_meta_size", pil[p]["size"])
    print("   sha256 raw==SEC live:", sha(body) == sha(live), "| raw==meta:", sha(body) == r["sha256"], "| pilot_meta_sha==SEC live:", pil[p]["sha256"] == sha(live), "| pilot_meta_sha==raw:", pil[p]["sha256"] == r["sha256"])
    if body != live:
        i = next((k for k in range(min(len(body), len(live))) if body[k] != live[k]), min(len(body), len(live)))
        print("   first differing offset:", i, "raw:", body[max(0,i-20):i+30], " sec:", live[max(0,i-20):i+30])
        print("   raw head:", body[:60], " sec head:", live[:60], " raw tail:", body[-40:], " sec tail:", live[-40:])
print("SEC requests:", sec.n_requests)
