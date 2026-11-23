"""Verdicts from a source other than XBRL in the label store (schema `label_store_v5`, ADR-0042; ADR-0032 item "every verdict carries
its source").

The first source is `company_release` (M4-12, method spec in `src/resolve/README.md`, "Non-GAAP verdicts from the company's earnings
release"): the scored claim tables of a `nongaap_pilot.py score` run, as kept in `docs/evidence/` (`verdicts.csv` or `verdicts.csv.gz`
and `summary.json`). Step 1 (claims with a magnitude) fills the main verdict columns; step 2 (direction only, ADR-0027's predicate)
fills the directional ones. The XBRL verdict of the row is kept beside it.

Which rows: the run scored one row per claim (its first development mention). Every other mention of the same claim (the run's claim
key, recomputed from the record by the run's own `claim_row` / `direction_row`) issued before 2025-01-01 and before the release was
accepted gets the same verdict. Only rows whose XBRL verdict is `indeterminate` are changed; a held-out row is never changed.

Evidence columns are named for any source so M4-13's `sec_filing_text` and `web` verdicts can fill them (`evidence_url` is empty for
`company_release`).

The second input is M4-13 (ADR-0042 item 8; `load_non_numeric`, `apply_non_numeric`): the statement table of a `non_numeric_pilot.py
score` run, kept in `docs/evidence/` in the same two files (the run id is `summary.json`'s `run_id`).
- Only decided statements (`fulfilled`, `not_fulfilled`) are applied. `indeterminate`, `open` and `unscorable` ones leave the row as
  XBRL had it; the manifest counts them.
- A statement is the first development issue of a company's sentence among records of extractor tier 0, basis GAAP or unclear and
  forward-looking. Its key (cik, normalised sentence) and that filter are `non_numeric_pilot`'s own (`norm`, `TIER`, `BASES`).
- Every other mention with that key issued before 2025-01-01 and before the verdict's `resolved_at` gets the same verdict, again only
  over an XBRL `indeterminate`.
- Columns: `verdict`; `reason` = M4-13's `rule`; `realized` NaN; `resolved_at` (the filing's acceptance date, or the web page's verified
  date); `verdict_source` = `sec_filing_text` (the SEC step, or a filing the web step found) or `web`; `source_run`; the XBRL values in
  `*_xbrl`; `evidence_accession` (the SEC step's filing, or the accession in a sec.gov EDGAR URL); `evidence_url` (the web page);
  `evidence_quote` (the SEC step's quoted sentence, or the web step's stated fact).
- A web verdict's retrieval time and content hash stay in the evidence file, matched by `source_run` and `proposition_id` (decided by the
  M4-13 owner on 2026-11-19: no new column, so the schema stays v5).
"""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
from pathlib import Path

import pandas as pd

from . import non_numeric_pilot, nongaap_pilot
from . import split as splitmod

SOURCE = "company_release"
COLUMNS = ["source_run", "verdict_xbrl", "reason_xbrl", "resolved_at_xbrl", "evidence_accession", "evidence_url", "evidence_quote",
           "evidence_period", "evidence_computed"]
DIR_COLUMNS = ["dir_verdict_source", "dir_verdict_xbrl", "dir_reason_xbrl", "dir_resolved_at_xbrl"]
KEYS = {"magnitude": ["cik", "target", "measure", "quantity", "op", "low", "high"], "direction": ["cik", "target", "measure", "direction"]}
TARGET = {   # the label-store columns a step writes: verdict, reason, realized, resolved_at, source, and the columns keeping the XBRL values
    "magnitude": {"verdict": "verdict", "reason": "reason", "realized": "realized", "resolved_at": "resolved_at", "source": "verdict_source",
                  "keep": ("verdict_xbrl", "reason_xbrl", "resolved_at_xbrl")},
    "direction": {"verdict": "dir_verdict", "reason": "dir_reason", "realized": "dir_realized", "resolved_at": "dir_resolved_at",
                  "source": "dir_verdict_source", "keep": ("dir_verdict_xbrl", "dir_reason_xbrl", "dir_resolved_at_xbrl")},
}
VERDICTS = ("fulfilled", "not_fulfilled", "indeterminate")
NON_NUMERIC = "non_numeric"                          # the kind of an M4-13 run
NON_NUMERIC_SOURCES = ("sec_filing_text", "web")     # its verdict sources (ADR-0032 steps 3 and 4)
NON_NUMERIC_VERDICTS = ("fulfilled", "not_fulfilled", "indeterminate", "open", "unscorable")
DECIDED = ("fulfilled", "not_fulfilled")             # the only M4-13 verdicts applied
NON_NUMERIC_COLUMNS = ["proposition_id", "cik", "t0_date", "sentence", "verdict", "verdict_source", "rule", "resolved_at",
                       "evidence_accession", "evidence_url", "sec_quote", "fact", "reason"]
ISO_DAY, ACCESSION = r"\d{4}-\d{2}-\d{2}", r"\d{10}-\d{2}-\d{6}"


def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _num(v) -> float | None:
    if v is None or v == "" or (isinstance(v, float) and pd.isna(v)):
        return None
    return round(float(v), 6)


def _key(row, kind: str) -> tuple:
    return tuple(_num(row[k]) if k in ("low", "high") else str(row[k]) for k in KEYS[kind])


def _day(v) -> dt.date | None:
    return None if v in (None, "") or (isinstance(v, float) and pd.isna(v)) else dt.date.fromisoformat(str(v)[:10])


def _read_run(run_dir: Path) -> tuple[pd.DataFrame, Path, dict]:
    """A scored run as kept in `docs/evidence/`: its verdict table (strings), the table's path, and `summary.json`."""
    run_dir = Path(run_dir)
    files = [p for p in (run_dir / "verdicts.csv", run_dir / "verdicts.csv.gz") if p.is_file()]
    if len(files) != 1 or not (run_dir / "summary.json").is_file():
        raise SystemExit(f"STOP: {run_dir} needs exactly one of verdicts.csv / verdicts.csv.gz and a summary.json")
    f = files[0]
    with (gzip.open(f, "rt") if f.suffix == ".gz" else open(f)) as fh:
        v = pd.read_csv(fh, dtype=str, keep_default_na=False)
    return v, f, json.loads((run_dir / "summary.json").read_text())


def load(run_dir: Path) -> tuple[pd.DataFrame, dict]:
    """The scored claims of one `nongaap_pilot.py score` run and its provenance. `kind` comes from the table (a `direction` column)."""
    run_dir = Path(run_dir)
    v, f, summary = _read_run(run_dir)
    kind = "direction" if "direction" in v.columns else "magnitude"
    if not v["verdict"].isin(VERDICTS).all() or not v["proposition_id"].is_unique:
        raise SystemExit(f"STOP: {f}: verdicts outside {VERDICTS} or a repeated proposition_id")
    if (v["t0_date"] >= splitmod.HELDOUT_START.isoformat()).any() or (v["release_t0"].ne("")
                                                                         & (v["release_t0"] >= splitmod.HELDOUT_START.isoformat())).any():
        raise SystemExit(f"STOP: {f} has a claim or a release on or after {splitmod.HELDOUT_START}: development verdicts only")
    if len({_key(r, kind) for r in v.to_dict("records")}) != len(v):
        raise SystemExit(f"STOP: {f}: two rows with the same claim key")
    prov = {"kind": kind, "run_id": summary["reader"]["run_id"], "reader": summary["reader"], "file": f.name, "file_sha256": _sha256(f),
            "summary_sha256": _sha256(run_dir / "summary.json"), "claims": len(v)}
    return v, prov


def apply(df: pd.DataFrame, recs: list[dict], v: pd.DataFrame, prov: dict) -> tuple[pd.DataFrame, dict]:
    """A copy of the label rows with the source's verdicts on the rows of its claims (module docstring). The `COLUMNS` and, for a
    direction run, `DIR_COLUMNS` must already exist (`init`)."""
    kind = prov["kind"]
    t = TARGET[kind]
    row_of = {"magnitude": nongaap_pilot.claim_row, "direction": nongaap_pilot.direction_row}[kind]
    by_key = {_key(r, kind): r for r in v.to_dict("records")}
    pos = pd.Series(range(len(df)), index=df["proposition_id"].to_numpy())
    out = df.copy()
    hits: dict[int, dict] = {}
    direct = 0
    for rec in recs:
        row, _ = row_of(rec)
        if not row:
            continue
        hit = by_key.get(_key(row, kind))
        if hit is None or rec["proposition_id"] not in pos.index:
            continue
        i = int(pos[rec["proposition_id"]])
        t0, rel = _day(out.iloc[i]["t0_date"]), _day(hit["release_t0"])
        if t0 >= splitmod.HELDOUT_START or (rel is not None and t0 >= rel):
            continue
        hits[i] = hit
        direct += rec["proposition_id"] == hit["proposition_id"]
    if direct != len(v):
        matched = {h["proposition_id"] for i, h in hits.items() if out.iloc[i]["proposition_id"] == h["proposition_id"]}
        missing = sorted(set(v["proposition_id"]) - matched)
        raise SystemExit(f"STOP: {len(v) - direct} scored claims of {prov['run_id']} are not rows of this label store "
                         f"(first: {missing[:3]}); build from the same extraction runs")
    idx = sorted(hits)
    rows = out.index[idx]
    _one_source(out, rows, prov["run_id"])
    xbrl = out.loc[rows, t["verdict"]]
    if not xbrl.eq("indeterminate").all():
        raise SystemExit(f"STOP: {prov['run_id']} would replace a decided XBRL verdict ({int((~xbrl.eq('indeterminate')).sum())} rows)")
    for col, src in zip(t["keep"], (t["verdict"], t["reason"], t["resolved_at"])):
        out.loc[rows, col] = out.loc[rows, src].to_numpy()
    hv = [hits[i] for i in idx]
    out.loc[rows, t["verdict"]] = [h["verdict"] for h in hv]
    out.loc[rows, t["reason"]] = [h["reason"] or None for h in hv]
    out.loc[rows, t["realized"]] = [_num(h["realized"]) if _num(h["realized"]) is not None else float("nan") for h in hv]
    out.loc[rows, t["resolved_at"]] = pd.Series([_day(h["release_t0"]) for h in hv], index=rows, dtype=object)
    out.loc[rows, t["source"]] = SOURCE
    out.loc[rows, "source_run"] = prov["run_id"]
    out.loc[rows, "evidence_accession"] = [h["release_accession"] or None for h in hv]
    out.loc[rows, "evidence_quote"] = [h["quote"] or None for h in hv]
    out.loc[rows, "evidence_period"] = [h["actual_period"] or None for h in hv]
    out.loc[rows, "evidence_computed"] = pd.Series([h["computed"] == "True" for h in hv], index=rows, dtype=object)
    stats = {**{k: prov[k] for k in ("run_id", "kind", "reader", "file", "file_sha256", "summary_sha256", "claims")},
             "rows": len(idx), "rows_other_mentions": len(idx) - direct,
             "rows_by_verdict": dict(sorted(pd.Series([h["verdict"] for h in hv]).value_counts().items()))}
    return out, stats


METHOD = ("model", "effort", "prompt_sha256", "schema_sha256")   # what makes two scored runs one reader method


def check_runs(runs: list[tuple[pd.DataFrame, dict]]) -> None:
    """Scored runs given to one build (company_release magnitude / direction, M4-13): more than one run of a kind is allowed only for a
    later run of the same method over other claims, as an extraction run gets a later run for companies the first did not have. STOP
    if runs of one kind differ in the reader's model, effort, prompt or schema sha256, or share a proposition_id or a claim key."""
    by_kind: dict[str, list[tuple[pd.DataFrame, dict]]] = {}
    for v, p in runs:
        by_kind.setdefault(p["kind"], []).append((v, p))
    for kind, rs in by_kind.items():
        if len(rs) < 2:
            continue
        names = [p["run_id"] for _, p in rs]
        if len({json.dumps({k: p["reader"].get(k) for k in METHOD}, sort_keys=True) for _, p in rs}) > 1:
            raise SystemExit(f"STOP: the {kind} runs {names} differ in the reader's model, effort, prompt or schema; one method per kind")
        pids = pd.concat([v["proposition_id"] for v, _ in rs], ignore_index=True)
        if not pids.is_unique:
            raise SystemExit(f"STOP: the {kind} runs {names} share a proposition_id (first: {pids[pids.duplicated()].head(3).tolist()})")
        keys = [(r["cik"], non_numeric_pilot.norm(r["sentence"])) if kind == NON_NUMERIC else _key(r, kind)
                for v, _ in rs for r in v.to_dict("records")]
        if len(set(keys)) != len(keys):
            raise SystemExit(f"STOP: the {kind} runs {names} share a claim key; a claim is scored by one run")


def _one_source(df: pd.DataFrame, rows: pd.Index, run_id: str) -> None:
    """STOP if any of `rows` already has a verdict from another non-XBRL run: a row takes one non-XBRL source."""
    other = df.loc[rows, "source_run"].dropna()
    if len(other):
        raise SystemExit(f"STOP: {len(other)} rows would get a verdict from both {sorted(set(other))} and {run_id} (first: "
                         f"{df.loc[other.index[:3], 'proposition_id'].tolist()}); a row takes one non-XBRL source")


def load_non_numeric(run_dir: Path) -> tuple[pd.DataFrame, dict]:
    """The statements of one `non_numeric_pilot.py score` run (M4-13) and its provenance; STOP on a malformed table."""
    v, f, summary = _read_run(run_dir)
    missing = [c for c in NON_NUMERIC_COLUMNS if c not in v.columns]
    if missing or not summary.get("run_id"):
        raise SystemExit(f"STOP: {f}: not a scored non_numeric_pilot run (missing columns {missing}, or no run_id in summary.json)")
    if not v["verdict"].isin(NON_NUMERIC_VERDICTS).all() or not v["proposition_id"].is_unique or v["proposition_id"].eq("").any():
        raise SystemExit(f"STOP: {f}: verdicts outside {NON_NUMERIC_VERDICTS}, or an empty or repeated proposition_id")
    if not (v["cik"].str.fullmatch(r"\d{10}") & v["t0_date"].str.fullmatch(ISO_DAY)).all():
        raise SystemExit(f"STOP: {f}: a cik that is not 10 digits or a t0_date that is not YYYY-MM-DD")
    if (v["t0_date"] >= splitmod.HELDOUT_START.isoformat()).any():
        raise SystemExit(f"STOP: {f} has a statement issued on or after {splitmod.HELDOUT_START}: development statements only")
    by_verdict = dict(sorted(v["verdict"].value_counts().items()))
    if summary.get("claims") != len(v) or summary.get("verdict") != by_verdict:
        raise SystemExit(f"STOP: {f} does not match its summary.json (number of statements or verdict counts)")
    keys = list(zip(v["cik"], v["sentence"].map(non_numeric_pilot.norm)))
    if len(set(keys)) != len(v) or not all(s for _, s in keys):
        raise SystemExit(f"STOP: {f}: two statements with the same key (cik, normalised sentence), or an empty sentence")
    d = v[v["verdict"].isin(DECIDED)]
    sec, web = d["reason"].eq("sec"), d["reason"].eq("web")
    ok = (d["verdict_source"].isin(NON_NUMERIC_SOURCES) & d["rule"].ne("") & d["resolved_at"].str.fullmatch(ISO_DAY)
          & (d["resolved_at"] > d["t0_date"])
          & ((sec & d["verdict_source"].eq("sec_filing_text") & d["evidence_accession"].str.fullmatch(ACCESSION) & d["sec_quote"].ne(""))
             | (web & d["evidence_url"].str.match(r"https?://") & d["fact"].ne(""))))
    if not ok.all() or v.loc[~v["verdict"].isin(DECIDED), "verdict_source"].ne("").any():
        raise SystemExit(f"STOP: {f}: {int((~ok).sum())} decided statements without a valid source, rule, date after t0 or evidence "
                         f"(first: {d.loc[~ok, 'proposition_id'].head(3).tolist()}), or a source on an undecided statement")
    prov = {"kind": NON_NUMERIC, "run_id": summary["run_id"],
            "reader": {k: summary[k] for k in ("model", "effort", "config_sha256", "prompt_sha256", "schema_sha256", "code_commit")
                       if k in summary},
            "file": f.name, "file_sha256": _sha256(f), "summary_sha256": _sha256(Path(run_dir) / "summary.json"),
            "statements": len(v), "statements_by_verdict": by_verdict, "decided_statements": len(d)}
    return v, prov


def non_numeric_key(rec: dict) -> tuple[str, str] | None:
    """M4-13's statement key of an extraction record (`non_numeric_pilot.statements`): (cik, normalised sentence) for a record of
    extractor tier 0, basis GAAP or unclear and forward-looking with a sentence; None for any other record."""
    if (rec.get("resolvability_tier") != non_numeric_pilot.TIER or (rec.get("metric") or {}).get("basis") not in non_numeric_pilot.BASES
            or not rec.get("is_forward_looking")):
        return None
    s = non_numeric_pilot.norm(rec.get("raw_span") or "")
    return (str(rec["cik"]), s) if s else None


def apply_non_numeric(df: pd.DataFrame, recs: list[dict], v: pd.DataFrame, prov: dict) -> tuple[pd.DataFrame, dict]:
    """A copy of the label rows with M4-13's decided verdicts on the rows of their statements (module docstring). The `COLUMNS` must
    exist (`init`). The builder applies it after the company_release magnitude run and before the withdrawals, then recomputes `split`."""
    d = v[v["verdict"].isin(DECIDED)]
    by_key = {(h["cik"], non_numeric_pilot.norm(h["sentence"])): h for h in d.to_dict("records")}
    pos = {p: i for i, p in enumerate(df["proposition_id"])}
    t0 = df["t0_date"].to_numpy()
    hits: dict[int, dict] = {}
    direct = 0
    for rec in recs:
        key = non_numeric_key(rec)
        hit, i = (by_key.get(key) if key else None), pos.get(rec["proposition_id"])
        if hit is None or i is None:
            continue
        day = _day(t0[i])
        if day >= splitmod.HELDOUT_START or day >= _day(hit["resolved_at"]):
            continue                              # a held-out row, or a mention issued once the outcome was public
        hits[i] = hit
        direct += rec["proposition_id"] == hit["proposition_id"]
    if direct != len(d):
        found = {h["proposition_id"] for i, h in hits.items() if df["proposition_id"].iat[i] == h["proposition_id"]}
        missing = sorted(set(d["proposition_id"]) - found)
        raise SystemExit(f"STOP: {len(d) - direct} decided statements of {prov['run_id']} are not rows of this label store issued before "
                         f"their evidence (first: {missing[:3]}); build from the extraction and processed runs they were selected from")
    idx = sorted(hits)
    rows = df.index[idx]
    out = df.copy()
    _one_source(out, rows, prov["run_id"])
    xbrl = out.loc[rows, "verdict"]
    if not xbrl.eq("indeterminate").all():
        bad = xbrl.index[xbrl.ne("indeterminate")]
        raise SystemExit(f"STOP: {prov['run_id']} would replace a decided XBRL verdict ({len(bad)} rows, first: "
                         f"{out.loc[bad[:3], 'proposition_id'].tolist()})")
    hv = [hits[i] for i in idx]
    web = [h["reason"] == "web" for h in hv]
    for col, src in zip(TARGET["magnitude"]["keep"], ("verdict", "reason", "resolved_at")):
        out.loc[rows, col] = out.loc[rows, src].to_numpy()
    out.loc[rows, "verdict"] = [h["verdict"] for h in hv]
    out.loc[rows, "reason"] = [h["rule"] for h in hv]
    out.loc[rows, "realized"] = float("nan")
    out.loc[rows, "resolved_at"] = pd.Series([_day(h["resolved_at"]) for h in hv], index=rows, dtype=object)
    out.loc[rows, "verdict_source"] = [h["verdict_source"] for h in hv]
    out.loc[rows, "source_run"] = prov["run_id"]
    out.loc[rows, "evidence_accession"] = [(non_numeric_pilot.edgar_filing(h["evidence_url"]) or (None, None))[1] if w
                                           else h["evidence_accession"] for h, w in zip(hv, web)]
    out.loc[rows, "evidence_url"] = [h["evidence_url"] if w else None for h, w in zip(hv, web)]
    out.loc[rows, "evidence_quote"] = [h["fact"] if w else h["sec_quote"] for h, w in zip(hv, web)]
    count = lambda xs: dict(sorted(pd.Series(xs, dtype=object).value_counts().items()))
    stats = {**{k: prov[k] for k in ("run_id", "kind", "reader", "file", "file_sha256", "summary_sha256", "statements",
                                     "statements_by_verdict", "decided_statements")},
             "rows": len(idx), "rows_other_mentions": len(idx) - direct,
             "rows_by_verdict": count([h["verdict"] for h in hv]), "rows_by_verdict_source": count([h["verdict_source"] for h in hv])}
    return out, stats


def init(df: pd.DataFrame) -> pd.DataFrame:
    """The `COLUMNS` and `DIR_COLUMNS`, empty, with `dir_verdict_source` = `xbrl` (the directional verdict of ADR-0027 is from XBRL)."""
    out = df.copy()
    for c in COLUMNS + DIR_COLUMNS:
        out[c] = pd.Series([None] * len(out), index=out.index, dtype=object)
    out["dir_verdict_source"] = "xbrl"
    return out


def check(df: pd.DataFrame, non_numeric_runs: tuple[str, ...] = ()) -> None:
    """Gates of `label_store_v5` on the final table (after withdrawals and splits). `non_numeric_runs`: the run ids of the M4-13 input,
    whose decided verdicts have the source `sec_filing_text` or `web`."""
    main = df["source_run"].notna() & df["verdict_xbrl"].notna()
    dirr = df["dir_verdict_xbrl"].notna()
    assert not (main & dirr).any(), "a row with a company_release verdict in both the main and the directional columns"
    assert df.loc[~main, ["verdict_xbrl", "reason_xbrl", "resolved_at_xbrl"]].isna().all().all()
    for m, v, xs in ((main, "verdict", "verdict_xbrl"), (dirr, "dir_verdict", "dir_verdict_xbrl")):
        r = df[m]
        assert r[xs].eq("indeterminate").all(), "a decided XBRL verdict replaced"
        assert (pd.to_datetime(r["t0_date"]).dt.date < splitmod.HELDOUT_START).all(), "a held-out row with a non-XBRL verdict"
        src = "verdict_source" if v == "verdict" else "dir_verdict_source"
        nn = r["source_run"].isin(non_numeric_runs) & r[src].isin(NON_NUMERIC_SOURCES) & r[v].isin(DECIDED)    # an M4-13 verdict
        assert (r[src].isin([SOURCE, "sec_filing_text"]) | nn).all() and r["source_run"].notna().all()
        assert (r[v].eq("withdrawn") | r[src].eq(SOURCE) | nn).all()
        rel = r[(r[src].eq(SOURCE) | nn) & r[v].ne("indeterminate")]
        ra = "resolved_at" if v == "verdict" else "dir_resolved_at"
        assert (pd.to_datetime(rel["t0_date"]) < pd.to_datetime(rel[ra])).all(), "a decided verdict from a source not after the claim"
    split_col = {"verdict_source": "split", "dir_verdict_source": "dir_split"}
    for src, sc in split_col.items():
        assert not (df[src].eq(SOURCE) & df[sc].eq("heldout")).any()
    assert df["dir_verdict_source"].isin(["xbrl", SOURCE, "sec_filing_text"]).all()
    assert df.loc[~dirr, ["dir_reason_xbrl", "dir_resolved_at_xbrl"]].isna().all().all()
    assert df.loc[~(main | dirr), ["source_run", *COLUMNS[4:]]].isna().all().all(), "evidence on a row without a non-XBRL verdict"
