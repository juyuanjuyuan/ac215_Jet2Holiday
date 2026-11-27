"""Checks of the draft contract docs/api/openapi_1.3_draft.yaml (M4-05.1). Temporary: at the freeze (M4-05.2) the draft replaces
openapi.yaml, tests/api/test_contract.py takes over, and this file is deleted.

1. Every component schema is a valid JSON Schema (Draft 2020-12), the check test_contract.py uses.
2. Every $ref in the draft resolves to a component.
3. The draft is additive over openapi.yaml (1.2.0): every path, operation, parameter, response, schema and property of 1.2.0 is in the
   draft unchanged. Allowed differences: `required` lists and `properties` maps may only grow, and the descriptive keys below may
   change. Any other difference is printed and makes the exit code 1, except the ones listed in EXPECTED, which are printed as such.
4. Each example in EXAMPLES validates against its schema in the draft.

Run from the repo root: python3 docs/api/check_draft.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
OLD = yaml.safe_load((ROOT / "docs/api/openapi.yaml").read_text())
NEW = yaml.safe_load((ROOT / "docs/api/openapi_1.3_draft.yaml").read_text())

DESCRIPTIVE = {"description", "summary"}
# differences that are additive for clients but not a plain superset of keys; each is explained in docs/api/contract-1.3-draft.md
EXPECTED = {
    "paths./v1/predict.post.requestBody.content.application/json.schema":
        "the request body widens from PredictRequest to oneOf [PredictRequest, PredictClaimInput]; a 1.2.0 body is still valid",
}


def additive(old, new, where: str, out: list[str]) -> None:
    if where in EXPECTED:
        return
    if isinstance(old, dict) and isinstance(new, dict):
        for k, v in old.items():
            if k not in new:
                out.append(f"{where}.{k}: removed")
            elif k in DESCRIPTIVE and isinstance(v, str):
                continue
            elif k == "required" and isinstance(v, list):
                missing = set(v) - set(new[k])
                if missing:
                    out.append(f"{where}.required: lost {sorted(missing)}")
            else:
                additive(v, new[k], f"{where}.{k}", out)
        return
    if isinstance(old, list) and isinstance(new, list):
        if where.endswith(".parameters"):          # parameters: keyed by (in, name) or $ref
            key = lambda p: p.get("$ref") or (p.get("in"), p.get("name"))
            new_by = {key(p): p for p in new}
            for p in old:
                if key(p) not in new_by:
                    out.append(f"{where}: parameter {key(p)} removed")
                else:
                    additive(p, new_by[key(p)], f"{where}[{key(p)}]", out)
            return
        if old != new:
            out.append(f"{where}: list changed {old!r} -> {new!r}")
        return
    if old != new:
        out.append(f"{where}: {old!r} -> {new!r}")


def refs(node, out: list[str]) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "$ref":
                out.append(v)
            else:
                refs(v, out)
    elif isinstance(node, list):
        for v in node:
            refs(v, out)


def validator(schema_name: str) -> Draft202012Validator:
    return Draft202012Validator({"$ref": f"#/components/schemas/{schema_name}", "components": NEW["components"]})


NOTICE = "Not investment advice. A miss is not an accusation of bad faith."
WILSON = {"low": 0.71, "high": 0.83, "level": 0.95, "method": "wilson"}
EXAMPLES = {
    "DynamicProbability": [
        {"status": "available", "display": "reported_only", "p_fulfilled": 0.81, "horizon": "30", "as_of": "2026-11-16",
         "expected_release": "2026-12-18", "model": "B2p", "model_version": "m4-11-b2:example",
         "previous": {"as_of": "2026-11-09", "horizon": "90", "p_fulfilled": 0.77},
         "changes": [{"kind": "guidance_reaffirmed", "source_id": "abc#1", "filing_url": None}],
         "history": [{"as_of": "2026-09-01", "horizon": "t0", "p_fulfilled": 0.74}], "label_run_id": "labels_x", "reason": None},
        {"status": "not_available", "display": None, "p_fulfilled": None, "horizon": None, "as_of": None, "expected_release": None,
         "model": None, "model_version": None, "previous": None, "changes": [], "history": [], "label_run_id": None,
         "reason": "the M4-11 live table is not in this serving bundle"},
    ],
    "ExplanationResponse": [
        {"data_version": "x", "model_version": "y", "claim_id": "abc#1", "status": "unavailable",
         "reason": "no explanation in this serving bundle (M4-10)", "explanation": None, "notice": NOTICE},
        {"data_version": "x", "model_version": "y", "claim_id": "abc#1", "status": "available", "reason": None, "notice": NOTICE,
         "explanation": {"kind": "template", "text": "...", "notice": NOTICE, "caveats": ["small n"],
                         "probability": {"p_fulfilled": 0.8, "interval": WILSON, "source": "base_rate", "as_of": "2024-02-01"},
                         "threshold": {"op": "between", "value": None, "low": 1.0, "high": 2.0, "unit": "usd"},
                         "drivers": [{"feature": "prior_surprise", "label": "last quarter's surprise", "sign": "raises"}],
                         "track_record": {"company": {"n": 12, "k": 10, "rate": 0.83, "interval": WILSON},
                                          "peer": {"n": 900, "k": 800, "rate": 0.89, "interval": WILSON}},
                         "citations": [{"accession": "0000000000-24-000001", "sent_id": "s12", "text": "...", "filing_url": None}],
                         "versions": {"predictor": "m3-04-v0:x", "llm": None}}},
    ],
    "Calibration": [
        {"data_version": "x", "model_version": "y", "metric_family": "revenue", "set": "heldout", "note": "...", "notice": NOTICE,
         "numeric": {"table": {"status": "unavailable", "reason": "M4-02 has not run", "producer": "M4-02", "computed_at": None},
                     "rows": []},
         "probability": {"table": {"status": "available", "reason": None, "producer": "M4-01.4", "computed_at": "2026-11-23"},
                         "rows": [{"source": "base_rate", "horizon": "t0", "n": 2501, "brier": 0.163, "brier_minus_base_rate": None,
                                   "ece": 0.022, "bins": [{"low": 0.8, "high": 0.9, "n": 400, "mean_p": 0.86, "observed": 0.88}]}]}},
    ],
    "Ladder": [
        {"data_version": "x", "model_version": "y", "metric_family": "revenue", "predicate": "direction_v1", "set": "development",
         "note": "...", "notice": NOTICE, "by_source": [],
         "tiers": {"table": {"status": "available", "reason": None, "producer": "label store dir_verdict", "computed_at": None},
                   "rows": [{"tier": 3, "n_claims": 7000, "fulfilled": {"n": 6213, "k": 5617, "rate": 0.904, "interval": WILSON}}]},
         "not_falsifiable": {"table": {"status": "unavailable", "reason": "M4-03", "producer": "M4-03", "computed_at": None},
                             "share": {"n": 0, "k": 0, "rate": None, "interval": None}, "definition": "..."},
         "selection": [{"method": "ipw", "label": "IPW", "value": None, "low": None, "high": None, "n": None,
                        "assumption": "missing at random given X", "status": {"status": "unavailable", "reason": "M4-03",
                                                                              "producer": "M4-03", "computed_at": None}}]},
    ],
    "PredictClaimInput": [
        {"cik": "0000320193", "metric_family": "revenue", "target_period": "FY2026Q4", "comparison": "level",
         "guidance": {"op": "between", "low": 1.3e11, "high": 1.4e11, "unit": "usd"}},
    ],
    "Evidence": [
        {"kind": "web_page", "accession": None, "sent_id": None, "quote": "...", "url": "https://example.com/x", "filing_url": None,
         "retrieved_at": "2026-11-18T10:00:00Z", "content_hash": "sha256:..."},
    ],
}
# examples that must NOT validate (the schema is strict where it should be)
INVALID = {
    "PredictClaimInput": [{"cik": "320193", "metric_family": "revenue", "target_period": "FY2026Q4", "comparison": "level",
                           "guidance": {"op": "between"}}],
    "DynamicProbability": [{**EXAMPLES["DynamicProbability"][1], "price_move": 0.1}],   # no licensed or unknown field (ADR-0041)
}


def main() -> int:
    problems: list[str] = []
    for name, schema in NEW["components"]["schemas"].items():
        try:
            Draft202012Validator.check_schema(schema)
        except Exception as e:   # noqa: BLE001
            problems.append(f"schema {name}: {e}")
    found: list[str] = []
    refs(NEW, found)
    comps = NEW["components"]
    for r in sorted(set(found)):
        _, _, kind, name = r.split("/")
        if name not in comps.get(kind, {}):
            problems.append(f"unresolved $ref {r}")
    diffs: list[str] = []
    additive(OLD["paths"], NEW["paths"], "paths", diffs)
    additive(OLD["components"], NEW["components"], "components", diffs)
    problems += diffs
    n_ok = 0
    for name, items in EXAMPLES.items():
        v = validator(name)
        for i, inst in enumerate(items):
            errs = sorted(v.iter_errors(inst), key=str)
            if errs:
                problems.append(f"example {name}[{i}]: {errs[0].message}")
            else:
                n_ok += 1
    for name, items in INVALID.items():
        v = validator(name)
        for i, inst in enumerate(items):
            if v.is_valid(inst):
                problems.append(f"invalid example {name}[{i}] validates")
    added_paths = sorted(set(NEW["paths"]) - set(OLD["paths"]))
    added_schemas = sorted(set(NEW["components"]["schemas"]) - set(OLD["components"]["schemas"]))
    print(f"schemas: {len(NEW['components']['schemas'])} valid-checked; $refs: {len(set(found))} distinct")
    print(f"{OLD['info']['version']} -> draft: paths {len(OLD['paths'])} -> {len(NEW['paths'])} (added {added_paths})")
    print(f"schemas {len(OLD['components']['schemas'])} -> {len(NEW['components']['schemas'])} (added {len(added_schemas)})")
    for k, why in EXPECTED.items():
        print(f"expected difference: {k}: {why}")
    print(f"examples: {n_ok} valid, {sum(map(len, INVALID.values()))} invalid rejected")
    for p in problems:
        print("PROBLEM", p)
    print("ok" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
