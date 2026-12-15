"""Mock API for the screenshots of ADR-0052 (evidence only, not part of any stage; see README.md in this folder).

The claim items of McCormick 8d3c1b4fe24794c65672#1 and Pegasystems 7192f645d3fc12a5df88#1 in the shape of the real API (taken from the
synthetic test bundle's open claim, then overwritten with the captured fields of docs/evidence/ms5/blog_dynamic/api_capture.json), with
`dynamic.events` computed by src/api/main.py `_events` on the companies' 2026 claims and filings read from the deployed API
(live_rows.json).
Usage: uv run --project src/api python mock_api.py <repo> <live_rows.json> <port>
"""
import copy, json, sys, tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

repo, rows_path, port = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3])
sys.path[:0] = [str(repo), str(repo / "tests" / "api")]
import pytest  # noqa: F401  (fixtures modules import it)
from fastapi.testclient import TestClient
import src.api.main as main
import test_dynamic_families as tdf
from src.resolve import split as splitmod

tmp = Path(tempfile.mkdtemp())
splitmod.ACCESS_LOG = tmp / "log.jsonl"
import src.api.tables as tables
tables.SELECTION_DIR = tmp / "none"
tdf._build(tmp, tdf.dynamic_rows(), tdf.family_rows(), tdf.analyst_rows(), tdf.combined_rows())
import os
os.environ.update(BUNDLE_DIR=str(tmp / "b"), PREDICTIONS_PATH=str(tmp / "x.parquet"), STAGE_STATUS_DIR=str(tmp / "o"))
client = TestClient(main.app)
base = client.get("/v1/claims/a_open").json()
version = client.get("/v1/version").json()
expl = client.get("/v1/claims/a_open/explanation").json()

live = json.loads(rows_path.read_text())
cap = json.loads((repo / "docs/evidence/ms5/blog_dynamic/api_capture.json").read_text())
rows = []
for r in live["rows"]:
    rows.append({**{c: None for c in main.FLAT_COLUMNS}, **{k: v for k, v in r.items() if k != "form"}, "verdict_reason": "not_yet_reported"})
filings = {a: {"accession": a, "cik": cik, "form": f, "filing_date": d, "t0_date": d} for cik, fs in live["filings"].items() for a, (f, d) in fs.items()}
by_cik = {}
for r in rows:
    by_cik.setdefault(r["cik"], []).append(r)
main._resolved = lambda: rows
main._index = lambda _rows: {"by_cik": by_cik}
main._filings_by_accession = lambda: filings
main._filings_of = lambda cik: [f for f in filings.values() if f["cik"] == cik]
main._companies = lambda: [{"cik": c, "fye_month": m} for c, m in live["fye"].items()]

items = {}
for c in cap["claims"]:
    it = copy.deepcopy(base["item"])
    r = next(x for x in rows if x["proposition_id"] == c["claim_id"])
    hist = [{"as_of": a, "horizon": h, "p_fulfilled": p} for a, h, p in c["history"]]
    cur = hist[-1]
    it.update(claim_id=c["claim_id"], cik=c["cik"], ticker=c["ticker"])
    it["claim"].update(metric_family="revenue", metric_text="net sales" if c["ticker"] == "MKC" else "revenue", target_period="FY2026",
                       target_period_kind="explicit", comparison=r["comparison"], base_period=r["base_period"],
                       guidance={**it["claim"]["guidance"], **c["guidance"]})
    it["source"].update(accession=c["accession"], form=c["form"], t0_date=c["t0_date"], text=c["text"],
                        filing_url=main._filing_url(c["cik"], c["accession"]))
    it["verdict"].update(status="not_resolved", reason="not_yet_reported", resolved_at=None, source=None, evidence=[])
    it["actual"].update(status="not_available", value=None, base_value=None, fact_accession=None, reported_on=None, filing_url=None,
                        reason="not_yet_reported")
    d = it["dynamic"]
    d.update(p_fulfilled=cur["p_fulfilled"], horizon=cur["horizon"], as_of=cur["as_of"], expected_release=c["expected_release"],
             model="B2p", model_version=c["model_version"], label_run_id=c["label_run_id"], previous=None, changes=[], history=hist,
             published=[{"as_of": a, "horizon": h, "p_fulfilled": p, "model_version": c["model_version"], "serving_run": run}
                        for a, h, p, run in c["published"] if a != cur["as_of"]],
             events=main._events(r, cur["as_of"]))
    for k in ("analyst_probability", "combined_probability"):
        it[k] = {**it[k], "status": "not_available", "display": None, "p_fulfilled": None, "history": [], "reason": "blanked in this mock"}
    it["family_probability"] = {**it["family_probability"], "status": "not_available", "display": None, "p_fulfilled": None,
                                "base_rate": None, "reason": "blanked in this mock"}
    items[c["claim_id"]] = {**base, "item": it}
    print(c["ticker"], json.dumps(d["events"], indent=0))

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        p = unquote(self.path.split("?")[0])
        body, code = None, 200
        if p == "/v1/version":
            body = version
        elif p.startswith("/v1/claims/") and p.endswith("/explanation"):
            body, code = {"error": {"status": 404, "code": "not_found", "message": "no explanation in this mock", "request_id": "mock"}}, 404
        elif p.startswith("/v1/claims/"):
            body = items.get(p[len("/v1/claims/"):])
            if body is None:
                body, code = {"error": {"status": 404, "code": "not_found", "message": "not in this mock", "request_id": "mock"}}, 404
        else:
            body, code = {"error": {"status": 404, "code": "not_found", "message": "not in this mock", "request_id": "mock"}}, 404
        raw = json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(raw)))
        self.end_headers(); self.wfile.write(raw)
    def log_message(self, *a): pass

if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
