"""M2-04 annotation tools (src/extract/annotate): sampling, sheets, import checks, references, agreement, scoring, conversion to
schema v0. Offline. Labels here are synthetic and annotators are the anonymous codes A / B / ADJ (M2-04.9)."""
import copy
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import pytest

from src.extract import schema
from src.extract.annotate import __main__ as cli
from src.extract.annotate import data, report, sample, sheets
from src.extract.annotate.fields import LABEL_NAMES, tier, to_proposition
from src.extract.annotate.readings import build_readings, first_labels

REPO = Path(__file__).resolve().parents[2]
SIZES = {"prompt_example": 3, "development_audit": 3, "final_audit": 4, "guideline_example": 1}


def manifest_for(rows, strata, run_name="proc_test", double_final=2):
    body = sample.select(rows, strata, sizes=SIZES, double_final=double_final)
    return {"manifest_id": "m_test", "seed": sample.SEED, "inputs": {"processed_run": run_name}, **body}


@pytest.fixture
def setup(ann_cache, ann_rows, tmp_path):
    seed = data.read_jsonl(ann_cache / "annotations" / "seed_v0" / "seed_candidates.jsonl")
    strata = json.loads((ann_cache / "qc" / "seed_strata.json").read_text())
    m = manifest_for(seed, strata)
    mp = tmp_path / "manifest.json"
    mp.write_text(json.dumps(m))
    items = data.items(m, cache=ann_cache.parent)
    return m, mp, items, ann_cache


# ---------------------------------------------------------------- sampling

def test_allocate_largest_remainder():
    assert sample.allocate(10, {"a": 5, "b": 3, "c": 2}) == {"a": 5, "b": 3, "c": 2}
    assert sum(sample.allocate(7, {"a": 1, "b": 1, "c": 1}).values()) == 7


def test_select_is_deterministic_disjoint_and_excludes_heldout(ann_cache):
    seed = data.read_jsonl(ann_cache / "annotations" / "seed_v0" / "seed_candidates.jsonl")
    late = copy.deepcopy(seed[0])
    late.update(sent_id="f" * 20, accession="9999999999-25-000001", t0_date="2025-03-01")  # synthetic held-out row
    strata = json.loads((ann_cache / "qc" / "seed_strata.json").read_text())
    a = sample.select(seed + [late], strata, sizes=SIZES, double_final=2)
    b = sample.select(list(reversed(seed + [late])), strata, sizes=SIZES, double_final=2)
    assert a == b
    assert a["pool"]["excluded_heldout_rows"] == 1
    assert all(i["t0_date"] < "2025-01-01" for i in a["items"])
    roles = defaultdict(set)
    for i in a["items"]:
        roles[i["accession"]].add(i["role"])
    assert all(len(r) == 1 for r in roles.values())
    assert len({i["accession"] for i in a["items"]}) == len(a["items"])  # one sentence per filing
    by_role = defaultdict(list)
    for i in a["items"]:
        by_role[i["role"]].append(i)
    assert {k: len(v) for k, v in by_role.items()} == SIZES
    assert all(i["readings"] == ["A", "B"] for i in by_role["prompt_example"])
    assert sum(i["readings"] == ["A", "B"] for i in by_role["final_audit"]) == 2
    assert all(i["readings"] == [] for i in by_role["guideline_example"])
    assert all(i["weight"] > 0 for i in a["items"])


def test_repo_manifest_is_frozen_and_valid():
    """The committed manifest: roles, sizes, disjointness and the held-out rule (the seed file itself is not in git)."""
    m = data.load_manifest()
    items = m["items"]
    count = defaultdict(int)
    for i in items:
        count[i["role"]] += 1
    assert dict(count) == sample.SIZES
    assert len({i["accession"] for i in items}) == len(items)
    assert max(i["t0_date"] for i in items) < sample.HELDOUT_START
    assert m["readings_per_annotator"] == {"A": 125, "B": 125}
    assert m["inputs"]["seed_file_sha256"] == "00540d937631ffe8bf04ed353f17b99e1ad4fa7b2eee0eeeb26de2fe84c77e20"
    assert m["pool"] == {"rule": "t0_date < 2025-01-01", "rows": 434, "accessions": 366, "excluded_heldout_rows": 66}


def test_repo_manifest_reproduces_when_seed_is_present():
    """Data-level: rebuilds the manifest from the local seed copy; skips when the copy is absent."""
    m = data.load_manifest()
    run = data.run_dir(m)
    if not (run / "annotations" / "seed_v0" / "seed_candidates.jsonl").exists():
        pytest.skip(f"no local copy of {run.name} seed file")
    new = sample.build(run / "annotations" / "seed_v0" / "seed_candidates.jsonl", run / "qc" / "seed_strata.json", m["inputs"]["processed_run"])
    assert json.dumps(new, indent=1, sort_keys=True) + "\n" == data.MANIFEST.read_text()


def test_fixture_rows_are_outside_every_role():
    m = data.load_manifest()
    used = {i["sent_id"] for i in m["items"]}
    fixture = [json.loads(line) for line in (Path(__file__).parent / "fixtures" / "annotate_seed_rows.jsonl").read_text().splitlines()]
    assert not used & {r["sent_id"] for r in fixture}
    assert all(r["t0_date"] < "2025-01-01" for r in fixture)


# ---------------------------------------------------------------- sheets

def test_export_hides_rule_features_and_has_dropdowns(setup, tmp_path):
    from openpyxl import load_workbook

    m, mp, items, _ = setup
    rows = sheets.order_for(items, "A", m["seed"])
    assert rows == sheets.order_for(items, "A", m["seed"])
    x = tmp_path / "a.xlsx"
    sheets.write_xlsx(x, rows, "A", "set", "0" * 64)
    ws = load_workbook(x)["labels"]
    header = [c.value for c in ws[1]]
    assert header == sheets.HEADER
    assert not {"sampling", "pre_tier", "role", "weight", "stratum", "direction_cue", "fls_cues"} & set(header)
    assert ws.max_row - 1 == len(rows) == sum("A" in i["readings"] for i in items.values())
    assert len(ws.data_validations.dataValidation) == sum(1 for _, v, _ in __import__("src.extract.annotate.fields", fromlist=["x"]).LABEL_COLUMNS if v)
    text = json.dumps([[c.value for c in r] for r in ws.iter_rows()])
    assert "final_audit" not in text and "prompt_example" not in text


def fill(rows, labels_for):
    """Synthetic filled sheet rows: labels_for(item) -> list of proposition dicts."""
    out, n = [], 1
    for it in rows:
        for p in labels_for(it):
            n += 1
            out.append({**{c: None for c in LABEL_NAMES}, "item_id": it["sent_id"], "_row": n, **{k: (None if v is None else str(v)) for k, v in p.items()}})
    return out


def yes_revenue(it, **over):
    p = {"prop_n": 1, "is_forward_looking": "yes", "metric_text": "revenue", "metric_family": "revenue", "basis": "GAAP",
         "direction": "increase", "target_period": "FY2020", "target_period_kind": "explicit", "comparison": "yoy",
         "base_period": "FY2019", "magnitude_op": "between", "low": "5", "high": "6", "unit": "pct", "magnitude_source": "stated",
         "conditionality": "unconditional", "span_text": it["text"][:20], "confidence": "sure"}
    p.update(over)
    return p


def no_label(it):
    return {"prop_n": 1, "is_forward_looking": "no", "confidence": "sure"}


def test_round_trip_through_csv_to_schema_v0(setup, tmp_path):
    m, mp, items, _ = setup
    rows = sheets.order_for(items, "A", m["seed"])
    path = tmp_path / "a.csv"
    sheets.write_csv(path, rows)
    filled = fill(rows, lambda it: [yes_revenue(it)] if it["sent_id"] < "08" else [no_label(it)])
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=sheets.HEADER)
        w.writeheader()
        for r in filled:
            w.writerow({k: r.get(k) for k in sheets.HEADER if k in r or k in ("item_id",)} | {"sentence": items[r["item_id"]]["text"]})
    back = sheets.read_rows(path)
    readings, errs = build_readings(back, items, "A", {s for s, i in items.items() if "A" in i["readings"]})
    assert errs == []
    for s, props in readings.items():
        for p in props:
            rec = to_proposition(items[s], p, "export_test", "A")
            assert schema.errors(rec) == [], (s, schema.errors(rec))
            if p["is_forward_looking"] == "yes":
                assert rec["magnitude"]["value"] == 5.5 and rec["resolvability_tier"] == 3
                assert rec["raw_span"] == items[s]["text"][rec["source"]["char_start"] - items[s]["char_start"]:][: len(rec["raw_span"])]
            else:
                assert rec["unscorable_reason"] == "not_forward_looking" and rec["resolvability_tier"] == 0


def test_xlsx_read_back(setup, tmp_path):
    m, mp, items, _ = setup
    rows = sheets.order_for(items, "B", m["seed"])
    x = tmp_path / "b.xlsx"
    sheets.write_xlsx(x, rows, "B", "set", "0" * 64)
    back = sheets.read_rows(x)
    assert [r["item_id"] for r in back] == [r["sent_id"] for r in rows]
    _, errs = build_readings(back, items, "B")
    assert any("is_forward_looking is required" in e for e in errs)  # blank sheet: nothing labelled yet


@pytest.mark.parametrize("over, expect", [
    ({"metric_family": "eps"}, "metric_family: 'eps' not in"),
    ({"target_period": "2020"}, "is not FY2018"),
    ({"low": "7"}, "low > high"),
    ({"low": None}, "between needs low and high"),
    ({"unit": "usd"}, "needs scale"),
    ({"basis": "non_GAAP"}, "non_GAAP basis needs unscorable_reason"),
    ({"span_text": "not in the sentence at all"}, "not an exact substring"),
    ({"confidence": "unsure"}, "notes: required"),
    ({"comparison": None}, "needs ['comparison']"),
    ({"magnitude_source": "none"}, "magnitude_source is none/empty but"),
])
def test_import_rejects(setup, over, expect):
    m, mp, items, _ = setup
    it = next(i for i in items.values() if "A" in i["readings"])
    rows = fill([it], lambda it: [yes_revenue(it, **over)])
    _, errs = build_readings(rows, {it["sent_id"]: it}, "A")
    assert any(expect in e for e in errs), errs


def test_import_structure_errors(setup):
    m, mp, items, _ = setup
    mine = [i for i in items.values() if "A" in i["readings"]]
    it = mine[0]
    # not forward-looking with labels filled
    _, errs = build_readings(fill([it], lambda it: [{**no_label(it), "metric_family": "revenue"}]), items, "A")
    assert any("leave ['metric_family'] empty" in e for e in errs)
    # prop_n gap
    _, errs = build_readings(fill([it], lambda it: [yes_revenue(it), yes_revenue(it, prop_n=3, is_forward_looking=None)]), items, "A")
    assert any("prop_n must be 1..2" in e for e in errs)
    # missing assigned items and foreign items
    _, errs = build_readings(fill([it], lambda it: [no_label(it)]), items, "A", {i["sent_id"] for i in mine})
    assert any("assigned item(s) have no row" in e for e in errs) or len(mine) == 1
    other = next((i for i in items.values() if i["readings"] == ["B"]), None)
    if other:
        _, errs = build_readings(fill([other], lambda it: [no_label(it)]), items, "A")
        assert any("not assigned to annotator A" in e for e in errs)


def test_second_proposition_and_scale(setup):
    m, mp, items, _ = setup
    it = next(i for i in items.values() if "A" in i["readings"])
    props = [yes_revenue(it, magnitude_op="=", low=None, high=None, value="10.2", unit="usd", scale="billion", comparison="level",
                         base_period=None, direction="none"),
             yes_revenue(it, prop_n=2, is_forward_looking=None, metric_family="other", basis="non_GAAP", unscorable_reason="out_of_scope_metric",
                         magnitude_op="=", low=None, high=None, value="1.50", unit="usd", scale="units", comparison="level", base_period=None,
                         direction="none")]
    readings, errs = build_readings(fill([it], lambda it: props), items, "A")
    assert errs == []
    p1, p2 = readings[it["sent_id"]]
    assert p1["value"] == pytest.approx(10.2e9) and p2["value"] == 1.5 and p2["is_forward_looking"] == "yes"
    assert first_labels(readings[it["sent_id"]])["n_propositions"] == "2"
    recs = [to_proposition(it, p, "x", "A") for p in (p1, p2)]
    assert [r["proposition_id"].split("#")[1] for r in recs] == ["1", "2"] and all(schema.errors(r) == [] for r in recs)


def test_tier_rules():
    assert tier({"is_forward_looking": "no"}) == 0
    base = {"is_forward_looking": "yes", "direction": "increase", "magnitude_source": "stated", "target_period_kind": "explicit", "target_period": "FY2020"}
    assert tier(base) == 3
    assert tier({**base, "magnitude_source": "none"}) == 2
    assert tier({**base, "target_period_kind": "vague", "target_period": None}) == 1
    assert tier({**base, "direction": "none", "comparison": "level"}) == 3
    assert tier({**base, "direction": "none", "comparison": "unspecified"}) == 0


# ---------------------------------------------------------------- agreement, references, scoring

def test_kappa_values():
    assert report.kappa(["a", "b", "a", "b"], ["a", "b", "a", "b"]) == 1
    assert report.kappa(["a", "a"], ["a", "a"]) is None  # one category only: undefined
    k = report.kappa(["a", "a", "b", "b"], ["a", "b", "b", "b"])
    assert k == pytest.approx((0.75 - 0.5) / 0.5)


def test_references_agreement_and_adjudication(setup):
    m, mp, items, _ = setup
    both = [i for i in items.values() if i["readings"] == ["A", "B"]]
    a = {i["sent_id"]: [yes_revenue(i)] for i in both}
    b = copy.deepcopy(a)
    flip = both[0]["sent_id"]
    b[flip][0]["direction"] = "decrease"
    for d in (a, b):
        for s in d:
            d[s] = [dict(p, prop_n=int(p["prop_n"])) for p in d[s]]
    refs, pending = report.references({"A": a, "B": b}, items)
    assert pending == [flip] and flip not in refs
    ag = report.agreement({"A": a, "B": b}, items, samples=50)
    assert ag["n_items"] == len(both)
    assert ag["fields"]["direction"]["agreement"] == pytest.approx((len(both) - 1) / len(both))
    assert ag["fields"]["is_forward_looking"]["kappa"] is None  # everyone said yes
    refs, pending = report.references({"A": a, "B": b, "ADJ": {flip: a[flip]}}, items)
    assert pending == [] and refs[flip]["from"] == "adjudicated"


def test_score_weighted_with_interval(setup):
    m, mp, items, _ = setup
    keep = [i for i in items.values() if i["role"] in ("final_audit", "development_audit")]
    refs = {i["sent_id"]: {"propositions": [dict(yes_revenue(i), prop_n=1)], "from": "single A"} for i in keep}
    preds = {}
    for n, i in enumerate(keep):
        p = dict(yes_revenue(i), prop_n=1, low=5.0, high=6.0)
        p["value"] = 5.5
        if n == 0:
            p["direction"] = "flat"
        preds[i["sent_id"]] = [to_proposition(i, p, "llm_test", "model")]
    out = report.score(preds, refs, items, ("final_audit",), samples=100)
    fa = [i for i in keep if i["role"] == "final_audit"]
    assert out["n_items"] == len(fa)
    assert out["fields"]["is_forward_looking"]["accuracy_unweighted"] == 1
    d = out["fields"]["direction"]
    wrong = keep[0]["role"] == "final_audit"
    assert d["accuracy_unweighted"] == pytest.approx(1 - wrong / len(fa))
    assert d["ci95_weighted"][0] <= d["accuracy_weighted"] <= d["ci95_weighted"][1]


# ---------------------------------------------------------------- CLI end to end

def test_cli_export_import_compare_report(setup, tmp_path, monkeypatch, capsys):
    m, mp, items, cache = setup
    monkeypatch.setattr(data, "CACHE", cache.parent)
    work = tmp_path / "work"
    assert cli.main(["--manifest", str(mp), "--work", str(work), "export"]) == 0
    sheet_dir = next(work.glob("m_test_sheets_*"))
    for ann in ("A", "B"):
        rows = sheets.order_for(items, ann, m["seed"])
        filled = fill(rows, lambda it: [yes_revenue(it, direction="increase" if ann == "A" or it["role"] != "prompt_example" else "flat")])
        f = sheet_dir / f"filled_{ann}.csv"
        with open(f, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=sheets.HEADER, extrasaction="ignore")
            w.writeheader()
            w.writerows(filled)
        assert cli.main(["--manifest", str(mp), "--work", str(work), "import", "--annotator", ann, "--file", str(f)]) == 0
    assert cli.main(["--manifest", str(mp), "--work", str(work), "compare"]) == 0
    adj = next(work.glob("adjudication_*.xlsx"))
    back = sheets.read_rows(adj)
    assert {r["item_id"] for r in back} == {i["sent_id"] for i in items.values() if i["role"] == "prompt_example"}
    assert all(r["compare_note"].startswith("prefilled with A; differs: direction") for r in back)
    out = tmp_path / "report.md"
    assert cli.main(["--manifest", str(mp), "--work", str(work), "report", "--out", str(out)]) == 0
    md = out.read_text()
    assert "| direction |" in md and "awaiting adjudication: 3" in md and "0 invalid" in md
    refs = next(work.glob("m_test_refs_*.jsonl"))
    assert all(schema.errors(json.loads(line)) == [] for line in refs.read_text().splitlines())
    bad = sheet_dir / "bad.csv"
    bad.write_text(",".join(sheets.HEADER) + "\n" + ",".join([next(iter(items))] + [""] * (len(sheets.HEADER) - 1)) + "\n")
    assert cli.main(["--manifest", str(mp), "--work", str(work), "import", "--annotator", "A", "--file", str(bad)]) == 1


def test_cli_sample_refuses_a_different_manifest(setup, tmp_path, monkeypatch):
    m, mp, items, cache = setup
    monkeypatch.setattr(data, "CACHE", cache.parent)
    out = tmp_path / "frozen.json"
    out.write_text("{}")
    assert cli.main(["sample", "--processed-run", cache.name, "--out", str(out)]) == 2
    assert out.read_text() == "{}"
    assert hashlib.sha256(data.MANIFEST.read_bytes()).hexdigest()  # the repo manifest is untouched by tests


def test_cli_pilot_sheet_then_audit_sheet(setup, tmp_path, monkeypatch):
    """The pilot exports only prompt_example rows; importing it and later the rest accumulates the readings."""
    m, mp, items, cache = setup
    monkeypatch.setattr(data, "CACHE", cache.parent)
    work = tmp_path / "work"
    args = ["--manifest", str(mp), "--work", str(work)]
    assert cli.main(args + ["export", "--annotators", "A", "--roles", "prompt_example"]) == 0
    d = next(work.glob("m_test_sheets_*_prompt_example"))
    rows = sheets.read_rows(d / "annotator_A.xlsx")
    assert {items[r["item_id"]]["role"] for r in rows} == {"prompt_example"}
    pilot = [i for i in sheets.order_for(items, "A", m["seed"]) if i["role"] == "prompt_example"]
    rest = [i for i in sheets.order_for(items, "A", m["seed"]) if i["role"] != "prompt_example"]
    for name, part, roles in (("pilot", pilot, ["prompt_example"]), ("rest", rest, ["development_audit", "final_audit"])):
        f = d / f"{name}.csv"
        with open(f, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=sheets.HEADER, extrasaction="ignore")
            w.writeheader()
            w.writerows(fill(part, lambda it: [no_label(it)]))
        assert cli.main(args + ["import", "--annotator", "A", "--file", str(f), "--roles", *roles]) == 0
    got = {r["sent_id"] for r in data.read_jsonl(work / "readings" / "A.jsonl")}
    assert got == {i["sent_id"] for i in pilot + rest}
