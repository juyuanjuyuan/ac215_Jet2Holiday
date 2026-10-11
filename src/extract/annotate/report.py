"""Agreement between readings, the reference set, and field accuracy of an extractor against it (M2-04.7, M2-05.5).

- Agreement (percent and Cohen's kappa) is computed only on items read independently by A and B. Kappa is undefined (None) when
  both readings use a single value throughout.
- References: the adjudicated reading where one exists, else the agreed reading of a double-read item, else the single reading.
- Accuracy of an extractor is per field of proposition 1, weighted by the manifest weight (pre-2025 candidate frame), with a
  95% percentile interval from a bootstrap over accessions (fixed seed). Prompt-development and untouched-audit rows are reported
  separately and never pooled.
"""
from __future__ import annotations

import random
from collections import Counter, defaultdict

from .fields import COMPARED
from .readings import first_labels

NONE = "(empty)"


def _v(x):
    return NONE if x is None else str(x)


def kappa(a: list, b: list) -> float | None:
    n = len(a)
    if n == 0:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return None if pe >= 1 else (po - pe) / (1 - pe)


def _boot(clusters: list[str], stat, samples: int, seed: int) -> list[float] | None:
    by = defaultdict(list)
    for i, c in enumerate(clusters):
        by[c].append(i)
    keys = sorted(by)
    if not keys:
        return None
    rng = random.Random(seed)
    vals = []
    for _ in range(samples):
        idx = [i for _ in keys for i in by[keys[rng.randrange(len(keys))]]]
        v = stat(idx)
        if v is not None:
            vals.append(v)
    if not vals:
        return None
    vals.sort()
    return [vals[int(0.025 * (len(vals) - 1))], vals[int(0.975 * (len(vals) - 1))]]


def agreement(readings: dict[str, dict], items: dict[str, dict], samples: int = 1000, seed: int = 20261010) -> dict:
    """readings: annotator -> {sent_id: propositions}. Uses items read by both A and B (any role except guideline_example)."""
    a, b = readings.get("A", {}), readings.get("B", {})
    both = sorted(s for s in set(a) & set(b) if items[s]["role"] != "guideline_example")
    out = {"n_items": len(both), "by_role": dict(Counter(items[s]["role"] for s in both)), "fields": {}}
    la = {s: first_labels(a[s]) for s in both}
    lb = {s: first_labels(b[s]) for s in both}
    acc = [items[s]["accession"] for s in both]
    for f in COMPARED:
        # fields below the forward-looking decision are compared where both readings say forward-looking
        keep = both if f == "is_forward_looking" else [s for s in both if la[s]["is_forward_looking"] == lb[s]["is_forward_looking"] == "yes"]
        xa, xb = [_v(la[s][f]) for s in keep], [_v(lb[s][f]) for s in keep]
        clusters = [items[s]["accession"] for s in keep]
        out["fields"][f] = {
            "n": len(keep),
            "agreement": sum(x == y for x, y in zip(xa, xb)) / len(keep) if keep else None,
            "kappa": kappa(xa, xb),
            "kappa_ci95": _boot(clusters, lambda idx: kappa([xa[i] for i in idx], [xb[i] for i in idx]), samples, seed) if keep else None,
        }
    out["accessions"] = len(set(acc))
    return out


def references(readings: dict[str, dict], items: dict[str, dict]) -> tuple[dict[str, dict], list[str]]:
    """sent_id -> {"propositions", "from"}; plus the double-read items that still need adjudication."""
    a, b, adj = readings.get("A", {}), readings.get("B", {}), readings.get("ADJ", {})
    out, pending = {}, []
    for s in sorted(set(a) | set(b) | set(adj)):
        if s in adj:
            out[s] = {"propositions": adj[s], "from": "adjudicated"}
        elif s in a and s in b:
            if first_labels(a[s]) == first_labels(b[s]):
                out[s] = {"propositions": a[s], "from": "agreed (A)"}
            else:
                pending.append(s)
        else:
            out[s] = {"propositions": a.get(s) or b.get(s), "from": "single " + ("A" if s in a else "B")}
    return out, pending


def record_labels(rec: dict) -> dict:
    """A schema-v0 record -> the compared label vocabulary (proposition 1 of a sentence)."""
    fls = "yes" if rec.get("is_forward_looking") else "no"
    if fls == "no":
        return {**{f: None for f in COMPARED}, "is_forward_looking": "no", "unscorable_reason": "not_forward_looking", "n_propositions": "0"}
    m, t, c, g = rec["metric"], rec["target_period"], rec["comparison"], rec["magnitude"]
    return {"is_forward_looking": fls, "metric_family": m["family"], "basis": m["basis"], "direction": rec["direction"],
            "target_period": t["label"], "target_period_kind": t["kind"], "comparison": c["type"], "base_period": c["base_period"],
            "magnitude_op": g["op"], "unit": g["unit"], "magnitude_source": g["source"], "conditionality": rec["conditionality"],
            "unscorable_reason": rec.get("unscorable_reason"), "n_propositions": None}


def score(predictions: dict[str, list[dict]], refs: dict[str, dict], items: dict[str, dict], roles: tuple[str, ...],
          samples: int = 1000, seed: int = 20261010) -> dict:
    """predictions: sent_id -> that extractor's schema-v0 records. Field accuracy on proposition 1 (n_propositions counts records)."""
    keep = sorted(s for s in refs if items[s]["role"] in roles)
    out = {"roles": list(roles), "n_items": len(keep), "missing_predictions": sorted(set(keep) - set(predictions)), "fields": {}}
    keep = [s for s in keep if s in predictions]
    pred = {}
    for s in keep:
        recs = sorted(predictions[s], key=lambda r: int(r["proposition_id"].split("#")[1]))
        p = record_labels(recs[0])
        p["n_propositions"] = str(sum(r["is_forward_looking"] for r in recs)) if p["is_forward_looking"] == "yes" else "0"
        pred[s] = p
    ref = {s: first_labels(refs[s]["propositions"]) for s in keep}
    for f in COMPARED:
        rows = keep if f == "is_forward_looking" else [s for s in keep if ref[s]["is_forward_looking"] == "yes"]
        w = [items[s]["weight"] for s in rows]
        hit = [_v(pred[s][f]) == _v(ref[s][f]) for s in rows]

        def stat(idx, w=w, hit=hit):
            tw = sum(w[i] for i in idx)
            return sum(w[i] for i in idx if hit[i]) / tw if tw else None

        out["fields"][f] = {"n": len(rows), "accuracy_unweighted": sum(hit) / len(rows) if rows else None,
                            "accuracy_weighted": stat(range(len(rows))) if rows else None,
                            "ci95_weighted": _boot([items[s]["accession"] for s in rows], stat, samples, seed) if rows else None}
    return out


def markdown(agree: dict, refs: dict, pending: list[str], items: dict[str, dict], manifest_sha: str) -> str:
    fmt = lambda x: "n/a" if x is None else f"{x:.2f}"
    lines = ["# M2-04 annotation report", "",
             f"Manifest sha256 `{manifest_sha}`. Generated by `python -m src.extract.annotate report`.",
             "Agreement and kappa use only items read independently by A and B; fields below `is_forward_looking` use the items both "
             "readings call forward-looking. Intervals: 95% percentile, bootstrap over accessions.", "",
             f"## Coverage", "", f"- references: {len(refs)} items ({dict(Counter(v['from'].split()[0] for v in refs.values()))})",
             f"- double-read items awaiting adjudication: {len(pending)}",
             f"- references by role: {dict(Counter(items[s]['role'] for s in refs))}", "",
             f"## Agreement between A and B ({agree['n_items']} items, {agree['accessions']} accessions; by role {agree['by_role']})", "",
             "| Field | n | Agreement | Cohen's kappa | 95% interval |", "|---|---|---|---|---|"]
    for f, v in agree["fields"].items():
        ci = v["kappa_ci95"]
        lines.append(f"| {f} | {v['n']} | {fmt(v['agreement'])} | {fmt(v['kappa'])} | {'n/a' if not ci else f'{ci[0]:.2f} - {ci[1]:.2f}'} |")
    lines += ["", "## Reference label distribution (proposition 1)", ""]
    labels = [first_labels(v["propositions"]) for v in refs.values()]
    for f in ("is_forward_looking", "metric_family", "basis", "direction", "target_period_kind", "comparison", "magnitude_source",
              "unscorable_reason", "n_propositions"):
        lines.append(f"- {f}: " + ", ".join(f"{k} {n}" for k, n in sorted(Counter(_v(l[f]) for l in labels).items())))
    return "\n".join(lines) + "\n"
