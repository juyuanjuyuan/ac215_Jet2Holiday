"""Smoke test of a running Claim Ledger API (M3-05.5, M3-05.7): health, ready, version, companies, a ledger, a claim, a prediction, and
two bad requests that must get the uniform error. Standard library only, so it runs on any machine with python3.

    python3 scripts/smoke_cloudrun.py https://<service-url>              # the deployed service
    python3 scripts/smoke_cloudrun.py http://localhost:8080 --out docs/evidence/ms3/smoke_local.txt
    python3 scripts/smoke_cloudrun.py <url> --expect-commit 9c3d4912f99c   # after a deploy or rollback: wait for that commit, check it
    TOKEN="$(gcloud auth print-identity-token)" python3 scripts/smoke_cloudrun.py <url>   # an IAM-protected service (AUTH=iam)

Every request carries X-Request-ID smoke-<run>-<n>, so its log line can be found in Cloud Logging. Exit 0 = every check passed.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

RUN = time.strftime("%Y%m%dT%H%M%S", time.gmtime())


class Smoke:
    def __init__(self, base: str):
        self.base, self.n, self.failed, self.transcript = base.rstrip("/"), 0, 0, []

    def call(self, method: str, path: str, body: dict | None = None, record: bool = True) -> tuple[int, dict, str]:
        if record:
            self.n += 1
        rid = f"smoke-{RUN}-{self.n}" if record else f"smoke-{RUN}-wait"
        headers = {"X-Request-ID": rid, "Accept": "application/json"}
        if os.environ.get("TOKEN"):
            headers["Authorization"] = "Bearer " + os.environ["TOKEN"]
        data = None
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                status, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = {"_not_json": raw[:200].decode(errors="replace")}
        if not record:
            return status, parsed, rid
        shown = json.dumps(parsed)[:600]
        self.transcript.append(f"$ curl -s -X {method} '{self.base}{path}'" + (f" -d '{json.dumps(body)}'" if body is not None else "")
                               + f"\n# HTTP {status}, X-Request-ID {rid}\n{shown}{' ...' if len(shown) == 600 else ''}\n")
        return status, parsed, rid

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        print(f"{'PASS' if ok else 'FAIL'}  {name}{'  (' + detail + ')' if detail else ''}")
        self.failed += not ok
        return ok


def wait_for_commit(s: Smoke, expect: str, seconds: float) -> None:
    """A deploy or a traffic change reaches every request a few seconds after gcloud says done (second run, PR #95): ask /v1/version
    until it names the expected commit, for at most `seconds`. The version check in run() then fails if it never did."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            st, b, _ = s.call("GET", "/v1/version", record=False)
        except OSError:   # a cold start or a network hiccup: keep asking until the deadline
            st, b = 0, {}
        if st == 200 and str(b.get("code_commit", "")).startswith(expect):
            return
        if time.monotonic() >= deadline:
            print(f"after {seconds:.0f} s /v1/version still answers commit {str(b.get('code_commit'))[:12]}, not {expect[:12]}")
            return
        time.sleep(2)


def run(base: str, expect_commit: str | None = None, wait: float = 60, expect_model: str | None = None) -> Smoke:
    s = Smoke(base)
    if expect_commit:
        wait_for_commit(s, expect_commit, wait)
    st, b, _ = s.call("GET", "/v1/health")
    s.check("GET /v1/health is ok with data and model version", st == 200 and b.get("status") == "ok"
            and "data_version" in b and "model_version" in b, f"HTTP {st}, model_version {b.get('model_version')}")
    if expect_model:   # M5-03.6: the model the newest promotion pointer names is the one served
        s.check(f"GET /v1/health serves model {expect_model}", expect_model in str(b.get("model_version") or ""),
                f"model_version {b.get('model_version')}")
    st, b, _ = s.call("GET", "/v1/ready")
    s.check("GET /v1/ready says ready", st == 200 and b.get("ready") is True, f"HTTP {st}")
    st, b, _ = s.call("GET", "/v1/version")
    commit = str(b.get("code_commit") or "")
    s.check("GET /v1/version names the commit" + (f" {expect_commit[:12]}" if expect_commit else ""),
            st == 200 and bool(commit) and (not expect_commit or commit.startswith(expect_commit)),
            f"commit {commit[:12]}, {b.get('data_version')}")
    st, b, _ = s.call("GET", "/v1/companies")
    companies = [c for c in b.get("items", []) if c.get("n_claims")]
    if not s.check("GET /v1/companies lists companies with claims", st == 200 and bool(companies), f"{len(companies)} with claims"):
        return s
    # the claim for /v1/predict: an open revenue claim (no outcome reported yet) if one exists, else any scorable revenue claim
    picked, fallback = None, None
    for c in companies:
        st, b, _ = s.call("GET", f"/v1/companies/{c['cik']}/claims?metric=revenue&limit=500")
        for i in b.get("items", []):
            if i["scorable"] and fallback is None:
                fallback = (c["cik"], i)
            if i["verdict"]["status"] == "indeterminate" and i["verdict"]["reason"] == "not_yet_reported":
                picked = (c["cik"], i)
                break
        if picked:
            break
    if not s.check("a revenue claim to predict was found", bool(picked or fallback), "open" if picked else "scorable, not open"):
        return s
    cik, item = picked or fallback
    claim_id = item["claim_id"]
    st, b, _ = s.call("GET", f"/v1/companies/{cik}/ledger")
    s.check(f"GET /v1/companies/{cik}/ledger has rows with n and the peer rate", st == 200 and bool(b.get("rows"))
            and all("peer" in r and "n_scored" in r for r in b["rows"]), f"{b.get('n_rows')} rows")
    # claim ids contain '#', so they are percent-encoded in the path
    st, b, _ = s.call("GET", f"/v1/claims/{urllib.parse.quote(claim_id, safe='')}")
    s.check(f"GET /v1/claims/{claim_id} links its source filing", st == 200 and bool(b.get("item", {}).get("source", {}).get("filing_url")))
    st, b, _ = s.call("POST", "/v1/predict", {"claim_id": claim_id})
    pred = b.get("prediction") or {}
    s.check(f"POST /v1/predict for {claim_id} gives a probability with an interval", st == 200 and b.get("status") == "available"
            and pred.get("interval") is not None,
            f"{b.get('status')}, p={pred.get('p_fulfilled')}, interval={pred.get('interval')}, n={pred.get('n')}, model {b.get('model_version')}")
    # contract 1.4.0 (M4-05, ADR-0048): search, peers, calibration, ladder, explanation, a typed claim
    st, b, _ = s.call("GET", "/v1/claims?state=open&metric=revenue&limit=5")
    s.check("GET /v1/claims?state=open finds open revenue claims", st == 200 and isinstance(b.get("items"), list) and b.get("total", 0) > 0,
            f"total {b.get('total')}")
    st, b, _ = s.call("GET", f"/v1/companies/{cik}/peers")
    s.check(f"GET /v1/companies/{cik}/peers names the peer group and its rule", st == 200 and b.get("n_companies", 0) > 0
            and bool(b.get("rule")), f"{b.get('n_companies')} peers")
    # the sample stack (no serving bundle) has no precomputed tables: there they must be `unavailable` with a reason; a bundle has them
    st, b, _ = s.call("GET", "/v1/calibration?metric=revenue&set=development")
    sample = "profile=sample" in str(b.get("data_version", ""))
    tables = [b.get(k, {}).get("table", {}) for k in ("numeric", "probability")]
    ok = all(t.get("status") == "available" for t in tables) or (sample and all(t.get("reason") for t in tables))
    s.check("GET /v1/calibration has the development tables" + (" (sample: unavailable with a reason)" if sample else ""),
            st == 200 and ok, f"tables {[t.get('status') for t in tables]}")
    st, b, _ = s.call("GET", "/v1/ladder?metric=revenue")
    tiers = b.get("tiers", {})
    ok = (tiers.get("table", {}).get("status") == "available" and bool(tiers.get("rows"))) or (sample and bool(tiers.get("table", {}).get("reason")))
    s.check("GET /v1/ladder has the tier table" + (" (sample: unavailable with a reason)" if sample else ""), st == 200 and ok,
            f"{len(tiers.get('rows') or [])} tiers")
    st, b, _ = s.call("GET", f"/v1/claims/{urllib.parse.quote(claim_id, safe='')}/explanation")
    s.check(f"GET /v1/claims/{claim_id}/explanation answers available or unavailable with a reason", st == 200
            and (b.get("status") == "available" or bool(b.get("reason"))), f"{b.get('status')}")
    st, b, _ = s.call("POST", "/v1/predict", {"cik": cik, "metric_family": "revenue", "target_period": "FY2027",
                                              "comparison": "level", "guidance": {"op": ">=", "value": 1e9, "unit": "usd"}})
    s.check("POST /v1/predict with a typed claim answers with the family's base rate", st == 200
            and str(b.get("claim_id", "")).startswith("input:"), f"{b.get('status')}, p={(b.get('prediction') or {}).get('p_fulfilled')}")
    st, b, rid = s.call("GET", f"/v1/companies/{cik}/claims?metric=not_a_metric")
    err = b.get("error", {})
    s.check("a malformed request gets 422 in the uniform error shape", st == 422 and err.get("code") == "invalid_parameter"
            and err.get("request_id") == rid, f"request id {err.get('request_id')}")
    st, b, _ = s.call("GET", "/v1/claims/does-not-exist")
    s.check("an unknown claim gets 404 not_found", st == 404 and b.get("error", {}).get("code") == "not_found")
    return s


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("base_url", help="e.g. https://claimledger-api-xxxx-uc.a.run.app or http://localhost:8080")
    ap.add_argument("--out", help="write the request/response transcript here (evidence for M3-05.7)")
    ap.add_argument("--expect-commit", help="the commit (or its first characters) that must answer; waits for it first "
                    "(the COMMIT column of deploy.sh revisions)")
    ap.add_argument("--wait", type=float, default=60, help="seconds to wait for --expect-commit (default 60)")
    ap.add_argument("--expect-model", help="a run id that /v1/health's model_version must contain (M5-03.6: the promoted model)")
    args = ap.parse_args()
    s = run(args.base_url, args.expect_commit, args.wait, args.expect_model)
    if args.out:
        with open(args.out, "w") as f:
            f.write(f"# smoke test of {s.base}, {RUN} UTC, scripts/smoke_cloudrun.py\n\n" + "\n".join(s.transcript))
        print(f"transcript: {args.out}")
    print(f"{s.n} requests, {s.failed} failed checks; request ids smoke-{RUN}-1 .. smoke-{RUN}-{s.n}")
    return 1 if s.failed else 0


if __name__ == "__main__":
    sys.exit(main())
