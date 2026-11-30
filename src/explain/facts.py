"""The inputs of every explanation (M4-10.1/.7): one row per claim the API shows a probability for. The probability, its source,
the threshold and the notice come from the API's own functions on the serving bundle, so the explanation states the served numbers
byte for byte. It runs under the API stage's environment:

    BUNDLE_DIR=out/api_bundle uv run --project src/api python -m src.explain.facts --out <dir>/facts.jsonl

The bundle must be built without held-out claims (`INCLUDE_HELDOUT=0 deploy/cloudrun/deploy.sh bundle`); a bundle that holds any
claim issued from 2025-01-01 with a verdict is refused (AGENTS.md section 5: held-out data never enters this work).

**Track record (point in time, M4-10.1).** The company's and the other companies' scored claims of the same metric family and
horizon whose outcome was public (`fact_filed_date`, the label store's `resolved_at`) before the probability's `as_of`. Development
claims only. A scored claim is fulfilled, not fulfilled or withdrawn; only fulfilled counts as met, as in the ledger.

The claim's own verdict is never written: the explanation is about the probability at `as_of`.
"""
from __future__ import annotations

import argparse
import bisect
import json
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0, help="tests only: the first N claims")
    a = ap.parse_args(argv)
    from src.api import main as m                                  # noqa: PLC0415  (the API stage's environment)

    resolved = m._resolved()
    if not resolved:
        raise SystemExit("STOP: BUNDLE_DIR holds no claims")
    held = [r for r in resolved if (m._day(r["t0_date"]) or "") >= m.HELD_OUT_FROM and m._status(r) in m.SCORED_STATUSES]
    if held:
        raise SystemExit(f"STOP: the bundle holds {len(held)} scored held-out claims: build it with INCLUDE_HELDOUT=0")
    tickers = {c["cik"]: c["ticker_2015"] for c in m._companies()}
    meta = m._bundle_meta()

    # outcome days of scored development claims per (family, horizon), overall and per company, sorted for binary search
    allc: dict[tuple, list[tuple[str, int]]] = {}
    own: dict[tuple, list[tuple[str, int]]] = {}
    for r in resolved:
        if m._status(r) not in m.SCORED_STATUSES or (m._day(r["t0_date"]) or "9999") >= m.HELD_OUT_FROM:
            continue
        day = m._day(r["fact_filed_date"])
        if day is None:
            continue
        key = (r["metric_family"], m._horizon(r["target_period"]))
        ok = int(m._status(r) == "fulfilled")
        allc.setdefault(key, []).append((day, ok))
        own.setdefault(key + (r["cik"],), []).append((day, ok))

    def cum(items):
        items.sort()
        days, c, k = [], [0], 0
        for d, ok in items:
            days.append(d)
            k += ok
            c.append(k)
        return days, c

    allc = {k: cum(v) for k, v in allc.items()}
    own = {k: cum(v) for k, v in own.items()}

    def counts(table, key, cutoff):
        days, c = table.get(key, ([], [0]))
        n = bisect.bisect_left(days, cutoff)
        return c[n], n

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    n_rows, by_source = 0, {}
    with out.open("w") as fh:
        for r in resolved:
            prob, _reason = m._shown_probability(r, resolved)
            if prob is None:
                continue
            key = (r["metric_family"], m._horizon(r["target_period"]))
            cutoff = str(prob["as_of"])[:10]
            k_all, n_all = counts(allc, key, cutoff)
            k_own, n_own = counts(own, key + (r["cik"],), cutoff)
            dyn = m._dynamic_block(r) if prob["source"] == "dynamic" else None
            row = {
                "claim_id": r["proposition_id"], "cik": r["cik"], "company": tickers.get(r["cik"]) or r["cik"],
                "metric_family": r["metric_family"], "horizon": key[1], "target_period": r["target_period"],
                "claim_text": r["raw_span"], "accession": r["accession"], "sent_id": r["sent_id"],
                "filing_url": m._filing_url(r["cik"], r["accession"]), "t0": m._day(r["t0_date"]),
                "split": m._split(r), "threshold": m._guidance(r),
                "probability": {k: prob[k] for k in ("p_fulfilled", "interval", "source", "as_of")},
                "base_n": prob.get("n"), "model_version": prob.get("model_version"),
                "dynamic": None if dyn is None else {k: dyn.get(k) for k in ("horizon", "expected_release", "previous_as_of",
                                                                             "previous_p_fulfilled", "changes") if k in dyn},
                "first_issue_id": (dyn or {}).get("first_issue_id"),
                "track_record": {"before": cutoff, "company": m._rate(k_own, n_own),
                                 "peer": m._rate(k_all - k_own, n_all - n_own)},
                "notice": m._notice(),
            }
            fh.write(json.dumps(row, default=str) + "\n")
            n_rows += 1
            by_source[prob["source"]] = by_source.get(prob["source"], 0) + 1
            if a.limit and n_rows >= a.limit:
                break
    info = {"rows": n_rows, "by_source": by_source, "bundle": {k: meta.get(k) for k in ("label_run_id", "processed_run", "bundle_sha256")
                                                               if k in meta}, "data_version": m._versions().get("data_version")}
    out.with_suffix(".json").write_text(json.dumps(info, indent=2, default=str))
    print(json.dumps(info))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
