"""Gate C demo path against a deployed API (read-only GETs): ledger, a red claim, an open claim with its explanation, calibration, ladder.
Prints status codes and counts only. Usage: python3 demo_path.py <api base>"""
import json
import sys
import urllib.parse
import urllib.request

base = sys.argv[1].rstrip("/")
fails = 0


def get(path):
    with urllib.request.urlopen(base + path, timeout=30) as r:
        return r.status, json.load(r)


def check(name, ok, detail=""):
    global fails
    fails += 0 if ok else 1
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""))


def items(body):
    if isinstance(body, list):
        return body
    for k in ("items", "claims", "companies", "rows", "data"):
        if isinstance(body.get(k), list):
            return body[k]
    return []


st, comps = get("/v1/companies")
cl = items(comps)
check("GET /v1/companies", st == 200 and len(cl) > 0, f"{len(cl)} companies")
aapl = next((c for c in cl if c.get("ticker") == "AAPL"), cl[0])
cik = aapl["cik"]
st, ledger = get(f"/v1/companies/{cik}/ledger")
check(f"GET ledger {aapl.get('ticker')}", st == 200, f"keys {sorted(ledger)[:6]}")
st, claims = get(f"/v1/companies/{cik}/claims")
rows = items(claims)
verdicts = {}
for r in rows:
    v = (r.get("verdict") or {}).get("status")
    verdicts[v] = verdicts.get(v, 0) + 1
check(f"GET claims {aapl.get('ticker')}", st == 200 and len(rows) > 0, f"verdicts {verdicts}")
red = next((r for r in rows if (r.get("verdict") or {}).get("status") == "not_fulfilled"), None)
if red:
    st, d = get("/v1/claims/" + urllib.parse.quote(red["claim_id"], safe=""))
    d = d.get("item", d)
    check("GET a not_fulfilled claim", st == 200 and (d.get("verdict") or {}).get("status") == "not_fulfilled",
          f"source {(d.get('verdict') or {}).get('source')}")
else:
    check("a not_fulfilled claim exists for the first company", False)
st, open_ = get("/v1/claims?" + urllib.parse.urlencode({"state": "open", "limit": 50}))
orows = items(open_)
check("GET /v1/claims?state=open", st == 200 and len(orows) > 0, f"{len(orows)} rows")
PK = ("dynamic", "family_probability", "combined_probability")
withp = next((r for r in orows if any((r.get(k) or {}).get("p_fulfilled") is not None for k in PK)), None)
check("an open claim has a probability", withp is not None, withp and ", ".join(k for k in PK if (withp.get(k) or {}).get("p_fulfilled") is not None))
if withp:
    try:
        st, e = get("/v1/claims/" + urllib.parse.quote(withp["claim_id"], safe="") + "/explanation")
        check("GET its explanation", st == 200, f"status {e.get('status')}")
    except urllib.error.HTTPError as err:
        check("GET its explanation", err.code == 404, f"HTTP {err.code} (no explanation for this claim)")
st, cal = get("/v1/calibration")
check("GET /v1/calibration", st == 200, f"keys {sorted(cal)[:5]}")
st, lad = get("/v1/ladder")
check("GET /v1/ladder", st == 200, f"keys {sorted(lad)[:5]}")
print(f"{fails} failed")
sys.exit(1 if fails else 0)
