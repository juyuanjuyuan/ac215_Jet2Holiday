"""The /v1 endpoints of src/api (M3-05.2, .4, .5): ready, pagination, ledger, predict, request logs and CORS. Offline, on the
synthetic fixture of conftest.py."""
import datetime as dt
import importlib
import json
import logging

from fastapi.testclient import TestClient

from conftest import CIK_A, CIK_B, CIK_C, DV1, claim_specs
import src.api.main as main


def _lines(caplog) -> list[dict]:
    return [json.loads(r.getMessage()) for r in caplog.records if r.name == "claimledger.api"]


def _base_rate(t0: dt.date, family: str = "revenue") -> tuple[int, int]:
    """Expected (fulfilled, n) of the development base rate, computed from the fixture spec (ADR-0021 decision 5)."""
    cutoff = min(t0, dt.date(2025, 1, 1))
    sample = [s for s in claim_specs() if s.get("family", "revenue") == family and not s.get("unscorable")
              and s["verdict"] in ("fulfilled", "not_fulfilled") and s["t0"] < dt.date(2025, 1, 1)
              and s["resolved"] is not None and s["resolved"] < cutoff]
    return sum(s["verdict"] == "fulfilled" for s in sample), len(sample)


def test_health_and_version_carry_both_versions(v1_client, monkeypatch):
    monkeypatch.setenv("MODEL_VERSION", "predictor_v0_test")
    assert v1_client.get("/v1/health").json() == {"status": "ok", "data_version": DV1, "model_version": "predictor_v0_test"}
    body = v1_client.get("/v1/version").json()
    assert body["contract_version"] == main.CONTRACT_VERSION and body["model_version"] == "predictor_v0_test"


def test_ready_lists_inputs_and_fails_without_the_resolver_output(v1_client, monkeypatch, tmp_path):
    body = v1_client.get("/v1/ready").json()
    assert body["ready"] is True
    assert body["inputs"]["resolved"] == {"available": True, "required": True, "rows": len(claim_specs())}
    assert body["inputs"]["predictions"]["available"] is False   # optional
    monkeypatch.setenv("RESOLVED_PATH", str(tmp_path / "nope.parquet"))
    r = v1_client.get("/v1/ready")
    assert r.status_code == 503 and r.json()["ready"] is False


def test_unversioned_m2_07_paths_still_answer(v1_client):
    assert v1_client.get("/health").json()["status"] == "ok"
    assert v1_client.get(f"/companies/{CIK_A}/claims").json()["total"] == v1_client.get(f"/v1/companies/{CIK_A}/claims").json()["total"]


def test_claims_are_paged_and_counts_come_before_the_page(v1_client):
    full = v1_client.get(f"/v1/companies/{CIK_A}/claims?limit=500").json()
    page = v1_client.get(f"/v1/companies/{CIK_A}/claims?limit=2&offset=3").json()
    assert page["total"] == full["total"] == 30 and page["n"] == 2 and (page["limit"], page["offset"]) == (2, 3)
    assert [i["claim_id"] for i in page["items"]] == [i["claim_id"] for i in full["items"][3:5]]
    assert page["counts"] == full["counts"]
    past = v1_client.get(f"/v1/companies/{CIK_A}/claims?offset=999").json()
    assert past["n"] == 0 and past["note"] == "offset is past the last claim"
    for bad in ("limit=0", "limit=501", "offset=-1"):
        r = v1_client.get(f"/v1/companies/{CIK_A}/claims?{bad}")
        assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_parameter"


def test_ledger_rows_are_family_by_horizon_next_to_the_peer_rate(v1_client):
    body = v1_client.get(f"/v1/companies/{CIK_A}/ledger").json()
    assert [(r["metric_family"], r["horizon"]) for r in body["rows"]] == [("gross_margin", "quarter"), ("revenue", "quarter"), ("revenue", "year")]
    rq = body["rows"][1]
    # 24 quarterly claims + purge + held-out (scored), open (indeterminate), unscorable (not scored)
    assert (rq["n_claims"], rq["n_scored"], rq["n_fulfilled"], rq["n_not_fulfilled"], rq["n_withdrawn"]) == (28, 26, 23, 3, 0)
    assert rq["fulfilled_rate"] == round(23 / 26, 4)
    assert rq["interval"]["low"] < rq["fulfilled_rate"] < rq["interval"]["high"]
    assert rq["peer"] == {"n_companies": 1, "n_scored": 10, "n_fulfilled": 8, "fulfilled_rate": 0.8, "interval": main._wilson(8, 10)}
    gm = body["rows"][0]
    assert gm["peer"] == {"n_companies": 0, "n_scored": 0, "n_fulfilled": 0, "fulfilled_rate": None, "interval": None}
    assert "Not a company score" in body["note"]
    assert not {"score", "fulfilled_rate", "trust"} & set(body)   # no company-level number
    assert v1_client.get(f"/v1/companies/{CIK_C}/ledger").json()["rows"] == []
    r = v1_client.get("/v1/companies/9999999999/ledger")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"



def test_unknown_route_and_wrong_method_use_the_uniform_error(v1_client):
    # Starlette's own 404 (no such route) and 405 (wrong method) go through the same error shape as the API's NotFound (M5-02.3)
    r = v1_client.get("/v1/no-such-resource")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found" and r.json()["error"]["status"] == 404
    r = v1_client.delete("/v1/claims")
    assert r.status_code == 405
    assert r.json()["error"]["code"] == "http_error" and r.json()["error"]["status"] == 405

def test_wilson_interval_matches_known_values():
    assert main._wilson(0, 0) is None
    w = main._wilson(8, 10)   # textbook value: 0.4902 to 0.9433
    assert (w["low"], w["high"]) == (0.4902, 0.9433)
    assert main._wilson(10, 10)["high"] == 1.0 and main._wilson(0, 10)["low"] == 0.0


def test_predict_open_claim_uses_only_purged_development_outcomes(v1_client):
    body = v1_client.post("/v1/predict", json={"claim_id": "a_open"}).json()
    k, n = _base_rate(dt.date(2026, 7, 30))
    assert (k, n) == (30, 36)   # a_purge (reported 2025-02) and the held-out claim are not in it
    assert body["status"] == "available" and body["model_version"] == "baseline"
    pred = body["prediction"]
    assert (pred["n"], pred["p_fulfilled"], pred["as_of"]) == (n, round(k / n, 4), "2026-07-30")
    assert pred["interval"] == main._wilson(k, n) and "baseline" in pred["method"]
    assert body["threshold"] == {"op": "between", "value": None, "low": 10e9, "high": 11e9, "unit": "usd"}
    assert "actual" not in body and "realized" not in json.dumps(body)


def test_predict_development_claim_is_point_in_time(v1_client):
    s = next(x for x in claim_specs() if x["pid"] == "a20")
    k, n = _base_rate(s["t0"])
    body = v1_client.post("/v1/predict", json={"claim_id": "a20"}).json()
    assert n >= main.MIN_SUPPORT and body["prediction"]["n"] == n and body["prediction"]["p_fulfilled"] == round(k / n, 4)


def test_predict_says_why_when_there_is_no_prediction(v1_client):
    early = v1_client.post("/v1/predict", json={"claim_id": "a00"}).json()
    assert early["status"] == "insufficient_support" and early["prediction"] is None and "at least 20" in early["reason"]
    held = v1_client.post("/v1/predict", json={"claim_id": "a_heldout"}).json()
    assert held["status"] == "withheld" and held["prediction"] is None and "M4-02" in held["reason"]
    gm = v1_client.post("/v1/predict", json={"claim_id": "a_gm"}).json()
    assert gm["status"] == "insufficient_support"
    unscorable = v1_client.post("/v1/predict", json={"claim_id": "a_unscorable"}).json()
    assert unscorable["status"] == "insufficient_support" and "not scorable" in unscorable["reason"]


def test_predict_rejects_bad_bodies_in_the_uniform_shape(v1_client):
    assert v1_client.post("/v1/predict", json={"claim_id": "nope"}).status_code == 404
    for kwargs in ({"json": {}}, {"json": {"claim_id": ""}}, {"json": {"claim_id": "a00", "extra": 1}},
                   {"content": b"not json", "headers": {"content-type": "application/json"}}):
        r = v1_client.post("/v1/predict", **kwargs)
        body = r.json()
        assert r.status_code == 422 and body["error"]["code"] == "invalid_parameter" and body["error"]["request_id"]


def test_one_json_log_line_per_request_without_text_or_query_values(v1_client, caplog):
    caplog.set_level(logging.INFO, logger="claimledger.api")
    r = v1_client.get(f"/v1/companies/{CIK_A}/claims?limit=3", headers={"X-Request-ID": "req-123"})
    assert r.headers["X-Request-ID"] == "req-123"
    (line,) = _lines(caplog)
    assert line["severity"] == "INFO" and line["request_id"] == "req-123" and line["status"] == 200
    assert line["route"] == "/v1/companies/{cik}/claims" and line["path"] == f"/v1/companies/{CIK_A}/claims"
    assert line["data_version"] == DV1 and line["model_version"] == "baseline" and line["latency_ms"] >= 0
    raw = caplog.records[-1].getMessage()
    assert "text" not in line and "SECRET SENTENCE" not in raw and "limit" not in raw


def test_bad_request_logs_a_warning_and_echoes_the_request_id(v1_client, caplog):
    caplog.set_level(logging.INFO, logger="claimledger.api")
    r = v1_client.get(f"/v1/companies/{CIK_A}/claims?metric=eps", headers={"X-Request-ID": "bad id with spaces"})
    rid = r.json()["error"]["request_id"]
    assert rid != "bad id with spaces" and r.headers["X-Request-ID"] == rid   # an unsafe id is replaced
    (line,) = _lines(caplog)
    assert line["severity"] == "WARNING" and line["status"] == 422 and line["request_id"] == rid and "eps" not in json.dumps(line)


def test_log_path_keeps_the_claim_number_after_the_hash(v1_client, caplog):
    caplog.set_level(logging.INFO, logger="claimledger.api")
    v1_client.get("/v1/claims/a00%231")   # real claim ids look like 4bb2ae0c4b35eaf094f7#1
    (line,) = _lines(caplog)
    assert line["route"] == "/v1/claims/{claim_id}" and line["path"] == "/v1/claims/a00#1"


def test_endpoint_bug_gives_500_uniform_error_and_an_error_line(v1_client, caplog, monkeypatch):
    message = "SECRET SENTENCE" + " in an exception message"   # not on the raising line, which the stack trace shows

    def broken():
        raise RuntimeError(message)
    monkeypatch.setattr(main, "_companies", broken)
    caplog.set_level(logging.INFO, logger="claimledger.api")
    r = v1_client.get("/v1/companies")
    assert r.status_code == 500 and r.json()["error"]["code"] == "internal_error"
    (line,) = _lines(caplog)
    assert line["severity"] == "ERROR" and line["error_type"] == "RuntimeError" and "broken" in line["stack_trace"]
    assert "SECRET SENTENCE" not in caplog.records[-1].getMessage()


def test_log_line_links_to_cloud_trace_when_the_project_is_known(v1_client, caplog, monkeypatch):
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "proj-x")
    caplog.set_level(logging.INFO, logger="claimledger.api")
    v1_client.get("/v1/health", headers={"X-Cloud-Trace-Context": "abc123def/1;o=1"})
    assert _lines(caplog)[0]["logging.googleapis.com/trace"] == "projects/proj-x/traces/abc123def"


def test_cors_only_for_configured_origins(monkeypatch):
    assert "access-control-allow-origin" not in TestClient(main.app).get("/v1/health", headers={"Origin": "https://x.example"}).headers
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "https://ok.example, https://other.example")
    try:
        cors_app = importlib.reload(main).app
        c = TestClient(cors_app)
        pre = c.options("/v1/predict", headers={"Origin": "https://ok.example", "Access-Control-Request-Method": "POST"})
        assert pre.status_code == 200 and pre.headers["access-control-allow-origin"] == "https://ok.example"
        assert "access-control-allow-origin" not in c.get("/v1/health", headers={"Origin": "https://evil.example"}).headers
    finally:
        monkeypatch.delenv("CORS_ALLOW_ORIGINS")
        importlib.reload(main)


def test_companies_list_counts_claims_per_company(v1_client):
    items = {c["cik"]: c["n_claims"] for c in v1_client.get("/v1/companies").json()["items"]}
    assert items == {CIK_A: 30, CIK_B: 11, CIK_C: 0}
