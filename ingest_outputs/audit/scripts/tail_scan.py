"""Range-read the first 300 and last 1,600 bytes of every raw 10-K/10-Q object (and last 400 of every 8-K .txt) to detect CDN-injected content."""
import csv, re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import common
from common import AUDIT, load_inventory
common.check_account()
raw = [r for r in load_inventory() if r["prefix"] == "raw" and r["source_type"] in ("10-K", "10-Q", "8-K-2.02")]
SCRIPT = re.compile(rb'<script[^>]*src="(/[A-Za-z0-9_\-/=]{30,})"[^>]*>\s*</script>', re.I | re.S)
def work(r):
    n = int(r["size"]); g = r["generation"]
    head = common.read_range(r["name"], 0, 299, g)
    tail = common.read_range(r["name"], max(0, n - 1600), n - 1, g)
    m = SCRIPT.search(tail)
    tl = tail.lower()
    idx = tl.rfind(b"</html>")
    after = tail[idx + 7:] if idx >= 0 else b""
    return {"name": r["name"], "type": r["source_type"], "ticker": r["ticker"], "filing_date": r["filing_date"], "size": n,
            "starts_document_tag": head.lstrip()[:10] == b"<DOCUMENT>", "starts_html": head.lstrip()[:5].lower() in (b"<html", b"<?xml", b"<!doc"),
            "tail_script_src": m.group(1).decode() if m else "", "script_bytes_from_end": (len(tail) - m.start()) if m else "", "bytes_after_html_close": len(after), "after_html_snippet": after[:80].decode("latin-1") if after.strip() else ""}
with ThreadPoolExecutor(16) as ex:
    out = list(ex.map(work, raw))
with open(f"{AUDIT}/tail_scan.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
per = [o for o in out if o["type"] in ("10-K", "10-Q")]
print("10-K/10-Q:", len(per), "| start with <DOCUMENT>:", sum(o["starts_document_tag"] for o in per), "| start with <html/<?xml/<!doc:", sum(o["starts_html"] for o in per))
print("with injected trailing <script src=/...> after </html>:", sum(1 for o in per if o["tail_script_src"]), "| bytes after </html> min/median/max:", sorted(o["bytes_after_html_close"] for o in per)[0], sorted(o["bytes_after_html_close"] for o in per)[len(per)//2], sorted(o["bytes_after_html_close"] for o in per)[-1])
by = Counter(o["filing_date"][:4] for o in per if o["tail_script_src"]); print("injected by filing year:", sorted(by.items()))
print("distinct script paths:", len({o["tail_script_src"] for o in per if o["tail_script_src"]}))
k8 = [o for o in out if o["type"] == "8-K-2.02"]
print("8-K .txt with bytes after final </html>-like injection? starts with <SEC-DOCUMENT>-check done earlier; tail scripts:", sum(1 for o in k8 if o["tail_script_src"]))
ex = [o for o in per if o["tail_script_src"]][:2]
for o in ex: print(o["name"], o["tail_script_src"][:120])
odd = [o for o in per if o["bytes_after_html_close"] > 0 and not o["tail_script_src"]][:5]
print("script offset from file end (bytes) min/max:", min((o["script_bytes_from_end"] for o in per if o["tail_script_src"]), default=None), max((o["script_bytes_from_end"] for o in per if o["tail_script_src"]), default=None))
print("path length distribution:", Counter(len(o["tail_script_src"]) for o in per if o["tail_script_src"]).most_common(6))
print("after-</html> content that is NOT the script pattern:", len([o for o in per if o["bytes_after_html_close"] > 0 and not o["tail_script_src"]]), [(o["name"][-40:], o["after_html_snippet"][:60]) for o in odd])
