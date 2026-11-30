"""The template explanation (M4-10.4): deterministic text from the same inputs the LLM gets. It is the baseline arm and the fallback
when an LLM text fails a validator twice. It needs no LLM. Every number in it comes from the facts, so it passes `validate.check`
(a test checks that)."""
from __future__ import annotations


def pct(x: float | None) -> str:
    return "n/a" if x is None else f"{round(100 * x)}%"


def rate_text(r: dict, who: str, family: str) -> str:
    if not r["n"]:
        return f"{who} had no scored {family} claim for this horizon"
    return f"{who} met {r['k']} of {r['n']} scored {family} claims for this horizon ({pct(r['rate'])})"


def text(f: dict) -> str:
    p = f["probability"]
    fam = (f.get("metric_family") or "metric").replace("_", " ")
    name = f.get("company") or f["cik"]
    if p["source"] == "dynamic":
        where = f"the frozen B2p model's estimate from information public by {p['as_of']}"
    else:
        where = (f"the share of development {fam} claims met among those whose outcome was public before {p['as_of']} "
                 f"(n = {f.get('base_n')})")
    parts = [f"Probability that the guidance is met: {pct(p['p_fulfilled'])}, from {where}."]
    drivers = [d for d in f.get("drivers") or [] if d.get("listed", True)]
    if drivers:
        up = [d["label"] for d in drivers if d["sign"] == "raises"]
        down = [d["label"] for d in drivers if d["sign"] == "lowers"]
        if up:
            parts.append("Compared with a typical claim, it is raised by " + "; ".join(up) + ".")
        if down:
            parts.append("It is lowered by " + "; ".join(down) + ".")
    tr = f["track_record"]
    parts.append(f"Before {tr['before']}, " + rate_text(tr["company"], name, fam) + "; " +
                 rate_text(tr["peer"], "other companies", fam) + ".")
    parts.append("Each rate is shown with its sample size, not as a company score.")
    return " ".join(parts)
