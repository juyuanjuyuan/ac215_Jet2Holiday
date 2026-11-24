"""M4-13 pilot (src/resolve/non_numeric_pilot.py). Offline: no network, no LLM; the CLI calls and the page fetch are replaced by fakes."""
import json
import re
import sys
import time
from datetime import date
from email.message import Message
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import label_store as ls  # noqa: E402
from src.resolve import non_numeric_pilot as nn  # noqa: E402
from src.resolve import split as splitmod  # noqa: E402

RUN = "labels_20261116_r9"
RECS = str(REPO / "data/sample/extractions/*.records.jsonl")
PROC = REPO / "data/sample/processed"


@pytest.fixture(scope="module")
def cfg():
    return nn.load_config()[0]


@pytest.fixture(scope="module")
def selected(tmp_path_factory):
    root = tmp_path_factory.mktemp("nn")
    ls.build(PROC, {"ext_doc_v1": [REPO / "data/sample/extractions/ext_doc_v1.records.jsonl"]}, RUN, root / "l",
             processed_run="sample-5co-r2")
    lab = root / "l" / RUN / "labels.parquet"
    funnel = nn.select(lab, [RECS], PROC, root / "out")
    return lab, root / "out", funnel


# ---------------------------------------------------------------- select

def test_select_reads_development_only_and_counts_a_funnel(selected):
    lab, out, funnel = selected
    st = pd.read_parquet(out / "statements.parquet")
    dev = set(splitmod.read_split(lab, "development", columns=["proposition_id"])["proposition_id"])
    assert set(st["proposition_id"]) <= dev
    assert funnel["development_rows"] >= funnel["tier0_rows"] >= funnel["gaap_or_unclear_rows"] >= funnel["forward_looking_rows"]
    assert funnel["forward_looking_rows"] >= funnel["statements"] == len(st) > 0
    assert (pd.to_datetime(st["t0_date"]) < pd.Timestamp("2025-01-01")).all()


def test_a_statement_is_the_first_issue_of_a_company_sentence(selected):
    _, out, _ = selected
    st = pd.read_parquet(out / "statements.parquet")
    key = st["cik"] + "|" + st["sentence"].map(nn.norm)
    assert key.is_unique
    assert set(st["basis"]) <= set(nn.BASES)
    assert set(st["stratum"]) <= set(nn.EVENT_TYPES)
    assert (st["n_rows"] >= 1).all()


def test_sample_is_seeded_per_stratum_and_stable(selected, cfg):
    _, out, funnel = selected
    st = pd.read_parquet(out / "statements.parquet")
    a = nn.draw(st, 2, 7)
    b = nn.draw(st.sample(frac=1, random_state=1), 2, 7)        # input order does not matter
    assert list(a["proposition_id"]) == list(b["proposition_id"])
    assert (a.groupby("stratum").size() <= 2).all()
    sample = pd.read_csv(out / "sample.csv", dtype=str)
    assert len(sample) == funnel["sample"] <= cfg["sample"]["per_stratum"] * len(nn.EVENT_TYPES)
    assert {"name_universe", "fye_month"} <= set(sample.columns)


# ---------------------------------------------------------------- sec retrieval

def test_window_end():
    assert nn.window_end("FY2018Q3", date(2018, 7, 25), 1, 730) == date(2019, 12, 31)
    assert nn.window_end("FY2016", date(2016, 11, 1), 1, 730) == date(2017, 12, 31)
    assert nn.window_end("", date(2020, 1, 15), 1, 730) == date(2022, 1, 14)
    assert nn.window_end("FY2015", date(2016, 11, 1), 0, 730) == date(2017, 3, 1)      # never less than 120 days after t0


def test_bm25_needs_a_claim_word_and_outcome_words_only_add():
    docs = [nn.tokens(s) for s in [
        "We completed the sale of our Utica joint venture interests in August.",       # claim words + outcome word
        "The Utica joint venture interests remain held for sale.",                     # claim words only
        "We completed the acquisition of a pipeline business.",                       # outcome word only
        "Revenue grew on higher volumes.",
    ]]
    top = nn.bm25_rank("expects to complete the sale of our joint venture interests in the Utica shale play", docs, 10, 0.5)
    assert top == [0, 1]
    assert nn.tokens("Completion completed; complete") == ["complet"] * 3


def test_sec_candidates_are_later_in_window_and_in_date_order(cfg):
    sents = pd.DataFrame({
        "cik": ["1"] * 5, "accession": ["a0", "a1", "a2", "a3", "a4"], "form": ["8-K", "10-Q", "8-K", "10-K", "10-Q"],
        "section": ["press_release", "mdna", "press_release", "mdna", "mdna"], "source_doc": ["d"] * 5,
        "char_start": [0] * 5, "sent_id": ["s0", "s1", "s2", "s3", "s4"],
        "t0_date": [date(2018, 7, 25), date(2018, 11, 1), date(2018, 10, 20), date(2019, 2, 20), date(2020, 5, 1)],
        "text": ["the Utica sale is expected to close", "we completed the Utica sale on August 31",
                 "Utica sale proceeds were used for debt", "the Utica sale closed in the third quarter", "Utica sale tax effects"]})
    claim = pd.Series({"t0_date": "2018-07-25", "target": "FY2018Q3", "sentence": "we expect to complete the Utica sale"})
    c = nn.sec_candidates(claim, sents, [nn.tokens(t) for t in sents["text"]], cfg)
    assert list(c["accession"]) == ["a2", "a1", "a3"]                  # same-day a0 and a4 (after 2019-12-31) left out; by date
    assert set(c["window_end"]) == {"2019-12-31"}


# ---------------------------------------------------------------- the SEC answer

def _cands():
    return pd.DataFrame({"accession": ["x1", "x2"], "form": ["10-Q", "8-K"], "t0_date": [date(2018, 11, 1), date(2018, 12, 1)],
                         "sent_id": ["s1", "s2"], "text": ["On August 31, 2018, we completed the sale of our Utica interests.",
                                                           "Other news."]})


def _sec(verdict="done", n=1, quote="we completed the sale of our Utica interests", checkable=True, deadline="2018-09-30"):
    return {"checkable": checkable, "not_checkable_reason": "none" if checkable else "vague_or_no_observable_outcome",
            "event_type": "deal_closing", "event": "Sale of the Utica interests closes", "deadline": deadline,
            "deadline_basis": "stated_period", "verdict": verdict, "evidence_number": n, "quote": quote, "note": ""}


def _fake(answers):
    it = iter(answers)

    def call(_user):
        a = next(it)
        return {"is_error": False, "structured_output": a, "total_cost_usd": 0.01, "modelUsage": {"claude-sonnet-5-5": {}}}
    return call


def test_sec_answer_kept_only_when_its_quote_is_in_the_named_sentence():
    ok = nn.ask_sec(_fake([_sec()]), "u", _cands(), 3, "claude-sonnet-5-5")
    assert ok["status"] == "ok" and ok["grounded"] and ok["attempts"] == 1
    bad = nn.ask_sec(_fake([_sec(n=2)] * 3), "u", _cands(), 3, "claude-sonnet-5-5")     # quote not in sentence 2
    assert bad["status"] == "ungrounded" and bad["attempts"] == 3 and not bad["grounded"]
    retry = nn.ask_sec(_fake([_sec(n=2), _sec()]), "u", _cands(), 3, "claude-sonnet-5-5")
    assert retry["status"] == "ok" and retry["attempts"] == 2


def test_sec_answer_validity():
    assert nn.sec_valid(_sec(), 2) is None
    assert nn.sec_valid(_sec(verdict="not_stated", n=0, quote=""), 2) is None
    assert "deadline" in nn.sec_valid(_sec(deadline="Q3 2018"), 2)
    assert nn.sec_valid(_sec(n=5), 2)                                   # names a sentence that was not shown
    assert nn.sec_valid({**_sec(checkable=False), "deadline": ""}, 2)  # a verdict on a claim marked not checkable
    assert nn.sec_valid({**_sec(verdict="not_stated", n=0, quote="", checkable=False), "deadline": ""}, 2) is None


def test_model_mismatch_is_an_error():
    def call(_u):
        return {"is_error": False, "structured_output": _sec(), "modelUsage": {"claude-opus-5-5": {}}}
    assert nn.ask_sec(call, "u", _cands(), 2, "claude-sonnet-5-5")["status"] == "error"


# ---------------------------------------------------------------- web: our own fetch decides

def _web(verdict="done", url="https://example.com/news/1", quote="The company completed the sale of its Utica interests on Aug. 31.",
         date_="2018-09-04", kind="company"):
    return {"verdict": verdict, "url": url, "source_kind": kind, "publisher": "Example Corp", "published_date": date_,
            "quote": quote, "fact": "The sale closed on 2018-08-31.", "queries": ["q"], "note": ""}


def test_html_text_drops_scripts_and_tags_and_unescapes():
    t = nn.html_text("<html><head><style>p{}</style></head><body><script>var a='x';</script><p>The sale&nbsp;closed &amp; "
                     "settled.</p><p>Next</p></body></html>")
    assert "var a" not in t and "p{}" not in t
    assert "The sale\xa0closed & settled." in t and nn.norm("the sale closed & settled.") in nn.norm(t)


def test_web_answer_needs_the_quote_on_the_fetched_page(cfg):
    page = {"fetch_status": "ok", "text": "<p>Sept. 4, 2018 - The company completed the sale of its Utica interests on Aug. 31.</p>",
            "content_sha256": "h", "final_url": "https://example.com/news/1", "retrieved_at": "2026-11-16T00:00:00Z"}
    out, got = nn.ask_web(_fake([_web()]), "u", lambda u: dict(page), cfg)
    assert out["status"] == "ok" and out["grounded"] and got["content_sha256"] == "h"
    other = {**page, "text": "A different story."}
    out, _ = nn.ask_web(_fake([_web()] * 3), "u", lambda u: dict(other), cfg)
    assert out["status"] == "ungrounded" and not out["grounded"]
    failed = {"fetch_status": "error", "fetch_error": "HTTPError: 403"}
    out, _ = nn.ask_web(_fake([_web()] * 3), "u", lambda u: dict(failed), cfg)
    assert out["status"] == "ungrounded"


def test_web_not_stated_needs_no_fetch(cfg):
    def no_fetch(_u):
        raise AssertionError("must not fetch")
    out, page = nn.ask_web(_fake([_web(verdict="not_stated", url="", quote="", date_="", kind="none")]), "u", no_fetch, cfg)
    assert out["status"] == "ok" and page is None


def test_date_in_text():
    assert nn.date_in_text("2018-09-04", "Posted Sep. 4, 2018 by IR")
    assert nn.date_in_text("2018-09-04", "September 4, 2018")
    assert not nn.date_in_text("2018-09-04", "September 14, 2018")


def test_fetch_sends_the_sec_user_agent_only_to_sec_gov(monkeypatch, cfg):
    seen = []

    class _Resp:
        def __init__(self, url):
            self.url, self.headers = url, Message()
            self.headers["Content-Type"] = "text/html; charset=utf-8"

        def read(self, _n):
            return b"<p>Completed.</p>"

        def geturl(self):
            return self.url

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

    def fake_urlopen(req, timeout):
        seen.append((req.full_url, req.get_header("User-agent")))
        return _Resp(req.full_url)

    monkeypatch.setattr(nn.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    sec_url, other = "https://www.sec.gov/Archives/edgar/data/1/x.htm", "https://notsec.gov.example.com/a"
    assert nn.fetch(sec_url, cfg)["fetch_status"] == "sec_no_user_agent" and seen == []
    assert nn.fetch(other, cfg)["fetch_status"] == "ok"
    monkeypatch.setenv("SEC_USER_AGENT", "ClaimLedger AC215 contact@example.org")
    got = nn.fetch(sec_url, cfg)
    assert got["fetch_status"] == "ok" and "contact@example.org" not in json.dumps(got)
    assert seen == [(other, cfg["web"]["user_agent"]), (sec_url, "ClaimLedger AC215 contact@example.org")]


# ---------------------------------------------------------------- verdicts

def _claim(t0="2018-07-25"):
    return pd.Series({"proposition_id": "p#1", "cik": "1", "t0_date": t0, "stratum": "deal_closing", "sentence": "s"})


def _sec_rec(a, status="ok", grounded=True, date_="2018-11-01"):
    r = {"status": status, "answer": a, "grounded": grounded}
    if grounded:
        r.update({"evidence_accession": "x1", "evidence_date": date_, "evidence_text": "q"})
    return r


def _web_rec(a, grounded=True):
    return {"status": "ok" if (grounded or a["verdict"] == "not_stated") else "ungrounded", "answer": a, "grounded": grounded,
            "fetch": {"final_url": a["url"], "retrieved_at": "t", "content_sha256": "h", "date_in_page": True}}


def test_final_verdict_sec_first(cfg):
    v = nn.final_verdict(_claim(), _sec_rec(_sec()), None, cfg)
    assert (v["verdict"], v["verdict_source"], v["resolved_at"], v["purged"]) == ("fulfilled", "sec_filing_text", "2018-11-01", False)
    v = nn.final_verdict(_claim(), _sec_rec(_sec(verdict="not_done")), None, cfg)
    assert v["verdict"] == "not_fulfilled"


def test_final_verdict_from_the_web_and_its_rules(cfg):
    sec_ns = _sec_rec(_sec(verdict="not_stated", n=0, quote=""), grounded=False)
    v = nn.final_verdict(_claim(), sec_ns, _web_rec(_web()), cfg)
    assert (v["verdict"], v["verdict_source"], v["source_kind"], v["content_sha256"]) == ("fulfilled", "web", "company", "h")
    v = nn.final_verdict(_claim(), sec_ns, _web_rec(_web(kind="sec_filing")), cfg)
    assert v["verdict_source"] == "sec_filing_text"
    v = nn.final_verdict(_claim(), sec_ns, _web_rec(_web(date_="2018-07-01")), cfg)          # published before t0
    assert (v["verdict"], v["reason"]) == ("indeterminate", "web_source_not_after_t0")
    v = nn.final_verdict(_claim(), sec_ns, _web_rec(_web(verdict="not_stated", url="", quote="", date_="", kind="none")), cfg)
    assert (v["verdict"], v["reason"]) == ("indeterminate", "no_source_states_outcome")      # absence is never not_fulfilled
    v = nn.final_verdict(_claim(), sec_ns, _web_rec(_web(), grounded=False), cfg)
    assert (v["verdict"], v["reason"]) == ("indeterminate", "web_ungrounded")


def test_final_verdict_open_unscorable_and_purged(cfg):
    late = _sec_rec(_sec(verdict="not_stated", n=0, quote="", deadline="2032-12-31"), grounded=False)
    ns = _web_rec(_web(verdict="not_stated", url="", quote="", date_="", kind="none"))
    assert nn.final_verdict(_claim(), late, ns, cfg)["verdict"] == "open"
    v = nn.final_verdict(_claim(), _sec_rec({**_sec(verdict="not_stated", n=0, quote="", checkable=False), "deadline": ""},
                                            grounded=False), None, cfg)
    assert (v["verdict"], v["not_checkable_reason"]) == ("unscorable", "vague_or_no_observable_outcome")
    v = nn.final_verdict(_claim("2024-06-01"), _sec_rec(_sec(deadline="2024-12-31"), date_="2025-02-01"), None, cfg)
    assert v["verdict"] == "fulfilled" and v["purged"] is True
    assert nn.final_verdict(_claim(), None, None, cfg)["reason"] == "sec_step_error"


def test_score_writes_no_page_text(tmp_path, cfg):
    out = tmp_path / "o"
    out.mkdir()
    pd.DataFrame([{**_claim().to_dict(), "proposition_id": "p#1"}]).to_csv(out / "sample.csv", index=False)
    sec_ns = {"proposition_id": "p#1", **_sec_rec(_sec(verdict="not_stated", n=0, quote=""), grounded=False)}
    (out / "sec_answers.jsonl").write_text(json.dumps(sec_ns) + "\n")
    (out / "web_answers.jsonl").write_text(json.dumps({"proposition_id": "p#1", **_web_rec(_web())}) + "\n")
    s = nn.score(out, tmp_path / "ev")
    assert s["verdict"] == {"fulfilled": 1}
    ev = (tmp_path / "ev" / "verdicts.csv").read_text()
    assert "completed the sale of its Utica interests on Aug. 31" not in ev                # the web quote stays local
    hc = pd.read_csv(tmp_path / "ev" / "hand_check.csv", keep_default_na=False)
    assert list(hc.columns[-2:]) == ["check", "check_note"] and (hc["check"] == "").all() and len(hc) == 1
    assert "completed the sale of its Utica interests on Aug. 31" not in (tmp_path / "ev" / "hand_check.csv").read_text()


# ---------------------------------------------------------------- v1: the model reports what a source states, `decide` gives the verdict

V1 = nn.ROOT / "src/resolve/config/non_numeric_v1.yaml"
V1_CHECK = nn.ROOT / "src/resolve/config/non_numeric_v1_check.yaml"


def _v1(outcome="happened", n=1, quote="we completed the sale of our Utica interests", f="", t="", checkable=True,
        deadline="2018-09-30"):
    a = {k: v for k, v in _sec(n=n, quote=quote, checkable=checkable, deadline=deadline).items() if k != "verdict"}
    return {**a, "outcome": outcome, "event_date_from": f, "event_date_to": t}


def _wv1(outcome="happened", f="2018-08-31", t="2018-08-31", **kw):
    return {**{k: v for k, v in _web(**kw).items() if k != "verdict"}, "outcome": outcome, "event_date_from": f, "event_date_to": t}


def _web_rec_v1(a, grounded=True):
    return {"status": "ok" if (grounded or a["outcome"] == "none") else "ungrounded", "answer": a, "grounded": grounded,
            "fetch": {"final_url": a["url"], "retrieved_at": "t", "content_sha256": "h", "date_in_page": True}}


def test_v0_schemas_are_the_ones_the_v0_run_recorded():
    assert nn.schema_sha256(nn.SEC_SCHEMA).startswith("92f841e5") and nn.schema_sha256(nn.WEB_SCHEMA).startswith("a67b4c31")


@pytest.mark.parametrize("a, evidence, want", [
    (dict(outcome="happened"), "2018-09-01", ("done", "reported_by_deadline")),
    (dict(outcome="happened"), "2018-11-09", ("not_stated", "not_shown_by_deadline")),
    (dict(outcome="happened", f="2018-07-01", t="2018-09-30"), "2018-11-09", ("done", "dated_by_deadline")),
    (dict(outcome="happened", f="2018-10-01", t="2018-10-31"), "2018-11-09", ("not_done", "dated_after_deadline")),
    (dict(outcome="happened", f="2018-09-01", t="2018-10-31"), "2018-11-09", ("not_stated", "not_shown_by_deadline")),
    (dict(outcome="happened", f="2018-06-01", t="2018-06-30"), "2018-11-09", ("not_stated", "dated_before_claim")),
    (dict(outcome="short", f="2018-07-01", t="2018-09-30"), "2018-11-09", ("not_done", "short")),
    (dict(outcome="short"), "2018-09-01", ("not_stated", "short_before_deadline")),
    (dict(outcome="cancelled"), "2018-09-01", ("not_done", "cancelled")),
    (dict(outcome="delayed"), "2018-09-01", ("not_done", "delayed")),
    (dict(outcome="pending"), "2018-11-09", ("not_done", "pending_after_deadline")),
    (dict(outcome="pending"), "2018-09-01", ("not_stated", "pending_by_deadline")),
    (dict(outcome="revised"), "2018-09-01", ("not_stated", "revised")),
    (dict(outcome="none", n=0, quote=""), "2018-09-01", ("not_stated", "none")),
])
def test_decide(a, evidence, want):
    assert nn.decide(_v1(**a), evidence, "2018-09-30", "2018-07-25") == want


def test_decide_keeps_a_v0_verdict():
    assert nn.decide(_sec(verdict="not_done"), "2018-11-09", "2018-09-30", "2018-07-25") == ("not_done", "model_verdict")


def test_claim_context_is_the_sentences_before_the_claim_in_its_filing():
    texts = ["Intro.", "We agreed to sell the Widget unit to Acme Corp.", "The price is $10 million in cash.",
             "The transaction is expected to close in the third quarter of 2018.", "Other news."]
    sents = pd.DataFrame({"accession": ["a1"] * 5 + ["a2"], "source_doc": ["d1"] * 5 + ["d2"], "char_start": [0, 10, 60, 100, 170, 0],
                          "sent_id": list("abcdef"), "text": texts + ["The transaction closed."]})
    c = pd.Series({"accession": "a1", "sentence": "The transaction is expected to close in the third quarter"})
    assert nn.claim_context(c, sents, 2) == texts[1:3]
    assert nn.claim_context(c, sents, 0) == []
    assert nn.claim_context(pd.Series({"accession": "a1", "sentence": "Not in the filing at all."}), sents, 2) == []


def test_v1_answer_validity():
    req = nn.SEC_SCHEMA_V1["required"]
    assert nn.sec_valid(_v1(), 2, req) is None
    assert nn.sec_valid(_v1(outcome="none", n=0, quote=""), 2, req) is None
    assert nn.sec_valid(_v1(f="2018-08-31"), 2, req)                          # one date without the other
    assert nn.sec_valid(_v1(f="2018-09-30", t="2018-07-01"), 2, req)          # out of order
    assert nn.sec_valid(_v1(f="2018-02-30", t="2018-02-30"), 2, req)          # not a date
    assert nn.sec_valid({**_v1(checkable=False), "deadline": ""}, 2, req)     # an outcome on a claim marked not checkable
    assert nn.sec_valid(_sec(), 2, req)                                        # a v0 answer is missing the v1 fields


@pytest.fixture(scope="module")
def cfg1():
    return nn.load_config(V1)[0]


def test_final_verdict_v1_sec_not_shown_by_deadline_goes_to_the_web(cfg1):
    cfg = cfg1
    sec = _sec_rec(_v1(), date_="2018-11-09")                    # reported done, no date, in a filing after the deadline
    v = nn.final_verdict(_claim(), sec, _web_rec_v1(_wv1(date_="2018-09-04")), cfg)
    assert (v["verdict"], v["reason"], v["rule"], v["outcome"]) == ("fulfilled", "web", "reported_by_deadline", "happened")
    late = _wv1(f="2018-10-02", t="2018-10-02", date_="2018-10-03")
    v = nn.final_verdict(_claim(), sec, _web_rec_v1(late), cfg)
    assert (v["verdict"], v["rule"]) == ("not_fulfilled", "dated_after_deadline")
    none = _wv1(outcome="none", f="", t="", url="", quote="", date_="", kind="none")
    v = nn.final_verdict(_claim(), sec, _web_rec_v1(none), cfg)
    assert (v["verdict"], v["reason"], v["rule"]) == ("indeterminate", "no_source_states_outcome", "not_shown_by_deadline")
    pending = _sec_rec(_v1(outcome="pending", deadline="2032-12-31"), date_="2026-02-01")
    v = nn.final_verdict(_claim(), pending, None, cfg)
    assert (v["verdict"], v["rule"]) == ("open", "pending_by_deadline")


def test_run_web_v1_asks_only_unsettled_claims_due_by_as_of(tmp_path):
    out = tmp_path / "o"
    out.mkdir()
    base = {"cik": "1", "doc_type": "8-K", "t0_date": "2018-07-25", "stratum": "deal_closing", "sentence": "s",
            "name_universe": "Example Corp", "name_sec_now": "", "ticker_2015": "EX", "former_names": ""}
    pd.DataFrame([{**base, "proposition_id": p} for p in ("p#1", "p#2", "p#3")]).to_csv(out / "sample.csv", index=False)
    recs = [{"proposition_id": "p#1", **_sec_rec(_v1(), date_="2018-09-01")},                                       # settled
            {"proposition_id": "p#2", "context": ["We agreed to sell Utica."],
             **_sec_rec(_v1(outcome="none", n=0, quote=""), grounded=False)},                                     # nothing stated
            {"proposition_id": "p#3", **_sec_rec(_v1(outcome="none", n=0, quote="", deadline="2032-12-31"), grounded=False)}]
    (out / "sec_answers.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
    asked = []

    def call(user):
        asked.append(user)
        a = _wv1(outcome="none", f="", t="", url="", quote="", date_="", kind="none")
        return {"is_error": False, "structured_output": a, "total_cost_usd": 0.01, "modelUsage": {"claude-sonnet-5-5": {}}}
    res = nn.run_web(out, V1, call=call, fetcher=lambda u: {"fetch_status": "error"})
    assert res["asked_now"] == 1 and list(nn.load_answers(out / "web_answers.jsonl")) == ["p#2"]
    assert "We agreed to sell Utica." in asked[0]


def test_draw_skip_gives_the_next_statements_per_stratum():
    st = pd.DataFrame({"proposition_id": [f"p{i}#1" for i in range(12)], "stratum": ["a"] * 6 + ["b"] * 6})
    first, nxt, both = nn.draw(st, 2, 7), nn.draw(st, 2, 7, skip=2), nn.draw(st, 4, 7)
    assert not set(first["proposition_id"]) & set(nxt["proposition_id"])
    assert set(first["proposition_id"]) | set(nxt["proposition_id"]) == set(both["proposition_id"])
    assert nxt.groupby("stratum").size().to_dict() == {"a": 2, "b": 2}


def test_v1_configs_differ_only_in_run_id_and_sample():
    a, pa = nn.load_config(V1)
    b, pb = nn.load_config(V1_CHECK)
    assert a["_schemas"]["sec"] is nn.SEC_SCHEMA_V1 and a["_schemas"]["web"] is nn.WEB_SCHEMA_V1
    assert pa["prompt_sha256"] == pb["prompt_sha256"] and pa["schema_sha256"] == pb["schema_sha256"]

    def strip(c):
        return {k: v for k, v in c.items() if k not in ("run_id", "sample")}
    assert strip(a) == strip(b) and a["sample"]["seed"] == b["sample"]["seed"]
    assert (a["sample"]["skip_per_stratum"], b["sample"]["skip_per_stratum"]) == (0, 10)


def test_edgar_filing_and_its_acceptance_date():
    url = "https://www.sec.gov/Archives/edgar/data/92230/000009223024000071/ex991-pr3q24.htm"
    assert nn.edgar_filing(url) == ("92230", "0000092230-24-000071")
    assert nn.edgar_filing("https://example.com/Archives/edgar/data/92230/000009223024000071/x.htm") is None
    assert nn.edgar_filing("https://www.sec.gov/litigation/litreleases/2019/lr24000.htm") is None
    asked = []

    def fetcher(u):
        asked.append(u)
        return {"fetch_status": "ok", "text": "Filing Date\n2024-10-17\nAccepted\n2024-10-17 06:55:12\nDocuments\n1"}
    assert nn.edgar_accepted(url, fetcher) == "2024-10-17"
    assert asked == ["https://www.sec.gov/Archives/edgar/data/92230/000009223024000071/0000092230-24-000071-index.htm"]
    assert nn.edgar_accepted("https://example.com/a", fetcher) == "" and len(asked) == 1
    tries = iter([{"fetch_status": "error"}, {"fetch_status": "ok", "text": "Accepted 2024-10-17 06:55:12"}])
    assert nn.edgar_accepted(url, lambda u: next(tries), pause_s=0) == "2024-10-17"      # retried once


def test_v1_web_date_is_checked_by_the_code(cfg1):
    sec = _sec_rec(_v1(outcome="none", n=0, quote=""), grounded=False)
    stated_late = _wv1(f="", t="", date_="2018-10-05", url="https://www.sec.gov/Archives/edgar/data/1/000000000118000001/x.htm",
                       kind="sec_filing")
    edgar = {**_web_rec_v1(stated_late), "fetch": {"final_url": stated_late["url"], "edgar_accepted": "2018-09-20",
                                                   "date_in_page": False, "content_sha256": "h", "retrieved_at": "t"}}
    v = nn.final_verdict(_claim(), sec, edgar, cfg1)       # dated by its EDGAR acceptance, before the deadline
    assert (v["verdict"], v["resolved_at"], v["date_check"], v["rule"]) == ("fulfilled", "2018-09-20", "edgar_acceptance",
                                                                              "reported_by_deadline")
    unverified = {**_web_rec_v1(_wv1(f="", t="")), "fetch": {"final_url": "u", "date_in_page": False}}
    v = nn.final_verdict(_claim(), sec, unverified, cfg1)
    assert (v["verdict"], v["reason"]) == ("indeterminate", "web_date_not_verified")


def test_date_in_text_zero_padded_day():
    assert nn.date_in_text("2024-12-02", "Posted Dec 02, 2024") and nn.date_in_text("2024-12-02", "02 Dec 2024")


def test_fetch_lists_iso_dates_in_the_html(monkeypatch, cfg):
    class _Resp:
        headers = Message()
        headers["Content-Type"] = "text/html; charset=utf-8"

        def read(self, _n):
            return b'<meta property="article:published_time" content="2024-12-02T10:00:00Z"><p>Completed in 2024.</p>'

        def geturl(self):
            return "https://example.com/a"

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False
    monkeypatch.setattr(nn.urllib.request, "urlopen", lambda req, timeout: _Resp())
    got = nn.fetch("https://example.com/a", cfg)
    assert got["html_dates"] == ["2024-12-02"] and "2024-12-02" not in got["text"]


def test_run_web_v1_records_the_edgar_acceptance_date(tmp_path):
    out = tmp_path / "o"
    out.mkdir()
    pd.DataFrame([{"proposition_id": "p#1", "cik": "1", "doc_type": "8-K", "t0_date": "2018-07-25", "stratum": "deal_closing",
                   "sentence": "s", "name_universe": "Example Corp", "name_sec_now": "", "ticker_2015": "EX",
                   "former_names": ""}]).to_csv(out / "sample.csv", index=False)
    rec = {"proposition_id": "p#1", **_sec_rec(_v1(outcome="none", n=0, quote=""), grounded=False)}
    (out / "sec_answers.jsonl").write_text(json.dumps(rec) + "\n")
    doc = "https://www.sec.gov/Archives/edgar/data/1/000000000118000001/x.htm"
    a = _wv1(f="2018-08-31", t="2018-08-31", date_="2018-09-04", url=doc, kind="sec_filing")

    def call(_u):
        return {"is_error": False, "structured_output": a, "total_cost_usd": 0.01, "modelUsage": {"claude-sonnet-5-5": {}}}

    def fetcher(u):
        text = "Accepted 2018-09-04 16:01:02" if u.endswith("-index.htm") else "The company completed the sale of its Utica interests on Aug. 31."
        return {"fetch_status": "ok", "text": text, "content_sha256": "h", "final_url": u, "retrieved_at": "t"}
    nn.run_web(out, V1, call=call, fetcher=fetcher)
    w = nn.load_answers(out / "web_answers.jsonl")["p#1"]
    assert w["grounded"] and w["fetch"]["edgar_accepted"] == "2018-09-04"


# ---------------------------------------------------------------- v2: no lateness without a stated date; recurring kinds; filing dates

V2 = [nn.ROOT / f"src/resolve/config/{n}.yaml" for n in ("non_numeric_v2", "non_numeric_v2_check", "non_numeric_v2_fresh")]


def _claim_v2(basis="stated_period", specific=True):
    return {**_v1(), "deadline_basis": basis, "event_is_specific": specific}


def test_v1_schemas_are_the_ones_the_v1_run_recorded():
    assert nn.schema_sha256(nn.SEC_SCHEMA_V1).startswith("9441b8c3") and nn.schema_sha256(nn.WEB_SCHEMA_V1).startswith("3b281262")


@pytest.mark.parametrize("a, evidence, claim, want", [
    (dict(outcome="happened", f="2018-10-01", t="2018-10-31"), "2018-11-09", dict(), ("not_done", "dated_after_deadline")),
    (dict(outcome="happened", f="2018-10-01", t="2018-10-31"), "2018-11-09", dict(specific=False),
     ("not_stated", "late_occurrence_of_a_recurring_kind")),
    (dict(outcome="happened", f="2018-10-01", t="2018-10-31"), "2018-11-09", dict(basis="default_window"),
     ("not_stated", "after_default_window")),
    (dict(outcome="delayed"), "2018-09-01", dict(), ("not_done", "delayed")),
    (dict(outcome="delayed"), "2018-09-01", dict(basis="default_window"), ("not_stated", "no_stated_deadline")),
    (dict(outcome="pending"), "2018-11-09", dict(basis="default_window"), ("not_stated", "no_stated_deadline")),
    (dict(outcome="cancelled"), "2018-11-09", dict(basis="default_window"), ("not_done", "cancelled")),
    (dict(outcome="missed", f="2018-07-01", t="2018-09-30"), "2018-11-09", dict(basis="default_window"), ("not_done", "missed")),
    (dict(outcome="missed"), "2018-09-01", dict(), ("not_stated", "missed_before_deadline")),
    (dict(outcome="missed"), "2018-09-01", dict(basis="default_window"), ("not_done", "missed")),
    (dict(outcome="happened", f="2018-11-09", t="2018-11-09"), "2018-11-09", dict(), ("not_stated", "not_shown_by_deadline")),
    (dict(outcome="happened", f="2018-09-01", t="2018-09-01"), "2018-09-01", dict(), ("done", "reported_by_deadline")),
])
def test_decide_v2(a, evidence, claim, want):
    assert nn.decide(_v1(**a), evidence, "2018-09-30", "2018-07-25", _claim_v2(**claim)) == want


def test_v1_answers_keep_v1_rules():
    late = _v1(outcome="happened", f="2018-10-01", t="2018-10-31")
    assert nn.decide(late, "2018-11-09", "2018-09-30", "2018-07-25", {**_v1(), "deadline_basis": "default_window"}) == \
        ("not_done", "dated_after_deadline")


def test_v2_configs_differ_only_in_run_id_and_sample():
    cfgs = [nn.load_config(p) for p in V2]
    assert all(c["_schemas"]["sec"] is nn.SEC_SCHEMA_V2 and c["deadline"]["default_window_days"] == 730 for c, _ in cfgs)
    assert [c["sample"]["skip_per_stratum"] for c, _ in cfgs] == [0, 10, 20]
    assert len({c["run_id"] for c, _ in cfgs}) == 3 and len({json.dumps(p["prompt_sha256"]) for _, p in cfgs}) == 1

    def strip(c):
        return {k: v for k, v in c.items() if k not in ("run_id", "sample")}
    assert strip(cfgs[0][0]) == strip(cfgs[1][0]) == strip(cfgs[2][0])


def test_default_deadline_wording_follows_the_config(cfg):
    assert nn.default_span(cfg) == "one year" and nn.default_span(nn.load_config(V2[0])[0]) == "two years"
    c = pd.Series({"cik": "1", "doc_type": "8-K", "t0_date": "2018-07-25", "accession": "a", "sentence": "s", "target": ""})
    assert "(two years after the claim)" in nn.sec_message(c, _cands(), "2020-07-24", [], "two years")
    assert "(one year after the claim)" in nn.sec_message(c, _cands(), "2019-07-25")


def test_v2_uses_no_verdict_from_an_other_page():
    cfg2 = nn.load_config(V2[0])[0]
    sec = _sec_rec({**_v1(outcome="none", n=0, quote=""), "event_is_specific": True}, grounded=False)
    v = nn.final_verdict(_claim(), sec, _web_rec_v1(_wv1(kind="other")), cfg2)
    assert (v["verdict"], v["reason"]) == ("indeterminate", "web_source_kind_not_used")
    assert nn.final_verdict(_claim(), sec, _web_rec_v1(_wv1(kind="news")), cfg2)["verdict"] == "fulfilled"


def test_haiku_comparison_configs_differ_from_v2_only_in_run_id_and_model():
    for n in ("", "_check", "_fresh"):
        (s, ps), (h, ph) = (nn.load_config(nn.ROOT / f"src/resolve/config/{f}.yaml")
                            for f in (f"non_numeric_v2{n}", f"non_numeric_v2_haiku{n}"))
        assert (s["model"]["id"], h["model"]["id"]) == ("claude-sonnet-5-5", "claude-haiku-5-5")
        assert ps["prompt_sha256"] == ph["prompt_sha256"] and ps["schema_sha256"] == ph["schema_sha256"]

        def strip(c):
            return {k: v for k, v in c.items() if k not in ("run_id", "model")}
        assert strip(s) == strip(h) and s["model"]["effort"] == h["model"]["effort"]


def test_compare_two_runs_on_the_same_sample(tmp_path):
    rows = [("p#1", "fulfilled", "fulfilled"), ("p#2", "not_fulfilled", "indeterminate"), ("p#3", "unscorable", "unscorable")]
    for side, i in (("a", 1), ("b", 2)):
        d = tmp_path / side
        d.mkdir()
        pd.DataFrame([{"proposition_id": r[0], "stratum": "s", "sentence": "x", "verdict": r[i], "reason": "", "rule": "",
                       "checkable": "True", "not_checkable_reason": "", "verdict_source": "", "source_kind": "", "resolved_at": "",
                       "evidence_accession": "", "evidence_url": ""} for r in rows]).to_csv(d / "verdicts.csv", index=False)
        (d / "summary.json").write_text(json.dumps({"run_id": side, "model": side, "cost_usd": {"sec": 1.0}}))
    s = nn.compare(tmp_path / "a", tmp_path / "b", tmp_path / "out")
    assert (s["claims"], s["same_verdict"], s["decided_by_both"], s["decided_by_both_same"]) == (3, 2, 1, 1)
    assert s["verdict_pairs"]["not_fulfilled|indeterminate"] == 1 and (tmp_path / "out" / "compare.csv").exists()


# ---------------------------------------------------------------- verify and cascade

def test_page_window_is_the_text_around_the_quote():
    text = "Intro. " * 50 + "On May 2, 2022, the transaction closed." + " Outro." * 50
    w = nn.page_window(text, "the transaction  closed", 30)
    assert "the transaction closed" in w and len(w) < 120
    assert nn.page_window(text, "never said", 30) == ""


def _verify_run(root):
    d = root / "first"
    (d / "pages").mkdir(parents=True)
    base = {"cik": "1", "doc_type": "8-K", "t0_date": "2018-07-25", "name_universe": "Example Corp", "name_sec_now": "", "fye_month": "12"}
    pd.DataFrame([{**base, "proposition_id": p, "sentence": f"claim {p}"} for p in ("p#1", "p#2", "p#3")]).to_csv(d / "sample.csv",
                                                                                                                index=False)
    cols = {"stratum": "s", "checkable": "True", "resolved_at": "2018-09-04", "rule": "", "verdict_source": "", "source_kind": "",
            "evidence_accession": "", "evidence_url": "", "sentence": "x"}
    pd.DataFrame([{**cols, "proposition_id": "p#1", "verdict": "fulfilled", "reason": "sec"},
                  {**cols, "proposition_id": "p#2", "verdict": "not_fulfilled", "reason": "web"},
                  {**cols, "proposition_id": "p#3", "verdict": "indeterminate", "reason": "no_source_states_outcome"}]
                 ).to_csv(d / "verdicts.csv", index=False)
    sec = {"status": "ok", "grounded": True, "evidence_form": "10-Q", "evidence_date": "2018-11-01", "evidence_accession": "x1",
           "evidence_text": "On August 31, 2018, we completed the sale of our Utica interests.", "context": ["We agreed to sell Utica."]}
    (d / "sec_answers.jsonl").write_text("".join(json.dumps({"proposition_id": p, **sec, "answer": _claim_v2()}) + "\n"
                                                 for p in ("p#1", "p#2", "p#3")))
    (d / "pages" / "h.txt").write_text("Header. " * 40 + "The company terminated the agreement on Oct. 1." + " Footer." * 40)
    web = {"proposition_id": "p#2", "status": "ok", "grounded": True,
           "answer": _wv1(outcome="cancelled", f="", t="", quote="terminated the agreement on Oct. 1"),
           "fetch": {"final_url": "https://example.com/n", "content_sha256": "h"}}
    (d / "web_answers.jsonl").write_text(json.dumps(web) + "\n")
    return d


def test_run_verify_reads_only_the_evidence_of_decided_verdicts(tmp_path):
    d, seen = _verify_run(tmp_path), []

    def call(user):
        seen.append(user)
        return {"is_error": False, "structured_output": {"confirm": True, "problem": "none", "note": ""}, "total_cost_usd": 0.01,
                "modelUsage": {"claude-sonnet-5-5": {}}}
    res = nn.run_verify(d, tmp_path / "v", call=call)
    assert res["verified_now"] == 2 and len(seen) == 2                                   # the indeterminate claim is not verified
    sec_msg = next(m for m in seen if "claim p#1" in m)
    web_msg = next(m for m in seen if "claim p#2" in m)
    assert "The whole sentence: \"On August 31, 2018, we completed the sale" in sec_msg and "We agreed to sell Utica." in sec_msg
    assert "terminated the agreement on oct. 1" in web_msg and "header." in web_msg            # the kept page text around the quote
    bad = nn.ask_verify(lambda u: {"is_error": False, "structured_output": {"confirm": True, "problem": "misread", "note": ""},
                                   "modelUsage": {"claude-sonnet-5-5": {}}}, "u", 2, "claude-sonnet-5-5")
    assert bad["status"] == "invalid"


def test_cascade_routes_and_counts_the_second_reader_only_where_used(tmp_path):
    def run(name, verdicts, cost):
        d = tmp_path / name
        d.mkdir()
        pd.DataFrame([{"proposition_id": p, "verdict": v, "checkable": str(v != "unscorable"), "reason": "", "stratum": "s"}
                      for p, v in verdicts.items()]).to_csv(d / "verdicts.csv", index=False)
        (d / "sec_answers.jsonl").write_text("".join(json.dumps({"proposition_id": p, "status": "ok", "cost_usd": cost}) + "\n"
                                                     for p in verdicts))
        (d / "summary.json").write_text(json.dumps({"run_id": name, "model": name}))
        return d
    first = run("first", {"p1": "fulfilled", "p2": "not_fulfilled", "p3": "indeterminate", "p4": "unscorable"}, 0.01)
    second = run("second", {"p1": "fulfilled", "p2": "fulfilled", "p3": "not_fulfilled", "p4": "fulfilled"}, 0.10)
    v = tmp_path / "v"
    v.mkdir()
    (v / "verify_answers.jsonl").write_text(
        json.dumps({"proposition_id": "p1", "status": "ok", "answer": {"confirm": True, "problem": "none"}, "cost_usd": 0.005}) + "\n"
        + json.dumps({"proposition_id": "p2", "status": "ok", "answer": {"confirm": False, "problem": "misread"}, "cost_usd": 0.005}) + "\n")
    s = nn.cascade(first, v, second, tmp_path / "c")
    out = pd.read_csv(tmp_path / "c" / "verdicts.csv").set_index("proposition_id")
    assert out["route"].to_dict() == {"p1": "first_confirmed", "p2": "second_after_reject", "p3": "second_after_indeterminate",
                                      "p4": "first"}
    assert out["verdict"].to_dict() == {"p1": "fulfilled", "p2": "fulfilled", "p3": "not_fulfilled", "p4": "unscorable"}
    assert s["cost_usd"] == {"first": 0.04, "verify": 0.01, "second_routed": 0.2, "total": 0.25} and s["second_alone_cost_usd"] == 0.4


# ---------------------------------------------------------------- v3: full sample, shards, web strata, merge

V3 = nn.ROOT / "src/resolve/config/non_numeric_v3.yaml"
V3_FULL = nn.ROOT / "src/resolve/config/non_numeric_v3_full.yaml"


def test_shards_split_companies_the_same_way_everywhere():
    ciks = [str(i) for i in range(200)]
    parts = [{c for c in ciks if nn.shard_of(c, 5) == i} for i in range(5)]
    assert set().union(*parts) == set(ciks) and sum(len(p) for p in parts) == 200 and all(parts)
    assert nn.shard_of("320193", 5) == nn.shard_of("320193", 5)
    assert nn.parse_shard("2/5") == (2, 5) and nn.parse_shard(None) is None
    with pytest.raises(SystemExit):
        nn.parse_shard("5/5")


def test_run_sec_shards_answer_each_claim_once(selected, tmp_path):
    _, out, _ = selected
    answered = []
    for i in range(2):
        d = tmp_path / f"s{i}"
        d.mkdir()
        (d / "sample.csv").write_bytes((out / "sample.csv").read_bytes())
        nn.run_sec(PROC, d, call=_fake([_sec(verdict="not_stated", n=0, quote="")] * 100), shard=(i, 2))
        answered.append(set(nn.load_answers(d / "sec_answers.jsonl")))
    every = set(pd.read_csv(out / "sample.csv", dtype=str)["proposition_id"])
    assert answered[0] | answered[1] == every and not answered[0] & answered[1]


def test_select_full_run_takes_every_statement(selected, tmp_path):
    lab, _, funnel = selected
    f = nn.select(lab, [RECS], PROC, tmp_path / "full", V3_FULL)
    assert f["sample"] == f["statements"] == funnel["statements"]


def test_v3_web_skips_other_event_and_says_so(tmp_path):
    out = tmp_path / "o"
    out.mkdir()
    base = {"cik": "1", "doc_type": "8-K", "t0_date": "2018-07-25", "sentence": "s", "name_universe": "Example Corp",
            "name_sec_now": "", "ticker_2015": "EX", "former_names": ""}
    pd.DataFrame([{**base, "proposition_id": "p#1", "stratum": "deal_closing"},
                  {**base, "proposition_id": "p#2", "stratum": "other_event"}]).to_csv(out / "sample.csv", index=False)
    none = {**_claim_v2(), "outcome": "none", "evidence_number": 0, "quote": ""}
    (out / "sec_answers.jsonl").write_text("".join(json.dumps({"proposition_id": p, **_sec_rec(none, grounded=False)}) + "\n"
                                                   for p in ("p#1", "p#2")))
    asked = []

    def call(user):
        asked.append(user)
        return {"is_error": False, "structured_output": _wv1(outcome="none", f="", t="", url="", quote="", date_="", kind="none"),
                "total_cost_usd": 0.01, "modelUsage": {"claude-sonnet-5-5": {}}}
    nn.run_web(out, V3, call=call, fetcher=lambda u: {"fetch_status": "error"})
    assert list(nn.load_answers(out / "web_answers.jsonl")) == ["p#1"]
    cfg3 = nn.load_config(V3)[0]
    v = nn.final_verdict(pd.Series({"proposition_id": "p#2", "cik": "1", "t0_date": "2018-07-25", "stratum": "other_event",
                                    "sentence": "s"}), _sec_rec(none, grounded=False), None, cfg3)
    assert (v["verdict"], v["reason"]) == ("indeterminate", "web_not_run_stratum")


def test_merge_joins_shards_and_refuses_a_claim_answered_twice(tmp_path):
    dirs = []
    for i, pids in enumerate((["p#1"], ["p#2"])):
        d = tmp_path / f"s{i}"
        d.mkdir()
        (d / "sample.csv").write_text("proposition_id\np#1\np#2\n")
        (d / "funnel.json").write_text("{}")
        (d / "sec_answers.jsonl").write_text("".join(json.dumps({"proposition_id": p, "status": "ok"}) + "\n" for p in pids))
        dirs.append(d)
    res = nn.merge(dirs, tmp_path / "m")
    assert res["sec_answers.jsonl"] == 2 and res["web_answers.jsonl"] == 0
    (dirs[1] / "sec_answers.jsonl").write_text(json.dumps({"proposition_id": "p#1", "status": "ok"}) + "\n")
    with pytest.raises(SystemExit, match="answered in"):
        nn.merge(dirs, tmp_path / "m2")
    (dirs[1] / "sec_answers.jsonl").write_text(json.dumps({"proposition_id": "p#2", "status": "ok", "config_sha256": "other"}) + "\n")
    with pytest.raises(SystemExit, match="different configs"):
        nn.merge(dirs, tmp_path / "m3")


def test_v3_configs_share_one_method():
    (a, pa), (b, pb), (_v2, p2) = nn.load_config(V3), nn.load_config(V3_FULL), nn.load_config(V2[0])
    assert pa["prompt_sha256"] == pb["prompt_sha256"] and pa["prompt_sha256"]["web"] == p2["prompt_sha256"]["web"]
    assert pa["prompt_sha256"]["sec"] != p2["prompt_sha256"]["sec"] and a["model"]["id"] == "claude-sonnet-5-5"
    run_only = ("run_id", "sample", "shards", "inputs", "upload", "expected_sample_sha256")
    assert {k: v for k, v in a.items() if k not in run_only} == {k: v for k, v in b.items() if k not in run_only}
    assert b["sample"]["all"] is True and a["web"]["skip_strata"] == ["other_event"] and len(b["shards"]["assignees"]) == 5
    assert b["upload"]["prefix"].startswith("gs://claimledger/runs/") and len(b["inputs"]["extraction"]) == 11


def test_a_split_run_checks_shard_and_handle():
    cfg = nn.load_config(V3_FULL)[0]
    nn.check_shard(cfg, (0, 5), "longtimenos")
    for shard, handle in ((None, "longtimenos"), ((0, 4), "longtimenos"), ((1, 5), "longtimenos")):
        with pytest.raises(SystemExit):
            nn.check_shard(cfg, shard, handle)
    nn.check_shard(nn.load_config(V3)[0], None, None)                       # a sample run is not split


def test_preflight_lists_every_problem(tmp_path, monkeypatch):
    monkeypatch.setattr(nn.Path, "home", lambda: tmp_path)
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "CLAUDE.md").write_text("personal")
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    (tmp_path / "labels.parquet").write_text("not the right file")
    ok_call = lambda u: {"is_error": False, "structured_output": {"ok": True}, "modelUsage": {"claude-sonnet-5-5": {}}}  # noqa: E731
    r = nn.preflight(V3_FULL, tmp_path / "labels.parquet", [str(tmp_path / "none*.jsonl")], tmp_path / "proc", call=ok_call)
    text = " ".join(r["problems"])
    assert not r["ok"] and "CLAUDE.md" in text and "sha256 differs" in text and "SEC_USER_AGENT" in text
    assert "missing input" in text and "0 extraction files" in text and "test call" not in text
    wrong = nn.preflight(V3_FULL, tmp_path / "labels.parquet", [], tmp_path / "proc",
                         call=lambda u: {"is_error": False, "modelUsage": {"claude-haiku-5-5": {}}})
    assert any("test call" in x for x in wrong["problems"])


def test_upload_waits_for_approval_and_a_complete_shard(tmp_path, monkeypatch):
    out = tmp_path / "o"
    out.mkdir()
    pd.DataFrame({"proposition_id": ["p#1", "p#2"], "cik": ["1", "2"]}).to_csv(out / "sample.csv", index=False)
    mine = [p for p, c in (("p#1", "1"), ("p#2", "2")) if nn.shard_of(c, 5) == nn.shard_of("1", 5)]
    (out / "sec_answers.jsonl").write_text("".join(json.dumps({"proposition_id": p, "status": "ok"}) + "\n" for p in mine))
    cfg_path = tmp_path / "full.yaml"
    text = re.sub(r'approved_by: "[^"]*"', 'approved_by: ""', V3_FULL.read_text())
    cfg_path.write_text(text)
    shard = (nn.shard_of("1", 5), 5)
    handle = nn.load_config(V3_FULL)[0]["shards"]["assignees"][shard[0]]
    with pytest.raises(SystemExit, match="approved_by"):
        nn.upload(out, shard, handle, cfg_path)
    cfg_path.write_text(text.replace('approved_by: ""', 'approved_by: "bucket owner, 2026-11-17"'))
    calls, real_run = [], nn.subprocess.run

    def fake_run(cmd, **kw):                                  # only gcloud is faked; git (the code commit) runs for real
        if cmd[0] != "gcloud":
            return real_run(cmd, **kw)
        calls.append(cmd)
        return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
    monkeypatch.setattr(nn.subprocess, "run", fake_run)
    res = nn.upload(out, shard, handle, cfg_path)
    assert calls and calls[0][:4] == ["gcloud", "storage", "cp", "--no-clobber"] and calls[0][-1].endswith(f"/shard_{shard[0]}/")
    assert res["sec_pending"] == 0 and "pages" not in " ".join(calls[0])
    (out / "sec_answers.jsonl").write_text("")
    with pytest.raises(SystemExit, match="no SEC answer"):
        nn.upload(out, shard, handle, cfg_path)


def test_a_split_run_works_only_on_its_own_sample(tmp_path):
    cfg = nn.load_config(V3_FULL)[0]
    (tmp_path / "sample.csv").write_text("proposition_id,cik\np#1,1\n")
    with pytest.raises(SystemExit, match="expected_sample_sha256"):
        nn.check_sample(cfg, tmp_path)
    nn.check_sample(nn.load_config(V3)[0], tmp_path)                      # a sample run names no expected sample


def test_a_usage_limit_cancels_the_queued_calls(selected, tmp_path):
    _, out, _ = selected
    d = tmp_path / "o"
    d.mkdir()
    (d / "sample.csv").write_bytes((out / "sample.csv").read_bytes())
    n_claims = len(pd.read_csv(d / "sample.csv"))
    calls = []

    def call(_user):
        calls.append(1)
        if len(calls) >= 2:
            if len(calls) > 2:      # later calls are slow, as real calls are, so the queue is cancelled before a worker takes more
                time.sleep(0.2)
            raise nn.UsageLimit("usage limit reached")
        return {"is_error": False, "structured_output": _sec(verdict="not_stated", n=0, quote=""), "total_cost_usd": 0.0,
                "modelUsage": {"claude-sonnet-5-5": {}}}
    with pytest.raises(nn.UsageLimit):
        nn.run_sec(PROC, d, call=call)
    assert n_claims >= 10 and len(calls) <= 6                  # 3 workers: the calls already running, not every queued claim
    assert len(nn.load_answers(d / "sec_answers.jsonl")) <= 1    # what was written stays readable for the rerun
