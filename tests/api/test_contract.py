"""Contract test of src/api against docs/api/openapi.yaml (M3-05.5, ADR-0021): the app's /v1 routes equal the file's paths, every
component schema is a valid JSON Schema, and every /v1 response the requests below produce validates against the schema the file gives
for that path, method and status. Offline, on the synthetic fixture of conftest.py."""
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator

from conftest import CIK_A, CIK_C
import src.api.main as main

CONTRACT = yaml.safe_load((Path(__file__).resolve().parents[2] / "docs" / "api" / "openapi.yaml").read_text())

# (method, path template, concrete path, request body); each one is sent and its response checked against the contract
REQUESTS = [
    ("get", "/v1/health", "/v1/health", None),
    ("get", "/v1/ready", "/v1/ready", None),
    ("get", "/v1/version", "/v1/version", None),
    ("get", "/v1/companies", "/v1/companies", None),
    ("get", "/v1/companies/{cik}/claims", f"/v1/companies/{CIK_A}/claims", None),
    ("get", "/v1/companies/{cik}/claims", f"/v1/companies/{CIK_A}/claims?metric=revenue&horizon=quarter&scored=true&limit=5&offset=2", None),
    ("get", "/v1/companies/{cik}/claims", f"/v1/companies/{CIK_C}/claims", None),
    ("get", "/v1/companies/{cik}/claims", f"/v1/companies/{CIK_A}/claims?offset=999", None),
    ("get", "/v1/companies/{cik}/claims", f"/v1/companies/{CIK_A}/claims?metric=eps", None),
    ("get", "/v1/companies/{cik}/claims", "/v1/companies/9999999999/claims", None),
    ("get", "/v1/companies/{cik}/ledger", f"/v1/companies/{CIK_A}/ledger", None),
    ("get", "/v1/companies/{cik}/ledger", f"/v1/companies/{CIK_C}/ledger", None),
    ("get", "/v1/companies/{cik}/ledger", "/v1/companies/9999999999/ledger", None),
    *[("get", "/v1/claims/{claim_id}", f"/v1/claims/{pid}", None) for pid in ("a00", "a05", "a_open", "a_unscorable", "a_heldout", "nope")],
    *[("post", "/v1/predict", "/v1/predict", {"claim_id": pid}) for pid in ("a_open", "a20", "a00", "a_heldout", "a_unscorable", "nope")],
    ("post", "/v1/predict", "/v1/predict", {}),
    # contract 1.4.0 (M4-05, ADR-0048), sample mode: no bundle, so the tables answer unavailable; tests/api/test_contract_1_4.py covers
    # the same routes on a serving bundle
    ("get", "/v1/claims", "/v1/claims", None),
    ("get", "/v1/claims", f"/v1/claims?q=aa&cik={CIK_A}&metric=revenue&horizon=quarter&state=resolved&status=fulfilled&status=not_fulfilled"
     "&source=xbrl&issued_from=2019-01-01&issued_to=2024-12-31&sort=t0_asc&limit=3&offset=1", None),
    ("get", "/v1/claims", "/v1/claims?state=open", None),
    ("get", "/v1/claims", "/v1/claims?status=bogus", None),
    ("get", "/v1/companies/{cik}/peers", f"/v1/companies/{CIK_A}/peers", None),
    ("get", "/v1/companies/{cik}/peers", "/v1/companies/9999999999/peers", None),
    ("get", "/v1/calibration", "/v1/calibration", None),
    ("get", "/v1/calibration", "/v1/calibration?metric=capex&set=heldout", None),
    ("get", "/v1/ladder", "/v1/ladder?metric=revenue", None),
    *[("get", "/v1/claims/{claim_id}/explanation", f"/v1/claims/{pid}/explanation", None)
      for pid in ("a20", "a_open", "a_heldout", "a_unscorable", "nope")],
    ("post", "/v1/predict", "/v1/predict", {"cik": CIK_A, "metric_family": "revenue", "target_period": "FY2026Q4",
                                            "comparison": "yoy_pct", "guidance": {"op": ">=", "value": 5.0, "unit": "pct"}}),
    ("post", "/v1/predict", "/v1/predict", {"cik": "9999999999", "metric_family": "revenue", "target_period": "FY2026",
                                            "comparison": "level", "guidance": {"op": "between", "low": 1e9, "high": 2e9}}),
    ("post", "/v1/predict", "/v1/predict", {"cik": CIK_A, "metric_family": "eps", "target_period": "FY2026",
                                            "comparison": "level", "guidance": {"op": "="}}),
]


def _validator(schema: dict) -> Draft202012Validator:
    # the schema's $refs point into #/components of the contract, so the contract's components sit at the root
    return Draft202012Validator({**schema, "components": CONTRACT["components"]})


def _response_schema(template: str, method: str, status: int) -> dict:
    responses = CONTRACT["paths"][template][method]["responses"]
    assert str(status) in responses, f"{method.upper()} {template} answered {status}, which the contract does not list"
    resp = responses[str(status)]
    if "$ref" in resp:
        resp = CONTRACT["components"]["responses"][resp["$ref"].rsplit("/", 1)[1]]
    return resp["content"]["application/json"]["schema"]


def test_app_routes_equal_contract_paths():
    app_routes = {(r.path, m.lower()) for r in main.app.routes if r.path.startswith("/v1") for m in getattr(r, "methods", ()) if m != "HEAD"}
    contract = {(p, m) for p, ops in CONTRACT["paths"].items() for m in ops}
    assert app_routes == contract


def test_component_schemas_are_valid_json_schema():
    for schema in CONTRACT["components"]["schemas"].values():
        Draft202012Validator.check_schema(schema)   # raises SchemaError naming the bad keyword


def test_contract_version_matches_the_app():
    assert CONTRACT["info"]["version"] == main.CONTRACT_VERSION


def test_app_serves_the_contract(v1_client):
    served = v1_client.get("/openapi.json").json()
    assert served["info"]["version"] == main.CONTRACT_VERSION and set(served["paths"]) == set(CONTRACT["paths"])


@pytest.mark.parametrize("method,template,path,body", REQUESTS, ids=[f"{m} {p}" for m, _, p, _ in REQUESTS])
def test_response_matches_contract(v1_client, method, template, path, body):
    r = v1_client.post(path, json=body) if method == "post" else v1_client.get(path)
    errors = sorted(_validator(_response_schema(template, method, r.status_code)).iter_errors(r.json()), key=str)
    assert not errors, "\n".join(f"{list(e.absolute_path)}: {e.message}" for e in errors[:5])


def test_every_contract_path_is_exercised():
    assert {t for _, t, _, _ in REQUESTS} == set(CONTRACT["paths"])


# Fields the page (src/frontend/index.html) reads that emilyyyliuu listed in the ADR-0021 review (2026-11-09). A change to an
# x-frontend field is a breaking change (header of openapi.yaml), so they must stay marked.
FRONTEND_READS = [
    ("Claim", "ticker"), ("Claim", "resolver_version"), ("CompanyList", "notice"), ("ClaimList", "note"),
    ("Version", "code_commit"), ("Version", "data_version"), ("Version", "processed_run"),
]


@pytest.mark.parametrize("schema,field", FRONTEND_READS)
def test_fields_the_page_reads_are_marked_x_frontend(schema, field):
    assert CONTRACT["components"]["schemas"][schema]["properties"][field].get("x-frontend") is True


def test_the_error_message_the_page_shows_is_marked_x_frontend():
    assert CONTRACT["components"]["schemas"]["Error"]["properties"]["error"]["properties"]["message"].get("x-frontend") is True


@pytest.mark.parametrize("name,models", [("AnalystProbability", ["consensus", None]), ("CombinedProbability", ["B2", "B2px", "B2p", None])])
def test_the_1_3_0_blocks_have_the_shape_of_dynamic(name, models):
    """M4-11.6 (contract 1.3.0): the analyst and combined probabilities have DynamicProbability's fields, each with its own model names;
    the claim item and the predict response require them. Contracts 1.5.0 (ADR-0051) and 1.6.0 (ADR-0052) add `published` and `events`
    to `dynamic` only."""
    schemas = CONTRACT["components"]["schemas"]
    block, dyn = schemas[name], schemas["DynamicProbability"]
    assert block["required"] == [f for f in dyn["required"] if f not in ("published", "events")]
    assert set(block["properties"]) == set(dyn["properties"]) - {"published", "events"}
    assert block["additionalProperties"] is False and block.get("x-frontend") is True
    assert block["properties"]["model"]["enum"] == models
    assert {k: v for k, v in block["properties"].items() if k != "model"} == {k: v for k, v in dyn["properties"].items()
                                                                              if k not in ("model", "published", "events")}
    field = "analyst_probability" if name == "AnalystProbability" else "combined_probability"
    for parent in ("Claim", "PredictResponse"):
        assert field in schemas[parent]["required"]
        assert schemas[parent]["properties"][field]["$ref"] == f"#/components/schemas/{name}"
