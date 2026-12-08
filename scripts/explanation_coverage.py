"""How many claims get M4-10's cached LLM explanation, and how many fall back to the template, in a serving bundle (M5-01.8).

Loads the API in-process on the bundle (no server, no network) and applies the API's own rule (`_explanation_ref`: the cached text is
served only while the API shows the probability it was written for: `p_fulfilled` to 4 decimals, `source` and `as_of`). Counts every
claim the API shows a probability for, and for each cached explanation that is not served, which part of the probability changed.

    uv run --project src/api python scripts/explanation_coverage.py out/api_bundle [--out docs/evidence/ms5/gke/explanations.md]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bundle", type=Path)
    ap.add_argument("--out", type=Path, help="write the table as Markdown here")
    a = ap.parse_args()
    os.environ["BUNDLE_DIR"] = str(a.bundle.resolve())
    os.environ.pop("DATA_VERSION_API", None)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import src.api.main as api   # noqa: E402  (BUNDLE_DIR must be set first)

    resolved = api._resolved() or []
    cached = api._explanations()
    kinds, by_source, mismatch, no_prob = Counter(), Counter(), Counter(), 0
    for r in resolved:
        prob, _ = api._shown_probability(r, resolved)
        if prob is None:
            no_prob += 1
            continue
        served = api._cached_explanation(r, prob) is not None
        kinds["llm" if served else "template"] += 1
        by_source[(prob["source"], "llm" if served else "template")] += 1
        e = cached.get(r["proposition_id"])
        if e is not None and not served:
            p = e["probability"]
            why = [k for k, same in (("source", p["source"] == prob["source"]), ("as_of", p["as_of"] == prob["as_of"]),
                                     ("p_fulfilled", round(p["p_fulfilled"], 4) == round(prob["p_fulfilled"], 4))) if not same]
            mismatch[" + ".join(why)] += 1
    meta = json.loads((a.bundle / "bundle.json").read_text())
    total = sum(kinds.values())
    lines = [
        "# Explanations served by the bundle (M5-01.8)", "",
        f"Bundle: `{meta['data_version']}`.", "",
        f"Explanations file: {json.dumps(meta.get('explanations', {}).get('input'))}; lines {meta.get('explanations', {}).get('lines')}, "
        f"kept in the bundle {meta.get('explanations', {}).get('kept')}, dropped {json.dumps(meta.get('explanations', {}).get('dropped'))}.", "",
        f"Claims the API shows a probability for: {total} (no probability shown: {no_prob} rows).", "",
        "| explanation served | claims | share |", "|---|---|---|",
        *[f"| {k} | {v} | {100 * v / total:.1f}% |" for k, v in sorted(kinds.items())], "",
        "| probability source | explanation | claims |", "|---|---|---|",
        *[f"| {s} | {k} | {v} |" for (s, k), v in sorted(by_source.items())], "",
        "Cached explanations not served, by what changed since they were written (the template is served instead):", "",
        "| changed | claims |", "|---|---|",
        *([f"| {k} | {v} |" for k, v in sorted(mismatch.items(), key=lambda x: -x[1])] or ["| none | 0 |"]), "",
    ]
    text = "\n".join(lines)
    print(text)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
