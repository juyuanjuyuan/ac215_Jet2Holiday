"""Rows of the per-filing tables, in the column order and row order of the 2026-09-29 audit (c2_population.py, cd_analyze.py,
open_rest.py, d3_facts.py). Every function is pure: inputs are the selected filings and what parse.py read from their bytes.

Row order: c2 and 8k_exhibits by raw object name (the order of a bucket listing); d1_outliers by (ticker, filing_date), stable on
object name; companyfacts_per_filing by ticker, then the company's 10-K/10-Q in object-name order.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from . import parse
from .common import EIGHT_K_TYPES, PERIODIC_TYPES

ET = ZoneInfo("America/New_York")
CLASS_A = "(a) correct UTC"
CLASS_B = "(b) ET wall-clock labelled Z"
CLASS_C = "(c) other"
UNCLASSIFIED = "unclassified (no acceptance time)"
BASIS_8K = "header(ET) vs published_at, all 8-Ks"
BASIS_INDEX = "EDGAR index page (referee)"

C2_FIELDS = ["ticker", "source_type", "accession", "filing_date", "published_at", "class", "basis", "pub_date_minus_filing_date_days"]
EXHIBIT_FIELDS = ["accession", "ticker", "filing_date", "types", "class", "ex99_variants", "n_docs", "main_body_len", "main_kw_results",
                  "main_kw_outlook", "main_kw_guidance", "main_kw_expects", "main_body_has_results_text", "hdr_type", "hdr_accession_ok",
                  "hdr_cik_ok", "starts_sgml", "ends_sgml", "err_strings", "hdr_items", "size", "name"]
OUTLIER_FIELDS = ["ticker", "form", "filing_date", "liq_headings", "cmp_near_liq", "reduced_disclosure_cover", "narrative_title", "name"]
COMPANYFACTS_FIELDS = ["ticker", "accession", "form", "report_date", "filing_date", "rev_now", "rev_prior", "gp_now", "gp_prior",
                       "cost_now", "cost_prior", "filed_eq_filing_date"]


def published(s: str) -> datetime:
    """`published_at` as written (e.g. 2018-01-25T12:30:24.000Z) as a naive datetime; the `Z` is not trusted (audit F1)."""
    s = s.strip()
    return datetime.fromisoformat(s[:-1] if s.endswith("Z") else s).replace(tzinfo=None)


def et_to_utc(naive: datetime) -> datetime:
    return naive.replace(tzinfo=ET).astimezone(timezone.utc).replace(tzinfo=None)


def classify(published_at: str, accepted_et: datetime | None) -> str:
    """(a) published_at is the true UTC instant of an Eastern acceptance time; (b) it is the Eastern wall clock labelled Z."""
    if accepted_et is None:
        return UNCLASSIFIED
    p = published(published_at)
    if p == et_to_utc(accepted_et):
        return CLASS_A
    if p == accepted_et:
        return CLASS_B
    return CLASS_C


def header_et(hdr_acceptance: str | None) -> datetime | None:
    """SGML <ACCEPTANCE-DATETIME> (US Eastern wall clock, verified against the index page on all 2,091 r2 8-Ks)."""
    if not hdr_acceptance or len(hdr_acceptance) != 14:
        return None
    return datetime.strptime(hdr_acceptance, "%Y%m%d%H%M%S")


def index_et(referee: dict | None) -> datetime | None:
    return datetime.strptime(referee["index_accepted_et"], "%Y-%m-%d %H:%M:%S") if referee else None


def classification_rows(filings: list[dict], results: dict[str, dict], referee: dict[str, dict | None]) -> list[dict]:
    rows = []
    for f in filings:
        if f["source_type"] in EIGHT_K_TYPES:
            cls, basis = classify(f["published_at"], header_et(results[f["name"]]["hdr_acceptance"])), BASIS_8K
        else:
            cls, basis = classify(f["published_at"], index_et(referee.get(f["accession"]))), BASIS_INDEX
        drift = (published(f["published_at"]).date() - date.fromisoformat(f["filing_date"])).days
        rows.append({"ticker": f["ticker"], "source_type": f["source_type"], "accession": f["accession"], "filing_date": f["filing_date"],
                     "published_at": f["published_at"], "class": cls, "basis": basis, "pub_date_minus_filing_date_days": drift})
    return rows


def acceptance_rows(filings: list[dict], results: dict[str, dict], referee: dict[str, dict | None], c2: list[dict]) -> list[dict]:
    """t0 per filing from SEC's own acceptance time, independent of `published_at` (new in this stage, not read by process yet).
    `acceptance_et` is the SGML header for an 8-K, else the EDGAR index page; `t0_date` is its New York calendar day; the offset is
    `published_at` minus the true UTC instant, in hours (0 = class (a), -4/-5 = class (b), anything else = class (c))."""
    rows = []
    for f, r in zip(filings, c2):
        if f["source_type"] in EIGHT_K_TYPES:
            acc, src = header_et(results[f["name"]]["hdr_acceptance"]), "sgml_header"
        else:
            acc, src = index_et(referee.get(f["accession"])), "edgar_index_page"
        off = "" if acc is None else round((published(f["published_at"]) - et_to_utc(acc)).total_seconds() / 3600, 2)
        rows.append({"cik": f["cik"], "ticker": f["ticker"], "accession": f["accession"], "source_type": f["source_type"],
                     "filing_date": f["filing_date"], "published_at": f["published_at"],
                     "acceptance_et": acc.isoformat(sep=" ") if acc else "", "acceptance_source": src,
                     "t0_date": acc.date().isoformat() if acc else "", "class": r["class"], "published_minus_acceptance_hours": off})
    return rows


ACCEPTANCE_FIELDS = ["cik", "ticker", "accession", "source_type", "filing_date", "published_at", "acceptance_et", "acceptance_source",
                     "t0_date", "class", "published_minus_acceptance_hours"]


def exhibit_rows(filings: list[dict], results: dict[str, dict]) -> list[dict]:
    rows = []
    for f in filings:
        if f["source_type"] not in EIGHT_K_TYPES:
            continue
        x = results[f["name"]]
        types = x["types"]
        ex99 = [t for t in types if t.startswith("EX-99")]
        cls = parse.exhibit_class(types)
        kw = x["main_kw"] or {}
        body_results = bool(kw) and any(kw.get(k, 0) > 0 for k in parse.KW)
        rows.append({"accession": f["accession"], "ticker": f["ticker"], "filing_date": f["filing_date"], "types": "|".join(types), "class": cls,
                     "ex99_variants": "|".join(ex99), "n_docs": len(types), "main_body_len": kw.get("text_len", ""),
                     "main_kw_results": kw.get("results", ""), "main_kw_outlook": kw.get("outlook", ""), "main_kw_guidance": kw.get("guidance", ""),
                     "main_kw_expects": kw.get("expects", ""), "main_body_has_results_text": body_results if cls == "no EX-99" else "",
                     "hdr_type": x["hdr_type"], "hdr_accession_ok": x["hdr_accession"] == f["accession"], "hdr_cik_ok": f["cik"] in x["hdr_ciks"],
                     "starts_sgml": x["starts_sgml"], "ends_sgml": x["ends_sgml"], "err_strings": "|".join(x["err_strings"]),
                     "hdr_items": "|".join(x["hdr_items"]), "size": f["size"], "name": f["name"]})
    return rows


def outlier_rows(filings: list[dict], results: dict[str, dict]) -> list[dict]:
    sus = [f for f in filings if f["source_type"] in PERIODIC_TYPES and results[f["name"]]["outlier"] is not None]
    rows = []
    for f in sorted(sus, key=lambda f: (f["ticker"], f["filing_date"])):
        o = results[f["name"]]["outlier"]
        rows.append({"ticker": f["ticker"], "form": f["form"], "filing_date": f["filing_date"], **o, "name": f["name"]})
    return rows


def periodic_by_cik(filings: list[dict]) -> dict[str, list[tuple[str, str, str, str]]]:
    """cik -> [(accession, form, report_date, filing_date)] of its 10-K/10-Q, in object-name order, one per accession."""
    out: dict[str, dict] = defaultdict(dict)
    for f in filings:
        if f["source_type"] in PERIODIC_TYPES:
            out[f["cik"]].setdefault(f["accession"], (f["accession"], f["form"], f["report_date"], f["filing_date"]))
    return {cik: list(d.values()) for cik, d in out.items()}


def companyfacts_rows(per_cik: dict[str, list[dict]], tickers: dict[str, str]) -> list[dict]:
    rows = []
    for cik in sorted(per_cik, key=lambda c: (tickers[c], c)):
        for x in per_cik[cik]:
            rows.append({"ticker": tickers[cik], **{k: (";".join(v) if isinstance(v, list) else v) for k, v in x.items()}})
    return rows


# ---------------------------------------------------------------------------------------------- expected counts

def derived_counts(filings: list[dict], results: dict[str, dict], exhibits: list[dict], outliers: list[dict]) -> dict:
    """The counts src/process gates D1, D2, D4 and D5 compare against (keys of its config/expectations.yaml)."""
    per = [f for f in filings if f["source_type"] in PERIODIC_TYPES]
    by_form = Counter(f["form"] for f in filings)
    src = Counter(parse.release_source(results[r["name"]]["types"]) for r in exhibits)
    reg = Counter(r["ticker"] for r in outliers)
    return {
        "filings_total": len(filings),
        "filings_by_form": {k: by_form[k] for k in ("10-K", "10-Q", "8-K") if by_form[k]} | {k: v for k, v in sorted(by_form.items()) if k not in ("10-K", "10-Q", "8-K")},
        "periodic_total": len(per),
        "n_companies": len({f["cik"] for f in filings}),
        "sgml_shell_docs": sum(1 for f in per if results[f["name"]]["starts_document_tag"]),
        "source_used": {k: src[k] for k in ("ex99", "ex1", "body_only")},
        "mdna_regression_total": len(outliers),
        "mdna_regression_by_ticker": dict(sorted(reg.items(), key=lambda kv: (-kv[1], kv[0]))),
    }


# ---------------------------------------------------------------------------------------------- the audit's own gates

def cik_of_object(name: str) -> str | None:
    """The CIK directory of a raw/edgar*/ object name (raw/edgar/{cik}/..., raw/edgar-index/*/{cik}/..., raw/edgar-xbrl/*/{cik}/...)."""
    parts = name.split("/")
    i = 2 if parts[1:2] == ["edgar"] else 3
    return parts[i] if len(parts) > i and len(parts[i]) == 10 and parts[i].isdigit() else None


def held_by_cik(items) -> dict[str, list[str]] | None:
    """{cik: [what failed]} from failing items given as (cik, what); None when an item belongs to no company (ADR-0017 D2)."""
    out: dict[str, list[str]] = {}
    for cik, what in items:
        if not cik:
            return None
        out.setdefault(cik, []).append(str(what))
    return out


def held_companies(G: list[dict]) -> dict[str, list[str]]:
    """{cik: [gates]} of the failed gates whose every failure belongs to a company (contained, ADR-0017 D2)."""
    out: dict[str, list[str]] = {}
    for g in G:
        if not g["passed"] and g.get("held"):
            for cik in g["held"]:
                out.setdefault(cik, []).append(g["gate"])
    return dict(sorted(out.items()))


def gates(filings: list[dict], results: dict[str, dict], referee: dict[str, dict | None], c2: list[dict], problems: list[dict],
          ciks: list[str], facts: dict[str, dict], pages: dict[str, dict] | None = None) -> list[dict]:
    """Checks that must hold for the tables to mean what process assumes. A failed gate whose every failure belongs to a company
    names those companies (`held`, ADR-0017 D2): the run leaves them out and goes on. Any other failed gate makes it exit non-zero.
    pages: the stored EDGAR filing-index pages by accession (ingest edgar-v0.5, ADR-0019); their results carry page_accepted,
    page_filing_date and page_has_accession."""
    G = []
    pages = pages or {}
    acc_cik = {f["accession"]: f["cik"] for f in filings}

    def rec(name, ok, expected, actual, detail="", held=None):
        g = {"gate": name, "passed": bool(ok), "expected": expected, "actual": actual, "detail": detail}
        if not ok and held:
            g["held"] = {c: "; ".join(v[:5]) + (f" (+{len(v) - 5} more)" if len(v) > 5 else "") for c, v in sorted(held.items())}
        G.append(g)

    def by_acc(accs):
        return held_by_cik((acc_cik.get(a), a) for a in accs)

    def by_obj(names):
        return held_by_cik((cik_of_object(n), n) for n in names)

    rec("raw_objects_usable", not problems, 0, len(problems), "; ".join(f"{p['object']} {p['reason']}" for p in problems[:10]),
        by_obj(p["object"] for p in problems))
    objs = [f["name"] for f in filings] + [r["name"] for r in facts.values()] + [p["name"] for p in pages.values()]
    bad_sha = [n for n in objs if not results[n]["sha_ok"]]
    rec("sha256_matches_metadata", not bad_sha, f"{len(objs)} of {len(objs)}", f"{len(objs) - len(bad_sha)} of {len(objs)}", "; ".join(bad_sha[:10]),
        by_obj(bad_sha))
    errs = [f["name"] for f in filings if results[f["name"]]["err_strings"]]
    rec("no_sec_error_pages", not errs, 0, len(errs), "; ".join(errs[:10]), by_obj(errs))
    k8 = [f for f in filings if f["source_type"] in EIGHT_K_TYPES]
    hdr_bad = [f["accession"] for f in k8 if header_et(results[f["name"]]["hdr_acceptance"]) is None
               or results[f["name"]]["hdr_accession"] != f["accession"] or f["cik"] not in results[f["name"]]["hdr_ciks"]
               or not (results[f["name"]]["starts_sgml"] and results[f["name"]]["ends_sgml"])]
    rec("8k_sgml_header_parsed", not hdr_bad, f"{len(k8)} of {len(k8)}", f"{len(k8) - len(hdr_bad)} of {len(k8)}", "; ".join(hdr_bad[:10]),
        by_acc(hdr_bad))
    with_ref = [f for f in filings if referee.get(f["accession"])]
    no_ref = [f["accession"] for f in filings if not referee.get(f["accession"])]
    rec("referee_present_every_filing", len(with_ref) == len(filings), f"{len(filings)} of {len(filings)}", f"{len(with_ref)} of {len(filings)}",
        "; ".join(no_ref)[:600], by_acc(no_ref))
    fd_bad = [f["accession"] for f in with_ref if referee[f["accession"]]["index_filing_date"] != f["filing_date"]]
    rec("referee_filing_date_equals_stored", not fd_bad, 0, len(fd_bad), "; ".join(fd_bad[:10]), by_acc(fd_bad))
    k8_ref = [f for f in k8 if referee.get(f["accession"]) and header_et(results[f["name"]]["hdr_acceptance"])]
    hdr_ne = [f["accession"] for f in k8_ref if header_et(results[f["name"]]["hdr_acceptance"]) != index_et(referee[f["accession"]])]
    rec("8k_header_is_eastern_per_referee", not hdr_ne, f"{len(k8_ref)} of {len(k8_ref)}", f"{len(k8_ref) - len(hdr_ne)} of {len(k8_ref)}", "; ".join(hdr_ne[:10]),
        by_acc(hdr_ne))
    # Stored filing-index pages (ADR-0019): src/process takes a 10-K/10-Q's t0 from its page, so each page must say what this stage's own
    # reading of SEC's page says. A periodic filing without a page is listed here; src/process stops on it.
    periodic = [f for f in filings if f["source_type"] in PERIODIC_TYPES]
    stored = [f for f in periodic if f["accession"] in pages]
    page_bad = []
    for f in stored:
        res, ref = results[pages[f["accession"]]["name"]], referee.get(f["accession"])
        if (not res["sha_ok"] or not res["page_has_accession"] or ref is None or res["page_accepted"] != ref["index_accepted_et"]
                or res["page_filing_date"] != ref["index_filing_date"]):
            page_bad.append(f["accession"])
    rec("stored_filing_index_matches_referee", not page_bad, f"{len(stored)} of {len(stored)}", f"{len(stored) - len(page_bad)} of {len(stored)}",
        "; ".join(page_bad[:10]), by_acc(page_bad))
    without = [f["accession"] for f in periodic if f["accession"] not in pages]
    G.append({"gate": "periodic_filings_with_stored_filing_index", "passed": True, "expected": "listed", "actual": f"{len(stored)} of {len(periodic)}",
              "detail": "; ".join(without[:10]), "kind": "evidence"})
    orphans = sorted(set(pages) - {f["accession"] for f in periodic})
    G.append({"gate": "filing_index_pages_without_periodic_filing", "passed": True, "expected": "listed", "actual": len(orphans),
              "detail": "; ".join(orphans[:10]), "kind": "evidence"})
    # The published_at classes are evidence since ADR-0019: t0 no longer comes from published_at, so a class (c) filing or a company
    # with mixed classes no longer makes a t0 wrong. They stay listed: they describe what the submissions API served on each fetch.
    unclassified = [f"{r['ticker']} {r['accession']} {r['source_type']} {r['class']}" for r in c2 if r["class"] not in (CLASS_A, CLASS_B)]
    G.append({"gate": "every_filing_class_a_or_b", "passed": True, "expected": "listed", "actual": len(unclassified),
              "detail": "; ".join(unclassified[:10]), "kind": "evidence"})
    by_cik = defaultdict(set)
    for r in c2:
        by_cik[acc_cik[r["accession"]]].add(r["class"])
    tick = {f["cik"]: f["ticker"] for f in filings}
    mixed = sorted(c for c, s in by_cik.items() if len(s) > 1)
    G.append({"gate": "no_company_with_mixed_classes", "passed": True, "expected": "listed", "actual": len(mixed),
              "detail": "; ".join(f"{tick[c]} {c}" for c in mixed), "kind": "evidence"})
    dup = [a for a, n in Counter(f["accession"] for f in filings).items() if n > 1]
    rec("accession_unique", not dup, 0, len(dup), "; ".join(dup[:10]),
        held_by_cik((f["cik"], f["accession"]) for f in filings if f["accession"] in set(dup)))
    no_facts = sorted({f["cik"] for f in filings} - set(facts))
    G.append({"gate": "companyfacts_snapshot_per_company", "passed": True, "expected": "listed", "actual": len(no_facts), "detail": " ".join(no_facts),
              "kind": "evidence"})
    no_filings = sorted(set(ciks) - {f["cik"] for f in filings})
    G.append({"gate": "ciks_without_filings", "passed": True, "expected": "listed", "actual": len(no_filings), "detail": " ".join(no_filings),
              "kind": "evidence"})
    no_close = [f["name"] for f in filings if f["source_type"] in PERIODIC_TYPES and not results[f["name"]]["tail_has_html_close"]]
    G.append({"gate": "periodic_ends_with_html", "passed": True, "expected": "listed", "actual": len(no_close), "detail": "; ".join(no_close[:10]),
              "kind": "evidence"})
    return G
