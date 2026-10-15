"""Offline tests: original-source parsing, publication refusal and immutable storage."""
import io
import json
from pathlib import Path
import zipfile

import pytest
import yaml

import ingest_macro as im
import rebuild_manifest


def config():
    return yaml.safe_load(im.DEFAULT_CONFIG.read_text())


def test_approved_scope_and_official_requests():
    cfg = config()
    assert len(cfg["indicators"]) == 22
    assert set(cfg["excluded"]) == {"UMCSENT", "DCOILWTICO", "BAA10Y", "VIXCLS", "NFCI"}
    specs = im.source_specs(cfg)
    assert len([s for s in specs if s["kind"] == "treasury"]) == 32
    for spec in specs:
        im.validate_request(spec)
        assert "fred.stlouisfed.org" not in spec["url"]
    assert "macro-" in rebuild_manifest.NON_COMPANY_TYPES


@pytest.mark.parametrize("spec", [
    {"url": "https://fred.stlouisfed.org/series/GDPC1"},
    {"url": "https://api.bls.gov/publicAPI/v1/?api_key=secret"},
    {"url": "https://api.bls.gov/", "json": {"token": "hidden"}},
    {"url": "https://api.bls.gov/", "file": "../a"},
    {"url": "https://api.bls.gov/", "provider": ".."},
    {"url": "http://api.bls.gov/"},
])
def test_unapproved_or_secret_bearing_sources_rejected(spec):
    with pytest.raises(ValueError):
        im.validate_request(spec)


def test_summary_keeps_period_separate_and_rejects_duplicates():
    value = im.summary([("2010-01-01", "2"), ("2011-01-01", "3"), ("2011-02-01", ".")], "2011-01-01")
    assert value["rows_in_window"] == 1
    assert value["first"] == {"period": "2011-01-01", "value": "3"}
    assert "available_at" not in value
    with pytest.raises(ValueError, match="duplicate"):
        im.summary([("2011-01-01", "1"), ("2011-01-01", "2")], "2011-01-01")
    with pytest.raises(ValueError):
        im.summary([("2011-01-01", "NaN")], "2011-01-01")
    assert im.missing_periods([("2011-01-01", "1"), ("2011-03-01", "2")], "2011-01-01", "M") == ["2011-02-01"]
    assert im.missing_periods([("2011-01-01", "1"), ("2011-10-01", "2")], "2011-01-01", "Q") == ["2011-04-01", "2011-07-01"]


def test_bls_missing_series_and_rejected_api_are_failures():
    cfg = config()
    spec = next(s for s in cfg["sources"] if s["kind"] == "bls")
    with pytest.raises(ValueError, match="REQUEST_SUCCEEDED"):
        im.inspect_source(spec, b'{"status":"REQUEST_FAILED"}', cfg)
    with pytest.raises(ValueError, match="omitted"):
        im.inspect_source(spec, b'{"status":"REQUEST_SUCCEEDED","Results":{"series":[]}}', cfg)


def test_dol_uses_national_seasonally_adjusted_initial_claims():
    cfg = config()
    spec = next(s for s in cfg["sources"] if s["kind"] == "claims")
    data = b'''<r539cyNational rundate="10/15/2026"><week><weekEnded>01/01/2011</weekEnded>
    <InitialClaims><NSA>578,904</NSA><SA>413,000</SA></InitialClaims>
    <ContinuedClaims><SA>3,898,000</SA></ContinuedClaims></week></r539cyNational>'''
    points, extra = im.inspect_source(spec, data, cfg)
    assert points["ICSA"] == [("2011-01-01", "413,000")]
    assert extra["rundate"] == "10/15/2026"
    with pytest.raises(ValueError, match="national"):
        im.inspect_source(spec, data.replace(b"r539cyNational", b"State"), cfg)


def test_fed_missing_observations_are_not_imputed():
    cfg = {"indicators": {"DGS2": {"provider": "federalreserve", "dataset": "h15", "code": "two"}},
           "observation_start": "2011-01-01"}
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        z.writestr("H15_data.xml", '''<Root><Series SERIES_NAME="two"><Obs TIME_PERIOD="2011-01-03" OBS_VALUE="0.60" OBS_STATUS="A"/>
        <Obs TIME_PERIOD="2011-01-04" OBS_VALUE="-9999" OBS_STATUS="ND"/></Series></Root>''')
    points, _ = im.inspect_source({"provider": "federalreserve", "dataset": "h15", "kind": "fed"}, stream.getvalue(), cfg)
    assert points["DGS2"] == [("2011-01-03", "0.60")]


def test_g17_does_not_confuse_other_industrial_series():
    spec = {"provider": "federalreserve", "dataset": "g17", "kind": "g17"}
    data = b'"B50001: Total index"\n"B50001" 2011 90.1 90.2\n"B50002" 2011 111 222\n'
    points, _ = im.inspect_source(spec, data, config())
    assert points["INDPRO"] == [("2011-01-01", "90.1"), ("2011-02-01", "90.2")]


def tiny_xlsx(sheets):
    """Tiny inline-string workbook, independent of any user's cached inputs."""
    from xml.sax.saxutils import escape
    stream = io.BytesIO()
    ns = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    with zipfile.ZipFile(stream, "w") as z:
        z.writestr('xl/workbook.xml', f'<workbook xmlns="{ns}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>' + ''.join(
            f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>' for i, name in enumerate(sheets, 1)) + '</sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels', '<Relationships>' + ''.join(
            f'<Relationship Id="rId{i}" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets)+1)) + '</Relationships>')
        for i, rows in enumerate(sheets.values(), 1):
            text = f'<worksheet xmlns="{ns}"><sheetData>'
            for index, row in enumerate(rows, 1):
                text += f'<row r="{index}">' + ''.join(
                    f'<c r="{col}{index}" t="inlineStr"><is><t>{escape(value)}</t></is></c>' for col, value in row.items()) + '</row>'
            z.writestr(f'xl/worksheets/sheet{i}.xml', text + '</sheetData></worksheet>')
    return stream.getvalue()


def test_bea_uses_account_code_and_period_not_fixed_line_number():
    cfg = {"indicators": {"GDPC1": {"provider": "bea", "dataset": "nipa1", "sheet": "T10106-Q", "code": "A191RX"}},
           "observation_start": "2011-01-01"}
    data = tiny_xlsx({"T10106-Q": [{"A": "Data published September 30, 2026"},
        {"D": "2011Q1", "E": "2011Q2"}, {"C": "OTHER", "D": "999"},
        {"C": "A191RX", "D": "15000000", "E": "15100000"}]})
    points, extra = im.inspect_source({"provider": "bea", "dataset": "nipa1", "kind": "bea"}, data, cfg)
    assert points["GDPC1"] == [("2011-01-01", "15000000"), ("2011-04-01", "15100000")]
    assert extra["release_labels"]["GDPC1"] == ["Data published September 30, 2026"]


def test_retail_selects_adjusted_total_not_unadjusted():
    data = tiny_xlsx({"2011": [{"B": "NOT ADJUSTED"},
        {"B": "Retail and food services sales, total", "C": "900"},
        {"B": "ADJUSTED(2)"}, {"B": "Retail and food services sales, total", "C": "1000"}]})
    points, _ = im.inspect_source({"provider": "census", "dataset": "retail", "kind": "retail"}, data, config())
    assert [v for _, v in points["RSAFS"] if v] == ["1000"]


def test_orders_selects_nondefense_ex_aircraft_adjusted_series():
    data = tiny_xlsx({"orders": [{"A": "UNXANO", "B": "2011", "C": "900"},
                                {"A": "ANXANO", "B": "2011", "C": "1000"}]})
    points, _ = im.inspect_source({"provider": "census", "dataset": "orders", "kind": "orders"}, data, config())
    assert [v for _, v in points["NEWORDER"] if v] == ["1000"]


def test_breakeven_exact_arithmetic_intersection_and_no_imputation():
    data, points, evidence = im.t5yie_csv({"nominal": {"2011-01-03": "2.00", "2011-01-04": "2.10"},
                                        "real": {"2011-01-03": "-0.15"}}, "macro_20261015_r1")
    assert points == [("2011-01-03", "2.15")]
    assert evidence["unmatched_dates"] == 1
    assert data.count(b"\n") == 2
    assert b"2011-01-04" not in data
    with pytest.raises(ValueError):
        im.t5yie_csv({"nominal": {}, "real": {}}, "macro_20261015_r1")


def publication_fixture(tmp_path):
    data = b"original source response\n"
    (tmp_path / "data.txt").write_bytes(data)
    m = {"snapshot": "macro_20261015_r1", "failures": [], "coverage": {str(i): {} for i in range(22)},
         "gates": {"all_22_indicators": True, "required_source_failures_zero": True,
                   "all_start_in_2011": True, "all_reach_2026": True},
         "collector_sha256": im.sha(Path(im.__file__).read_bytes()), "config_sha256": "c" * 64,
         "license": "US government; attribution retained", "artifacts": [
             {"local_path": "data.txt", "object_path": "raw/macro/bea/test/macro_20261015_r1/data.txt",
              "sha256": im.sha(data), "bytes": len(data), "kind": "bea", "provider": "bea", "dataset": "test",
              "indicator_ids": ["GDPC1"], "source_url": "https://apps.bea.gov/test"}]}
    (tmp_path / "manifest.json").write_bytes(im.encode(m))
    return m


def test_publication_create_only_and_idempotent(tmp_path, fake_client):
    publication_fixture(tmp_path)
    report = im.upload(tmp_path, "claimledger", client=fake_client)
    assert report["stats"] == {"created": 2}
    assert len(fake_client.the_bucket.objects) == 3  # data, manifest, unique report
    second = im.upload(tmp_path, "claimledger", client=fake_client)
    assert second["stats"] == {"exists": 2}
    assert len(fake_client.the_bucket.objects) == 4  # new run report only
    assert all((b.metadata or {}).get("sha256") == im.sha(b.data) for b in fake_client.the_bucket.objects.values())


def test_dry_run_has_no_bucket_mutations(tmp_path, fake_client):
    publication_fixture(tmp_path)
    report = im.upload(tmp_path, "claimledger", dry_run=True, client=fake_client)
    assert report["stats"] == {"would_create": 2}
    assert fake_client.the_bucket.objects == {}


def test_changed_bytes_or_incomplete_run_refuse_publication(tmp_path, fake_client):
    m = publication_fixture(tmp_path)
    (tmp_path / "data.txt").write_bytes(b"changed")
    with pytest.raises(ValueError, match="hash/size"):
        im.upload(tmp_path, "claimledger", client=fake_client)
    m["failures"] = [{"file": "missing"}]
    (tmp_path / "manifest.json").write_bytes(im.encode(m))
    with pytest.raises(ValueError, match="incomplete"):
        im.upload(tmp_path, "claimledger", client=fake_client)
    assert fake_client.the_bucket.objects == {}


def test_failed_coverage_gate_refuses_publication(tmp_path, fake_client):
    m = publication_fixture(tmp_path)
    m["gates"]["all_reach_2026"] = False
    (tmp_path / "manifest.json").write_bytes(im.encode(m))
    with pytest.raises(ValueError, match="gate failed"):
        im.upload(tmp_path, "claimledger", client=fake_client)
    assert fake_client.the_bucket.objects == {}


def test_conflicting_object_does_not_overwrite(tmp_path, fake_client):
    m = publication_fixture(tmp_path)
    path = m["artifacts"][0]["object_path"]
    store = im.RawStore("claimledger", prefix="", client=fake_client)
    store.put(path, b"previous response", "text/plain", {})
    with pytest.raises(ValueError, match="differs"):
        im.upload(tmp_path, "claimledger", client=fake_client)
    assert fake_client.the_bucket.objects[path].data == b"previous response"
