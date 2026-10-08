import difflib, common
from common import load_inventory
common.check_account()
inv = {r["name"]: r for r in load_inventory()}
p = "edgar/0000320193/0000320193-17-000009/a10-qq32017712017.htm"
a = b"".join(common.stream("pilot/" + p, generation=inv["pilot/" + p]["generation"]))
b = b"".join(common.stream("raw/" + p, generation=inv["raw/" + p]["generation"]))
print(len(a), len(b))
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
# cheap diff: find first mismatch and last mismatch
i = next(k for k in range(min(len(a), len(b))) if a[k] != b[k])
j = 0
while a[-1 - j] == b[-1 - j]: j += 1
print("first diff at", i, "common suffix", j, "-> pilot region", a[i:len(a) - j], " raw region", b[i:len(b) - j])
print("context pilot:", a[max(0, i - 40):i + 40]); print("context raw  :", b[max(0, i - 40):i + 40])
print("pilot head", a[:80]); print("raw   head", b[:80])
