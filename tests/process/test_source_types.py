"""The raw source types process accepts: 8-K earnings releases and guidance updates filed without Item 2.02 (edgar-v0.4,
ADR-0018) are cleaned like 8-K-2.02 submissions."""
import pytest

from src.process import clean
from src.process.common import EIGHT_K_TYPES, form_of


def _obj(acc, source_type, form="8-K"):
    md = {"cik": "0000000001", "accession": acc, "source_type": source_type, "filing_date": "2021-07-27",
          "published_at": "2021-07-27T16:05:00.000Z"}
    if form:
        md["form"] = form
    return {"name": f"raw/edgar/0000000001/{acc}/{acc}.txt", "size": 1, "generation": 1, "sha256": "x", "metadata": md}


@pytest.mark.parametrize("source_type,form,expected", [
    ("8-K-2.02", None, "8-K"), ("8-K-earnings", None, "8-K"), ("8-K-guidance", None, "8-K"), ("10-Q", None, "10-Q"),
    ("8-K-earnings", "8-K", "8-K"),
])
def test_form_of(source_type, form, expected):
    md = {"source_type": source_type, **({"form": form} if form else {})}
    assert form_of(md) == expected


def test_build_tasks_accepts_every_8k_type_and_rejects_others():
    inv = [_obj("a-1", "8-K-2.02"), _obj("a-2", "8-K-earnings"), _obj("a-3", "8-K-guidance", form=None),
           _obj("a-4", "8-K-other")]
    tasks, rejects = clean.build_tasks(inv)
    assert [(t["accession"], t["source_type"], t["form"]) for t in tasks] == [
        ("a-1", "8-K-2.02", "8-K"), ("a-2", "8-K-earnings", "8-K"), ("a-3", "8-K-guidance", "8-K")]
    assert [r["reason"] for r in rejects] == ["unsupported_source_type:8-K-other"]


SUB = (b"<SEC-DOCUMENT>\n<SEC-HEADER>\nACCEPTANCE-DATETIME:\t20210727160500\nITEM INFORMATION:\tFinancial Statements and Exhibits\n"
       b"</SEC-HEADER>\n<DOCUMENT>\n<TYPE>8-K\n<SEQUENCE>1\n<FILENAME>a.htm\n<TEXT>\n<html><p>Item 9.01</p></html>\n</TEXT>\n"
       b"</DOCUMENT>\n<DOCUMENT>\n<TYPE>EX-99.1\n<SEQUENCE>2\n<FILENAME>b.htm\n<TEXT>\n"
       b"<html><p>Acme Reports Second Quarter 2021 Results</p><p>We expect revenue to grow 5% in 2022.</p></html>\n</TEXT>\n"
       b"</DOCUMENT>\n</SEC-DOCUMENT>\n")


@pytest.mark.parametrize("source_type", sorted(EIGHT_K_TYPES))
def test_every_8k_type_uses_the_release_exhibit(tmp_path, monkeypatch, source_type):
    obj = _obj("0000000001-21-000002", source_type)
    (tmp_path / obj["name"]).parent.mkdir(parents=True)
    (tmp_path / obj["name"]).write_bytes(SUB)
    monkeypatch.setattr(clean, "CACHE", tmp_path)
    task = {**clean.build_tasks([obj])[0][0], "run_root": str(tmp_path / "run")}
    res = clean.clean_one(task)
    assert res["ok"], res
    assert res["source_used"] == "ex99" and res["source_doc_types"] == '["EX-99.1"]'
    assert res["hdr_acceptance_datetime"] == "20210727160500"
    text = (tmp_path / "run" / res["text_path"]).read_text()
    assert "Reports Second Quarter 2021 Results" in text and "Item 9.01" not in text
