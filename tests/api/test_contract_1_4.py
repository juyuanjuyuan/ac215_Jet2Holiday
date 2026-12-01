"""Contract 1.4.0 (M4-05, ADR-0048) on a serving bundle, offline, on SYNTHETIC data (test-only, never used for the demo).

The synthetic label store of test_bundle.py gets the label store v5 columns the 1.4.0 blocks read: verdict sources and evidence
(ADR-0032), withdrawals (ADR-0022), resolvability tiers and the directional verdict (ADR-0027). The calibration tables are reshaped
from the committed M4-01 and M4-02 metric files (they hold aggregates only, no held-out row). Every response is checked against
docs/api/openapi.yaml.
"""
import csv
import gzip
import hashlib
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from conftest import A_NOT_FULFILLED, CIK_A, CIK_B, CIK_C
from test_bundle import bundle_specs, make_inputs
from test_contract import _response_schema, _validator
from test_dynamic_families import DYN_VERSION, LIVE, dynamic_rows
import src.api.bundle as bundle
import src.api.main as main
import src.api.tables as tables
from src.resolve import split as splitmod

WEB_URL = "https://example.com/news/a03"
WEB_HASH = "ab" * 32
REL_ACC, TEXT_ACC, WD_ACC = "0000000011-19-000101", "0000000011-19-000102", "0000000011-19-000104"


def _tier(pid: str) -> int:
    """a00-a09 tier 3, a10-a15 tier 2, a16-a19 tier 1, a20-a23 tier 0; every other claim tier 3."""
    if pid[0] == "a" and pid[1:].isdigit():
        i = int(pid[1:])
        return 3 if i < 10 else 2 if i < 16 else 1 if i < 20 else 0
    return 3


def _v5(spec: dict, split: str) -> dict:
    """The label store v5 columns for one synthetic claim (src/resolve/README.md)."""
    pid, verdict = spec["pid"], spec["verdict"]
    scored = verdict in ("fulfilled", "not_fulfilled", "withdrawn")
    out = {c: None for c in ("evidence_accession", "evidence_url", "evidence_quote", "withdrawal_accession", "withdrawal_sent_id",
                             "withdrawal_quote")}
    out.update(extractor_tier=_tier(pid), verdict_source="xbrl" if scored else None, dir_direction="increase")
    tier = _tier(pid)
    if verdict == "indeterminate" and spec.get("reason") == "not_yet_reported":
        out.update(dir_verdict="indeterminate", dir_reason="not_yet_reported")
    elif tier == 0:
        out.update(dir_verdict="indeterminate", dir_reason="tier_0", dir_direction=None)
    elif not scored:
        out.update(dir_verdict="indeterminate", dir_reason="unscorable_by_extractor")
    else:
        out.update(dir_verdict=verdict if tier == 3 else "fulfilled" if tier == 2 else "not_fulfilled", dir_reason=None)
    if pid == "a01":
        out.update(verdict_source="company_release", evidence_accession=REL_ACC, evidence_quote="Revenue was $10.6 billion.")
    elif pid == "a02":
        out.update(verdict_source="sec_filing_text", evidence_accession=TEXT_ACC, evidence_quote="Net sales rose to $10.7 billion.")
    elif pid == "a03":
        out.update(verdict_source="web", evidence_url=WEB_URL, evidence_quote="The company reported revenue of $10.4 billion.")
    elif pid == "a04":
        out.update(verdict_source="sec_filing_text", withdrawal_accession=WD_ACC, withdrawal_sent_id="s_wd_a04",
                   withdrawal_quote="We are withdrawing our outlook.")
    return out


def _with_v5(inputs: dict) -> dict:
    """Rewrite the synthetic label store with the v5 columns (a04 withdrawn) and its manifest's sha256."""
    labels = inputs["labels"]
    rows = pq.read_table(labels).to_pylist()
    specs = {s["pid"]: s for s in bundle_specs()}
    for r in rows:
        if r["proposition_id"] == "a04":
            r["verdict"] = specs["a04"]["verdict"] = "withdrawn"
        r.update(_v5(specs[r["proposition_id"]], r["split"]))
    pq.write_table(pa.Table.from_pylist(rows), labels)
    manifest = json.loads(inputs["label_manifest"].read_text())
    manifest["outputs"]["labels.parquet"] = hashlib.sha256(labels.read_bytes()).hexdigest()
    inputs["label_manifest"].write_text(json.dumps(manifest))
    return inputs


def _web_evidence(path) -> None:
    with gzip.open(path, "wt", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["proposition_id", "verdict_source", "evidence_url", "retrieved_at", "content_sha256"])
        w.writeheader()
        w.writerow({"proposition_id": "a03", "verdict_source": "web", "evidence_url": WEB_URL, "retrieved_at": "2026-11-20T10:00:00Z",
                    "content_sha256": WEB_HASH})
        w.writerow({"proposition_id": "a05", "verdict_source": "", "evidence_url": "", "retrieved_at": "", "content_sha256": ""})


@pytest.fixture()
def built14(tmp_path, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "heldout_access.jsonl")
    inputs = _with_v5(make_inputs(tmp_path / "in"))
    pq.write_table(pa.Table.from_pylist(dynamic_rows()), tmp_path / "dynamic.parquet")
    _web_evidence(tmp_path / "verdicts.csv.gz")
    out = tmp_path / "bundle"
    meta = bundle.build(inputs["labels"], inputs["processed"], inputs["records"], out, inputs["label_manifest"], include_heldout=True,
                        dynamic=tmp_path / "dynamic.parquet", web_evidence=tmp_path / "verdicts.csv.gz")
    return {"out": out, "meta": meta, "tmp": tmp_path, "inputs": inputs}


@pytest.fixture()
def client(built14, monkeypatch):
    monkeypatch.setenv("BUNDLE_DIR", str(built14["out"]))
    for var in ("DATA_VERSION_API", "DATA_NOTICE", "MODEL_VERSION"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("PREDICTIONS_PATH", str(built14["tmp"] / "no_baselines.parquet"))
    monkeypatch.setenv("STAGE_STATUS_DIR", str(built14["tmp"] / "out"))
    return TestClient(main.app)


def _ok(client, method: str, template: str, path: str, body=None, status: int = 200) -> dict:
    r = client.request(method.upper(), path, json=body)
    assert r.status_code == status, r.text
    errors = sorted(_validator(_response_schema(template, method, r.status_code)).iter_errors(r.json()), key=str)
    assert not errors, f"{path}: {list(errors[0].absolute_path)}: {errors[0].message}"
    return r.json()


def _item(client, pid: str) -> dict:
    return _ok(client, "get", "/v1/claims/{claim_id}", f"/v1/claims/{pid}")["item"]


# ---- the bundle -----------------------------------------------------------------------------------------------------

def test_bundle_records_the_tables_and_their_inputs(built14):
    meta, out = built14["meta"], built14["out"]
    assert {"ladder.json", "calibration.json"} <= set(meta["outputs"])
    assert meta["ladder"]["predicate"] == "direction_v1" and meta["ladder"]["families"] == ["gross_margin", "revenue"]
    assert set(meta["calibration"]["inputs"]) == set(tables.CALIBRATION_INPUTS)
    for k, p in tables.CALIBRATION_INPUTS.items():
        assert meta["calibration"]["inputs"][k]["sha256"] == tables.sha256(p)
    assert meta["web_evidence"] == {"input": {"verdicts.csv.gz": bundle.sha256(built14["tmp"] / "verdicts.csv.gz")}, "pages": 1,
                                    "joined_rows": 1}
    claims = {r["proposition_id"]: r for r in pq.read_table(out / "claims.parquet").to_pylist()}
    assert claims["a03"]["retrieved_at"] == "2026-11-20T10:00:00Z" and claims["a03"]["content_hash"] == WEB_HASH
    assert claims["a20"]["extractor_tier"] == 0 and claims["a01"]["verdict_source"] == "company_release"


def test_no_calibration_leaves_the_tables_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr(splitmod, "ACCESS_LOG", tmp_path / "log.jsonl")
    i = make_inputs(tmp_path / "in")
    bundle.build(i["labels"], i["processed"], i["records"], tmp_path / "b", i["label_manifest"], calibration_inputs={})
    cal = json.loads((tmp_path / "b" / "calibration.json").read_text())
    cell = cal["families"]["revenue"]["heldout"]
    assert cal["inputs"] == {} and cell["numeric"]["table"]["status"] == "unavailable" and cell["probability"]["rows"] == []


# ---- the claim item -------------------------------------------------------------------------------------------------

def test_xbrl_verdict_links_its_fact(client):
    v = _item(client, "a00")["verdict"]
    assert v["source"] == "xbrl" and v["resolved_at"] == "2018-04-30"
    assert [(e["kind"], e["accession"]) for e in v["evidence"]] == [("xbrl_fact", f"{CIK_A}-fact-a00")]
    assert v["directional"] == {"status": "fulfilled", "reason": None, "direction": "increase"}


@pytest.mark.parametrize("pid,source,kind,accession,url", [
    ("a01", "company_release", "sec_sentence", REL_ACC, None),
    ("a02", "sec_filing_text", "sec_sentence", TEXT_ACC, None),
    ("a03", "web", "web_page", None, WEB_URL),
])
def test_every_source_carries_its_evidence(client, pid, source, kind, accession, url):
    v = _item(client, pid)["verdict"]
    assert v["source"] == source and len(v["evidence"]) == 1
    e = v["evidence"][0]
    assert (e["kind"], e["accession"], e["url"]) == (kind, accession, url) and e["quote"]
    if kind == "web_page":
        assert (e["retrieved_at"], e["content_hash"], e["filing_url"]) == ("2026-11-20T10:00:00Z", WEB_HASH, None)
    else:
        assert e["filing_url"].endswith(accession.replace("-", "") + "/")


def test_withdrawal_cites_the_withdrawing_sentence(client):
    v = _item(client, "a04")["verdict"]
    assert v["status"] == "withdrawn" and v["evidence"][0]["kind"] == "sec_sentence"
    assert (v["evidence"][0]["accession"], v["evidence"][0]["sent_id"]) == (WD_ACC, "s_wd_a04")


def test_tier_and_directional_verdict(client):
    assert _item(client, "a12")["claim"]["resolvability_tier"] == 2
    assert _item(client, "a12")["verdict"]["directional"]["status"] == "fulfilled"
    assert _item(client, "a21")["verdict"]["directional"] == {"status": "indeterminate", "reason": "tier_0", "direction": None}
    assert _item(client, LIVE)["verdict"]["directional"]["status"] == "not_resolved"


def test_open_and_unscorable_claims_have_no_source_or_evidence(client):
    for pid in (LIVE, "a_unscorable"):
        v = _item(client, pid)["verdict"]
        assert (v["source"], v["evidence"], v["resolved_at"]) == (None, [], None)


def test_ledger_counts_by_source_sum_to_the_row(client):
    body = _ok(client, "get", "/v1/companies/{cik}/ledger", f"/v1/companies/{CIK_A}/ledger")
    row = next(r for r in body["rows"] if (r["metric_family"], r["horizon"]) == ("revenue", "quarter"))
    by = {s["verdict_source"]: s for s in row["by_source"]}
    assert set(by) == {"xbrl", "company_release", "sec_filing_text", "web"}
    assert [s["verdict_source"] for s in row["by_source"]] == list(main.SOURCE_ORDER)
    assert sum(s["n_scored"] for s in row["by_source"]) == row["n_scored"]
    assert sum(s["n_fulfilled"] for s in row["by_source"]) == row["n_fulfilled"]
    assert by["sec_filing_text"]["n_withdrawn"] == 1 == row["n_withdrawn"]


# ---- search and peers -----------------------------------------------------------------------------------------------

def test_search_filters_sorts_and_pages(client):
    body = _ok(client, "get", "/v1/claims", "/v1/claims?state=open")
    assert [i["claim_id"] for i in body["items"]] == [LIVE] and body["filters"]["state"] == "open"
    web = _ok(client, "get", "/v1/claims", "/v1/claims?source=web")
    assert [i["claim_id"] for i in web["items"]] == ["a03"]
    asc = _ok(client, "get", "/v1/claims", f"/v1/claims?cik={CIK_B}&sort=t0_asc&limit=3&offset=1")
    assert asc["total"] == 11 and asc["n"] == 3 and [i["claim_id"] for i in asc["items"]] == ["b01", "b02", "b03"]
    wd = _ok(client, "get", "/v1/claims", "/v1/claims?status=withdrawn&status=not_fulfilled&metric=revenue&horizon=quarter")
    assert {i["claim_id"] for i in wd["items"]} == {"a04"} | {f"a{i:02d}" for i in A_NOT_FULFILLED} | {"b02", "b07"}
    dated = _ok(client, "get", "/v1/claims", "/v1/claims?issued_from=2025-01-01&issued_to=2025-12-31")
    assert {i["claim_id"] for i in dated["items"]} == {"a_heldout", "a_heldout_ind"}   # held-out claims are shown (ADR-0025)


def test_search_matches_ticker_name_and_metric_text_but_not_filing_text(client):
    assert _ok(client, "get", "/v1/claims", "/v1/claims?q=bbb")["total"] == 11
    assert _ok(client, "get", "/v1/claims", "/v1/claims?q=company%20ccc")["total"] == 0           # CCC has no claims
    sentence = _item(client, "a00")["source"]["text"]
    assert _ok(client, "get", "/v1/claims", "/v1/claims?q=" + sentence.split()[-1][:8].lower())["note"] in (None, main.SEARCH_NOTE_EMPTY)


def test_peers_are_the_other_companies_with_claims(client):
    body = _ok(client, "get", "/v1/companies/{cik}/peers", f"/v1/companies/{CIK_A}/peers")
    assert body["rule"] == "all_other_served" and [c["cik"] for c in body["companies"]] == [CIK_B]
    assert body["companies"][0]["ff12"] == "BusEq" and body["peer_group"] == main.LEDGER_PEER_GROUP
    assert CIK_C not in {c["cik"] for c in body["companies"]}
    _ok(client, "get", "/v1/companies/{cik}/peers", "/v1/companies/9999999999/peers", status=404)


# ---- calibration and ladder -----------------------------------------------------------------------------------------

def test_calibration_reshapes_the_committed_metrics_without_changing_them(client):
    held = _ok(client, "get", "/v1/calibration", "/v1/calibration?metric=revenue&set=heldout")
    run = json.loads(tables.CALIBRATION_INPUTS["heldout_a0"].read_text())["metrics"]["main"]["pooled"]
    a0 = next(r for r in held["numeric"]["rows"] if (r["model"], r["year"]) == ("A0", "all"))
    assert (a0["coverage"], a0["mae"], a0["pinball"], a0["level"]) == (run["candidate.coverage80"][0], run["candidate.mae"][0],
                                                                       run["candidate.pinball"][0], 0.8)
    b2 = json.loads(tables.CALIBRATION_INPUTS["heldout_b2"].read_text())["metrics"]["points"]
    rows = {(r["source"], r["horizon"]): r for r in held["probability"]["rows"]}
    for point in tables.POINTS:
        got, want = rows[("dynamic_B2p", point)], b2[point]["B2p"]
        assert got["brier"] == round(want["brier"], 4) and len(got["bins"]) == len(want["reliability"])
        assert got["brier_minus_base_rate"]["value"] == round(want["d_vs_b0"][0], 4)
        assert rows[("base_rate", point)]["brier_minus_base_rate"] is None
    assert held["numeric"]["table"]["status"] == held["probability"]["table"]["status"] == "available"
    dev = _ok(client, "get", "/v1/calibration", "/v1/calibration")
    assert dev["set"] == "development" and dev["metric_family"] == "revenue" and "not the held-out test" in dev["note"]
    assert {r["year"] for r in dev["numeric"]["rows"]} == {"all", "2019", "2020", "2021", "2022", "2023", "2024"}


def test_calibration_of_another_family_says_why_not(client):
    body = _ok(client, "get", "/v1/calibration", "/v1/calibration?metric=capex")
    assert body["numeric"]["table"]["status"] == "unavailable" and "revenue predictors only" in body["numeric"]["table"]["reason"]


def test_ladder_counts_development_rows_by_tier(client):
    body = _ok(client, "get", "/v1/ladder", "/v1/ladder?metric=revenue")
    dev = [s for s in bundle_specs() if splitmod.split_of(s["t0"], s["resolved"], s.get("reason")) == "development"
           and s.get("family", "revenue") == "revenue"]
    tiers = {r["tier"]: r for r in body["tiers"]["rows"]}
    for t in (3, 2, 1):
        rows = [s for s in dev if _tier(s["pid"]) == t]
        assert tiers[t]["n_claims"] == len(rows)
    scored3 = [s for s in dev if _tier(s["pid"]) == 3 and s["verdict"] in ("fulfilled", "not_fulfilled", "withdrawn")]
    assert tiers[3]["fulfilled"]["n"] == len(scored3)
    assert tiers[2]["fulfilled"]["rate"] == 1.0 and tiers[1]["fulfilled"]["rate"] == 0.0
    tiered = [s for s in dev if _tier(s["pid"]) is not None]
    assert body["not_falsifiable"]["share"] == tables.rate(sum(_tier(s["pid"]) == 0 for s in tiered), len(tiered))
    methods = {e["method"]: e for e in body["selection"]}
    assert methods["naive"]["status"]["status"] == "available" and methods["naive"]["value"] is not None
    assert all(methods[m]["status"]["status"] == "unavailable" for m in ("ladder_extrapolated", "ipw", "bounds_worst_case",
                                                                         "bounds_monotone"))
    assert body["set"] == "development" and body["predicate"] == "direction_v1"


def test_ladder_never_counts_heldout_or_live_rows(built14):
    lad = json.loads((built14["out"] / "ladder.json").read_text())
    n_dev = sum(splitmod.split_of(s["t0"], s["resolved"], s.get("reason")) == "development" for s in bundle_specs())
    assert lad["rows_counted"] == n_dev


def test_ladder_of_a_family_without_the_directional_predicate(client):
    body = _ok(client, "get", "/v1/ladder", "/v1/ladder?metric=gross_margin")
    assert body["tiers"]["table"]["status"] == "unavailable" and "revenue only" in body["tiers"]["table"]["reason"]
    assert body["not_falsifiable"]["table"]["status"] == "available"


# ---- explanation and predict ----------------------------------------------------------------------------------------

def test_template_explanation_of_a_development_claim(client):
    item = _item(client, "a20")
    assert item["explanation"] == {"status": "available", "kind": "template", "href": "/v1/claims/a20/explanation"}
    body = _ok(client, "get", "/v1/claims/{claim_id}/explanation", "/v1/claims/a20/explanation")
    e = body["explanation"]
    pred = _ok(client, "post", "/v1/predict", "/v1/predict", {"claim_id": "a20"})["prediction"]
    assert e["kind"] == "template" and e["drivers"] == [] and e["probability"]["source"] == "base_rate"
    assert e["probability"]["p_fulfilled"] == pred["p_fulfilled"] and e["probability"]["interval"] == pred["interval"]
    assert e["citations"][0]["sent_id"] == "s_a20" and "Not investment advice" in " ".join(e["caveats"])
    assert "not as a company score" in e["text"] and "trust" not in e["text"].lower()


def test_template_explanation_of_a_live_claim_uses_the_dynamic_probability(client):
    e = _ok(client, "get", "/v1/claims/{claim_id}/explanation", f"/v1/claims/{LIVE}/explanation")["explanation"]
    assert e["probability"] == {"p_fulfilled": 0.83, "interval": None, "source": "dynamic", "as_of": "2026-10-29"}
    assert e["versions"]["predictor"] == DYN_VERSION


@pytest.mark.parametrize("pid", ["a_heldout", "a_unscorable"])
def test_no_explanation_says_why(client, pid):
    assert _item(client, pid)["explanation"] == {"status": "unavailable", "kind": None, "href": None}
    body = _ok(client, "get", "/v1/claims/{claim_id}/explanation", f"/v1/claims/{pid}/explanation")
    assert body["status"] == "unavailable" and body["explanation"] is None and body["reason"]


def test_typed_claim_gets_the_base_rate_and_a_stable_id(client):
    typed = {"cik": CIK_A, "metric_family": "revenue", "target_period": "FY2026Q4", "comparison": "yoy_pct",
             "guidance": {"op": ">=", "value": 5.0, "unit": "pct"}}
    a = _ok(client, "post", "/v1/predict", "/v1/predict", typed)
    b = _ok(client, "post", "/v1/predict", "/v1/predict", dict(reversed(list(typed.items()))))
    assert a["claim_id"] == b["claim_id"] and a["claim_id"].startswith("input:") and len(a["claim_id"]) == 18
    live = _ok(client, "post", "/v1/predict", "/v1/predict", {"claim_id": LIVE})   # t0 after 2025: the same cutoff as a typed claim
    assert a["prediction"]["p_fulfilled"] == live["prediction"]["p_fulfilled"] and a["prediction"]["n"] == live["prediction"]["n"]
    assert a["input"] == typed and a["target"]["t0_date"] is None and a["explanation"]["status"] == "unavailable"
    assert {a[k]["status"] for k in ("dynamic", "analyst_probability", "combined_probability")} == {"not_available"}
    assert a["prediction"]["outcome"]["status"] == "not_available"
    _ok(client, "post", "/v1/predict", "/v1/predict", {**typed, "cik": "0000000099"}, status=404)
    _ok(client, "post", "/v1/predict", "/v1/predict", {**typed, "target_period": "2026"}, status=422)


def test_base_rate_index_equals_the_scan(client):
    resolved = main._resolved()
    for r in resolved:
        t0 = main._day(r["t0_date"])
        if t0 is None:
            continue
        cutoff = min(t0, main.HELD_OUT_FROM)
        sample = [x for x in resolved if x["metric_family"] == r["metric_family"] and not x["unscorable_reason"]
                  and x["verdict"] in main.BASELINE_VERDICTS and (main._day(x["t0_date"]) or "9999") < main.HELD_OUT_FROM
                  and (main._day(x["fact_filed_date"]) or "9999") < cutoff]
        assert main._base_rate(resolved, r["metric_family"], cutoff) == (sum(x["verdict"] == "fulfilled" for x in sample), len(sample))


# ---- logs and errors (M4-05.7) --------------------------------------------------------------------------------------

def test_new_routes_log_one_line_without_text_or_query_values(client, caplog):
    caplog.set_level("INFO", logger="claimledger.api")
    paths = ["/v1/claims?q=secret-query-value", f"/v1/companies/{CIK_A}/peers", "/v1/calibration?set=heldout", "/v1/ladder",
             "/v1/claims/a01/explanation"]
    for p in paths:
        client.get(p)
    lines = [json.loads(r.getMessage()) for r in caplog.records if r.name == "claimledger.api"]
    assert len(lines) == len(paths)
    blob = json.dumps(lines)
    assert "secret-query-value" not in blob and "SECRET" not in blob and "Revenue was" not in blob
    assert all(line["status"] == 200 and line["request_id"] for line in lines)


def test_new_routes_answer_errors_in_the_uniform_shape(client):
    for path in ("/v1/claims?limit=0", "/v1/claims?state=closed", "/v1/calibration?set=test", "/v1/claims/nope/explanation"):
        r = client.get(path, headers={"X-Request-ID": "req-14"})
        body = r.json()
        assert r.status_code in (404, 422) and body["error"]["request_id"] == "req-14" == r.headers["X-Request-ID"]
        assert set(body) == {"error", "data_version", "model_version"}


# ---- M4-10's cached LLM explanations (M4-05.9) ----------------------------------------------------------------------

def _llm(template: dict, **probability) -> dict:
    """An LLM explanation shaped like M4-10's: the template's numbers, kind llm, a driver and the generator's versions."""
    e = json.loads(json.dumps(template))
    e.update(kind="llm", text="The company met most of its earlier revenue guidance; the base rate of its peers is lower.",
             drivers=[{"feature": "own_hit_rate", "label": "the company's earlier hit rate", "sign": "raises"}],
             caveats=["Not investment advice. A miss is not an accusation of bad faith."])
    e["probability"].update(probability)
    e["versions"].update(prompt="explain_v2", llm="claude-sonnet-5-5", index="bm25_v1")
    return e


@pytest.fixture()
def with_explanations(built14, client, monkeypatch):
    """The bundle of built14 rebuilt with an explanations.jsonl: a matching LLM explanation (a20), a stale one (the live claim, an
    older as_of) and one line for each reason a line is dropped."""
    get = lambda pid: _ok(client, "get", "/v1/claims/{claim_id}/explanation", f"/v1/claims/{pid}/explanation")["explanation"]
    a20, live = get("a20"), get(LIVE)
    bad_keys = _llm(get("a22"))
    del bad_keys["drivers"]
    bad_driver = _llm(get("a18"))
    bad_driver["drivers"][0]["effect"] = 0.1                       # M4-10's internal driver field, not in the contract
    bad_citation = _llm(get("a19"))
    del bad_citation["citations"][0]["filing_url"]
    lines = [
        {"claim_id": "a20", "as_of": a20["probability"]["as_of"], "explanation": _llm(a20)},
        {"claim_id": LIVE, "as_of": "2026-10-22", "explanation": _llm(live, as_of="2026-10-22")},
        {"claim_id": "a_heldout", "as_of": "2025-03-01", "explanation": _llm(a20, as_of="2025-03-01")},
        {"claim_id": "nope", "as_of": "2020-01-01", "explanation": _llm(a20, as_of="2020-01-01")},
        {"claim_id": "a21", "as_of": get("a21")["probability"]["as_of"], "explanation": get("a21")},
        {"claim_id": "a22", "as_of": get("a22")["probability"]["as_of"], "explanation": bad_keys},
        {"claim_id": "a23", "as_of": "1999-01-01", "explanation": _llm(get("a23"))},
        {"claim_id": "a18", "as_of": bad_driver["probability"]["as_of"], "explanation": bad_driver},
        {"claim_id": "a19", "as_of": bad_citation["probability"]["as_of"], "explanation": bad_citation},
    ]
    path = built14["tmp"] / "explanations.jsonl"
    path.write_text("".join(json.dumps(x) + "\n" for x in lines) + "\n")
    out = built14["tmp"] / "bundle_expl"
    meta = _rebuild(built14, out, explanations=path, explanations_sha256=bundle.sha256(path))
    monkeypatch.setenv("BUNDLE_DIR", str(out))
    return {"meta": meta, "out": out, "path": path, "lines": lines, "a20": a20, "live": live}


def _rebuild(built14, out, **kw):
    """built14's bundle call into another directory, with extra arguments."""
    inp = built14["inputs"]
    return bundle.build(inp["labels"], inp["processed"], inp["records"], out, inp["label_manifest"], include_heldout=True,
                        dynamic=built14["tmp"] / "dynamic.parquet", web_evidence=built14["tmp"] / "verdicts.csv.gz", **kw)


def test_bundle_keeps_servable_explanations_and_counts_the_rest(with_explanations):
    meta, out = with_explanations["meta"], with_explanations["out"]
    m = meta["explanations"]
    assert m["input"] == {"explanations.jsonl": bundle.sha256(with_explanations["path"])} and m["lines"] == 9 and m["kept"] == 2
    assert m["dropped"] == {"as_of_differs_from_probability": 1, "bad_citations": 1, "bad_drivers": 1, "heldout": 1,
                            "not_a_served_claim": 1, "not_an_explanation_object": 1, "not_kind_llm": 1}
    assert m["kept_by_source"] == {"base_rate": 1, "dynamic": 1} and m["llm"] == ["claude-sonnet-5-5"] and m["prompt"] == ["explain_v2"]
    kept = [json.loads(x) for x in (out / "explanations.jsonl").read_text().splitlines()]
    assert [x["claim_id"] for x in kept] == sorted(["a20", LIVE])
    assert meta["outputs"]["explanations.jsonl"] == bundle.sha256(out / "explanations.jsonl")
    assert f"explanations:{bundle.sha256(with_explanations['path'])[:12]}" in meta["data_version"]


def test_cached_llm_explanation_is_served_when_its_probability_is_shown(with_explanations):
    c = TestClient(main.app)
    assert _item(c, "a20")["explanation"] == {"status": "available", "kind": "llm", "href": "/v1/claims/a20/explanation"}
    body = _ok(c, "get", "/v1/claims/{claim_id}/explanation", "/v1/claims/a20/explanation")
    assert body["status"] == "available" and body["reason"] is None
    assert body["explanation"] == with_explanations["lines"][0]["explanation"]
    assert body["explanation"]["probability"] == with_explanations["a20"]["probability"]


def test_stale_llm_explanation_falls_back_to_the_template(with_explanations):
    """The live claim's cached explanation was written for an older as_of: the template of the probability shown now is served."""
    c = TestClient(main.app)
    assert _item(c, LIVE)["explanation"]["kind"] == "template"
    e = _ok(c, "get", "/v1/claims/{claim_id}/explanation", f"/v1/claims/{LIVE}/explanation")["explanation"]
    assert e == with_explanations["live"] and e["kind"] == "template"


def test_cached_explanation_needs_the_same_probability(with_explanations):
    e = with_explanations["lines"][0]["explanation"]
    r = {"proposition_id": "a20"}
    shown = dict(e["probability"])
    assert main._cached_explanation(r, shown) == e
    assert main._cached_explanation(r, {**shown, "p_fulfilled": shown["p_fulfilled"] + 0.00004}) == e     # equal to 4 decimals
    assert main._cached_explanation(r, {**shown, "p_fulfilled": shown["p_fulfilled"] + 0.0002}) is None
    assert main._cached_explanation(r, {**shown, "source": "dynamic"}) is None
    assert main._cached_explanation(r, None) is None


def test_bundle_without_explanations_writes_an_empty_file(built14):
    assert built14["meta"]["explanations"] is None and (built14["out"] / "explanations.jsonl").read_text() == ""


def test_explanations_input_errors_stop_the_build(built14, with_explanations):
    path, tmp = with_explanations["path"], built14["tmp"]
    with pytest.raises(bundle.BundleError, match="published sha256"):
        _rebuild(built14, tmp / "b1", explanations=path, explanations_sha256="0" * 64)
    twice = tmp / "twice.jsonl"
    twice.write_text(path.read_text().splitlines()[0] + "\n" + path.read_text().splitlines()[0] + "\n")
    with pytest.raises(bundle.BundleError, match="twice"):
        _rebuild(built14, tmp / "b2", explanations=twice)
    broken = tmp / "broken.jsonl"
    broken.write_text("{not json\n")
    with pytest.raises(bundle.BundleError, match="not JSON"):
        _rebuild(built14, tmp / "b3", explanations=broken)


def test_cli_needs_the_explanations_sha256(tmp_path):
    with pytest.raises(SystemExit):
        bundle.main(["--labels", "l", "--processed", "p", "--records", "r", "--explanations", str(tmp_path / "e.jsonl")])


# ---- M4-03's selection-corrected estimates in the ladder (M4-05.4 follow-up) ----------------------------------------------

M403_SUMMARY = {"family": "revenue", "rows_N": "11564", "companies": "221", "scored_n": "7222", "coverage": "0.6245", "naive": "0.8724729991692052",
                "naive_low": "0.8645814664216965", "naive_high": "0.8799684978502919", "ladder": "0.8696695078695121",
                "manski_low": "0.5448806641300588", "manski_high": "0.9203562781044621", "monotone_low": "0.5448806641300588",
                "monotone_high": "0.8724729991692052", "checkable_rows": "7321", "gamma_to_half": "inf", "ipw_logistic": "0.8708771122360464",
                "ipw_logistic_low": "0.8510730093454065", "ipw_logistic_high": "0.8888377033996986"}
M403_META = {"label_run": "labels_20261124_r1", "code_commit": "c746a5619b753e044a2c6f7655cb222c38164cb3",
             "assumptions": {"naive": "none; describes scored claims only", "ladder": "within a tier ...", "ipw": "checkable claims only: MAR",
                             "worst case": "none: claims without a verdict all false / all true", "monotone": "no more often"}}


def _m403(directory: Path, rows=(M403_SUMMARY,)) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    cols = list(M403_SUMMARY)
    (directory / "summary.csv").write_text(",".join(cols) + "\n" + "".join(",".join(r.get(c, "") for c in cols) + "\n" for r in rows))
    (directory / "diagnostics.json").write_text(json.dumps({"meta": M403_META, "overlap": {}}))
    return directory


def test_ladder_serves_m403_estimates(built14, monkeypatch):
    sel = _m403(built14["tmp"] / "m403")
    out = built14["tmp"] / "bundle_m403"
    meta = _rebuild(built14, out, selection_dir=sel)
    assert meta["ladder"]["selection"] == {"label_run": "labels_20261124_r1", "code_commit": M403_META["code_commit"],
                                           "input": {f: bundle.sha256(sel / f) for f in ("summary.csv", "diagnostics.json")},
                                           "families": ["revenue"]}
    monkeypatch.setenv("BUNDLE_DIR", str(out))
    c = TestClient(main.app)
    m = {e["method"]: e for e in _ok(c, "get", "/v1/ladder", "/v1/ladder?metric=revenue")["selection"]}
    assert [m[k]["status"]["status"] for k in ("naive", "ladder_extrapolated", "ipw", "bounds_worst_case", "bounds_monotone")] == ["available"] * 5
    assert (m["naive"]["value"], m["naive"]["low"], m["naive"]["high"], m["naive"]["n"]) == (0.8725, 0.8646, 0.88, 7222)
    assert (m["ladder_extrapolated"]["value"], m["ladder_extrapolated"]["low"], m["ladder_extrapolated"]["n"]) == (0.8697, None, 11564)
    assert (m["ipw"]["value"], m["ipw"]["low"], m["ipw"]["high"], m["ipw"]["n"]) == (0.8709, 0.8511, 0.8888, 7321)
    assert (m["bounds_worst_case"]["value"], m["bounds_worst_case"]["low"], m["bounds_worst_case"]["high"]) == (None, 0.5449, 0.9204)
    assert (m["bounds_monotone"]["low"], m["bounds_monotone"]["high"], m["bounds_monotone"]["n"]) == (0.5449, 0.8725, 11564)
    assert m["ipw"]["assumption"] == "checkable claims only: MAR" and "labels_20261124_r1" in m["ipw"]["status"]["producer"]
    gm = {e["method"]: e for e in _ok(c, "get", "/v1/ladder", "/v1/ladder?metric=gross_margin")["selection"]}
    assert gm["ipw"]["status"]["status"] == "unavailable" and "estimates no rate for this family" in gm["ipw"]["status"]["reason"]


def test_ladder_without_m403_files_keeps_the_unavailable_rows(built14):
    assert built14["meta"]["ladder"]["selection"].startswith("M4-03's files absent")
    lad = json.loads((built14["out"] / "ladder.json").read_text())
    assert lad["selection"] is None
    assert {e["method"]: e["status"]["status"] for e in lad["families"]["revenue"]["selection"]}["ipw"] == "unavailable"


def test_selection_rows_skip_non_finite_and_empty_cells():
    rows = tables.selection_rows({**M403_SUMMARY, "ipw_logistic": "", "ipw_logistic_low": "nan", "ipw_logistic_high": "inf"}, M403_META)
    ipw = {e["method"]: e for e in rows}["ipw"]
    assert ipw["status"]["status"] == "unavailable" and ipw["n"] is None and ipw["value"] is None


def test_read_selection_needs_both_files(tmp_path):
    assert tables.read_selection(None) is None and tables.read_selection(tmp_path) is None
    (tmp_path / "summary.csv").write_text("family\nrevenue\n")
    assert tables.read_selection(tmp_path) is None                      # diagnostics.json missing


def test_cli_no_selection_builds_without_m403(built14, monkeypatch, tmp_path):
    monkeypatch.setattr(tables, "SELECTION_DIR", _m403(tmp_path / "repo_m403"))
    i = built14["inputs"]
    args = ["--labels", str(i["labels"]), "--processed", str(i["processed"]), "--records", *map(str, i["records"]),
            "--label-manifest", str(i["label_manifest"])]
    assert bundle.main(args + ["--out", str(tmp_path / "with")]) == 0
    assert bundle.main(args + ["--out", str(tmp_path / "without"), "--no-selection"]) == 0
    assert json.loads((tmp_path / "with" / "ladder.json").read_text())["selection"]["families"] == ["revenue"]
    assert json.loads((tmp_path / "without" / "ladder.json").read_text())["selection"] is None
