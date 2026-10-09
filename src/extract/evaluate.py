"""Scoring protocol for the extraction baselines (M2-05.1; written before any gold label exists).

Tasks, all on the annotation seed sentences that have a gold label:
  T1  forward-looking or not (binary, positive = forward-looking)        on every labelled sentence
  T2  metric family (revenue, gross_margin, capex, other, none)          on sentences whose gold label is forward-looking
  T3  direction (increase, decrease, flat, none)                         on sentences whose gold label is forward-looking

Weights. The seed set is a stratified sample of rule-flagged candidates with equal quotas per stratum (form, section,
in_scope_metric, pre_tier), so a sentence stands for available/quota sentences of its stratum (qc/seed_strata.json).
Pooled numbers are weighted by that; unweighted numbers and per-stratum counts are reported next to them.

Frame. Every seed sentence was flagged by the rules (`is_candidate_fls`). Precision and accuracy are therefore about the
candidate population only. Recall is "within the candidate frame": it says nothing about forward-looking sentences the
rules never flagged.

Intervals. 95% percentile intervals from a cluster bootstrap that resamples accessions (whole filings) with replacement,
with a fixed seed.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Callable

import numpy as np

FAMILIES = ("revenue", "gross_margin", "capex", "other", "none")
DIRECTIONS = ("increase", "decrease", "flat", "none")
FAMILY_ALIASES = {"gross margin": "gross_margin", "gross-margin": "gross_margin", "revenue_growth": "revenue", "revenues": "revenue",
                  "capital expenditure": "capex", "capital expenditures": "capex", "": "none"}


def stratum_key(sampling: dict) -> str:
    return f"{sampling['form']}|{sampling['section']}|{sampling['in_scope_metric']}|{sampling['pre_tier']}"


def weights_from_strata(strata: dict) -> dict[str, float]:
    """seed_strata.json -> {stratum key: available / quota}."""
    return {k: v["available"] / v["quota"] for k, v in strata["strata"].items() if v.get("quota")}


def _norm(value, allowed: tuple[str, ...], aliases: dict[str, str] | None = None) -> str | None:
    if value is None:
        return None
    v = str(value).strip().lower()
    v = (aliases or {}).get(v, v)
    if v not in allowed:
        raise ValueError(f"gold value {value!r} not in {allowed}")
    return v


def gold_from_annotation(annotation: dict | None) -> dict | None:
    """The seed-file annotation fields -> gold labels for T1-T3. None = not labelled. The one place that knows the label format
    (M2-04.2 may change it; change it here)."""
    if not annotation or annotation.get("is_forward_looking") is None:
        return None
    fls = annotation["is_forward_looking"]
    if isinstance(fls, str):
        fls = fls.strip().lower() in ("true", "yes", "1", "y")
    return {"is_forward_looking": bool(fls),
            "metric": _norm(annotation.get("metric"), FAMILIES, FAMILY_ALIASES),
            "direction": _norm(annotation.get("direction"), DIRECTIONS)}


def _wsum(w: np.ndarray, mask: np.ndarray) -> float:
    return float(w[mask].sum())


def classification_metrics(pred: list, gold: list, w: np.ndarray, classes: tuple) -> dict:
    """Weighted accuracy, per-class precision / recall-within-frame / F1, macro-F1 over classes present in gold or pred."""
    p, g = np.array(pred, dtype=object), np.array(gold, dtype=object)
    total = w.sum()
    out = {"n": int(len(p)), "weight": float(total), "accuracy": _wsum(w, p == g) / total if total else float("nan"), "per_class": {}}
    f1s = []
    for c in classes:
        tp, pp, gp = _wsum(w, (p == c) & (g == c)), _wsum(w, p == c), _wsum(w, g == c)
        if pp == 0 and gp == 0:
            continue
        prec = tp / pp if pp else float("nan")
        rec = tp / gp if gp else float("nan")
        f1 = 2 * prec * rec / (prec + rec) if pp and gp and (prec + rec) else 0.0
        out["per_class"][str(c)] = {"precision": prec, "recall_within_frame": rec, "f1": f1,
                                    "n_pred": int((p == c).sum()), "n_gold": int((g == c).sum())}
        f1s.append(f1)
    out["macro_f1"] = float(np.mean(f1s)) if f1s else float("nan")
    return out


COUNT_KEYS = {"n", "n_pred", "n_gold", "weight"}  # counts, not statistics: no interval


def _flat(d: dict, prefix: str = "") -> dict[str, float]:
    out = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(_flat(v, key + "."))
        elif isinstance(v, (int, float)) and not isinstance(v, bool) and k not in COUNT_KEYS:
            out[key] = float(v)
    return out


def cluster_bootstrap(clusters: list[str], stat: Callable[[np.ndarray], dict], samples: int, seed: int, ci: float = 0.95) -> dict:
    """Percentile intervals for every numeric leaf of stat(indices), resampling clusters with replacement."""
    by_c = defaultdict(list)
    for i, c in enumerate(clusters):
        by_c[c].append(i)
    keys = sorted(by_c)
    rng = np.random.default_rng(seed)
    draws = defaultdict(list)
    for _ in range(samples):
        pick = rng.integers(0, len(keys), len(keys))
        idx = np.fromiter((i for k in pick for i in by_c[keys[k]]), dtype=int)
        for k, v in _flat(stat(idx)).items():
            if v == v:  # skip NaN draws (a class absent from the resample)
                draws[k].append(v)
    lo, hi = (1 - ci) / 2, 1 - (1 - ci) / 2
    return {k: [float(np.quantile(v, lo)), float(np.quantile(v, hi)), len(v)] for k, v in sorted(draws.items())}


def score(predictions: dict[str, dict], seed_rows: list[dict], weights: dict[str, float], samples: int = 1000, seed: int = 0,
          ci: float = 0.95) -> dict:
    """predictions: sent_id -> schema-v0 record. seed_rows: the seed records (sent_id, accession, sampling, annotation)."""
    labelled = []
    for r in seed_rows:
        g = gold_from_annotation(r.get("annotation"))
        if g is not None and r["sent_id"] in predictions:
            labelled.append((r, g, predictions[r["sent_id"]]))
    result = {"n_seed": len(seed_rows), "n_labelled": len(labelled), "frame": "rule-flagged candidates (is_candidate_fls); no population recall",
              "weighting": "available/quota per stratum (form|section|in_scope_metric|pre_tier)", "tasks": {}}
    if not labelled:
        result["note"] = "no gold labels yet (M2-04): nothing scored"
        return result

    tasks = {
        "T1_forward_looking": (lambda r, g, p: True, lambda g: g["is_forward_looking"], lambda p: p["is_forward_looking"], (True, False)),
        "T2_metric_family": (lambda r, g, p: g["is_forward_looking"] and g["metric"] is not None, lambda g: g["metric"],
                             lambda p: p["metric"]["family"], FAMILIES),
        "T3_direction": (lambda r, g, p: g["is_forward_looking"] and g["direction"] is not None, lambda g: g["direction"],
                         lambda p: p["direction"], DIRECTIONS),
    }
    for name, (keep, gget, pget, classes) in tasks.items():
        rows = [(r, g, p) for r, g, p in labelled if keep(r, g, p)]
        if not rows:
            result["tasks"][name] = {"n": 0}
            continue
        pred = [pget(p) for _, _, p in rows]
        gold = [gget(g) for _, g, _ in rows]
        w = np.array([weights[stratum_key(r["sampling"])] for r, _, _ in rows], dtype=float)
        ones = np.ones(len(rows))

        def stat(idx, pred=pred, gold=gold, w=w, classes=classes):
            return classification_metrics([pred[i] for i in idx], [gold[i] for i in idx], w[idx], classes)

        per_stratum = defaultdict(lambda: [0, 0])
        for (r, _, _), pr, go in zip(rows, pred, gold):
            s = per_stratum[stratum_key(r["sampling"])]
            s[0] += 1
            s[1] += int(pr == go)
        result["tasks"][name] = {
            "weighted": classification_metrics(pred, gold, w, classes),
            "unweighted": classification_metrics(pred, gold, ones, classes),
            "ci_weighted": cluster_bootstrap([r["accession"] for r, _, _ in rows], stat, samples, seed, ci),
            "per_stratum": {k: {"n": v[0], "correct": v[1]} for k, v in sorted(per_stratum.items())},
        }
    return result
