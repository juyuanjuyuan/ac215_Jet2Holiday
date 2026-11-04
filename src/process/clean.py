"""Stage A (file level): raw 10-K / 10-Q primary documents and 8-K full submissions -> cleaned text + block index.

Per filing this writes
  text/<cik>/<accession>.txt                       cleaned UTF-8 text, one block (paragraph or table row) per line
  _work/blocks/<cik>/<accession>.npz               block offsets / kinds (scratch, read by the sentence stage)
and returns a flat dict of cleaning facts (merged with metadata and t0 in filings.py).

10-K / 10-Q : strip the SGML <DOCUMENT> shell, strip the SEC-CDN injected <script> (F7), HTML -> blocks,
              locate the MD&A (mdna.py).
8-K         : parse every <DOCUMENT>; the release is EX-99.* > EX-1 > the 8-K body; images / ZIP / XML / EX-101 are
              dropped without decoding.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

from . import sgml
from .common import CACHE, EIGHT_K_TYPES, SOURCE_TYPES, RunDir, form_of, save_blocks, sha256_bytes
from .htmltext import Block, blocks_to_text, html_to_blocks, looks_like_html, plain_to_blocks
from .mdna import locate_mdna

_SCRIPT_ANY = re.compile(r"<script\b", re.I)
_IMG_TAG = re.compile(rb"<img\b", re.I)


def build_tasks(inventory: list[dict]) -> tuple[list[dict], list[dict]]:
    """Filing objects under raw/edgar/ -> tasks; anything else under raw/edgar/ -> rejects (never silent)."""
    tasks, rejects = [], []
    for r in inventory:
        parts = r["name"].split("/")
        if parts[:2] != ["raw", "edgar"]:
            continue
        md = r["metadata"]
        base = {"object": r["name"], "cik": md.get("cik") or (parts[2] if len(parts) > 2 else ""),
                "accession": md.get("accession") or (parts[3] if len(parts) > 3 else "")}
        if md.get("source_type") not in SOURCE_TYPES:
            rejects.append({**base, "reason": f"unsupported_source_type:{md.get('source_type')}"})
            continue
        if not md.get("accession") or not md.get("filing_date") or not md.get("published_at"):
            rejects.append({**base, "reason": "missing_required_metadata"})
            continue
        tasks.append({
            "object": r["name"], "size": r["size"], "generation": r["generation"], "sha256": r["sha256"],
            "cik": md["cik"], "accession": md["accession"], "source_type": md["source_type"],
            "form": form_of(md),
        })
    return tasks, rejects


def _write_outputs(run_root: str, cik: str, accession: str, blocks: list[Block]) -> tuple[str, str, int, list[Block]]:
    run = Path(run_root)
    text, starts, _ends = blocks_to_text(blocks)
    tdir = run / "text" / cik
    tdir.mkdir(parents=True, exist_ok=True)
    tpath = tdir / f"{accession}.txt"
    data = text.encode("utf-8")
    tpath.write_bytes(data)
    save_blocks(run / "_work" / "blocks" / cik / f"{accession}.npz", starts,
                [b.kind for b in blocks], [b.table_id for b in blocks], [b.doc for b in blocks], len(text))
    return f"text/{cik}/{accession}.txt", sha256_bytes(data), len(text), blocks


def _clean_periodic(b: bytes, form: str) -> tuple[dict, list[Block]]:
    s = sgml.decode_bytes(b)
    s, had_shell, shell_type = sgml.strip_sgml_shell(s)
    s, n_cdn = sgml.strip_cdn_script(s)
    residual_cdn = len(sgml.CDN_SCRIPT_RE.findall(s))
    blocks = html_to_blocks(s)
    text, starts, ends = blocks_to_text(blocks)
    res = locate_mdna(blocks, starts, ends, form)
    info = {
        "has_sgml_shell": had_shell, "shell_type": shell_type,
        "n_cdn_scripts": n_cdn, "script_stripped": n_cdn > 0, "n_residual_cdn_scripts": residual_cdn,
        "n_other_script_tags": len(_SCRIPT_ANY.findall(s)),
        "cleaned_sha256": sha256_bytes(s.encode("utf-8")),
        "mdna_method": res.method, "mdna_char_start": res.char_start, "mdna_char_end": res.char_end,
        "mdna_char_len": res.char_len, "mdna_flag": res.flag or None, "cover_reduced_disclosure": res.cover_reduced,
        "mdna_note": res.note or None,
        "source_used": None, "source_doc_types": None, "n_docs_total": None, "n_docs_used": None, "dropped_types": None,
        "hdr_acceptance_datetime": None, "hdr_items": None,
    }
    return info, blocks


def _clean_8k(b: bytes) -> tuple[dict, list[Block]]:
    sub = sgml.parse_submission(b)
    klass = [(d, sgml.classify_doc_type(d.type)) for d in sub.docs]
    ex99 = [d for d, k in klass if k == "ex99"]
    ex1 = [d for d, k in klass if k == "ex1"]
    main = [d for d, k in klass if k == "main"]
    if ex99:
        used, source = ex99, "ex99"
    elif ex1:
        used, source = ex1, "ex1"
    elif main:
        used, source = main, "body_only"
    else:
        raise ValueError("no_text_source: no EX-99 / EX-1 / 8-K document in the submission")
    blocks: list[Block] = []
    payload_hash = []
    for i, d in enumerate(used):
        payload = b[d.start:d.end]
        payload_hash.append(sha256_bytes(payload))
        s = sgml.decode_bytes(payload)
        blocks += html_to_blocks(s, doc=i) if looks_like_html(s) else plain_to_blocks(s, doc=i)
    used_ids = {id(d) for d in used}
    dropped = Counter(re.sub(r"^(EX-101)\..*$", r"\1.*", d.type) for d in sub.docs if id(d) not in used_ids)
    info = {
        "has_sgml_shell": None, "shell_type": None, "n_cdn_scripts": None, "script_stripped": None,
        "n_residual_cdn_scripts": None, "n_other_script_tags": None,
        "cleaned_sha256": sha256_bytes("|".join(payload_hash).encode()),
        "mdna_method": None, "mdna_char_start": None, "mdna_char_end": None, "mdna_char_len": None,
        "mdna_flag": None, "cover_reduced_disclosure": None, "mdna_note": None,
        "source_used": source, "source_doc_types": json.dumps([d.type for d in used]),
        "n_docs_total": sub.n_docs, "n_docs_used": len(used), "dropped_types": json.dumps(dict(sorted(dropped.items()))),
        "hdr_acceptance_datetime": sub.header.get("ACCEPTANCE-DATETIME"),
        "hdr_items": json.dumps(sub.items),
        # a release made only of pictures (FMBI, FWRD: EX-99.1 is <img> tags over JPG slides) has no text but is a real filing
        "release_n_images": sum(len(_IMG_TAG.findall(b[d.start:d.end])) for d in used),
    }
    return info, blocks


def clean_one(task: dict) -> dict:
    """Worker. Returns a result dict with ok=True and the cleaning facts, or ok=False and a reason."""
    try:
        b = (CACHE / task["object"]).read_bytes()
        if task["source_type"] in EIGHT_K_TYPES:
            info, blocks = _clean_8k(b)
        else:
            info, blocks = _clean_periodic(b, task["form"])
        if not blocks and not info.get("release_n_images"):
            raise ValueError("empty_text: no visible text after cleaning")
        # an image-only 8-K release stays a filing (with an empty text file) so it matches the audit's tables; filings.build puts it
        # out of scope (n_chars 0)
        tpath, tsha, nchars, blocks = _write_outputs(task["run_root"], task["cik"], task["accession"], blocks)
        info.update({
            "text_path": tpath, "text_sha256": tsha, "n_chars": nchars, "n_blocks": len(blocks),
            "n_table_blocks": sum(1 for x in blocks if x.kind == "table"),
        })
        return {"ok": True, "cik": task["cik"], "accession": task["accession"], "object": task["object"], **info}
    except Exception as e:  # noqa: BLE001 - becomes a reject row with the reason
        return {"ok": False, "cik": task["cik"], "accession": task["accession"], "object": task["object"],
                "reason": f"{type(e).__name__}: {e}"}


def run_clean(run: RunDir, inventory: list[dict], workers: int = 10, log=print) -> tuple[list[dict], list[dict]]:
    tasks, rejects = build_tasks(inventory)
    for t in tasks:
        t["run_root"] = str(run.root)
    tasks.sort(key=lambda t: -t["size"])  # big files first: better load balance
    log(f"clean: {len(tasks)} filing objects, {len(rejects)} unsupported/ill-formed objects")
    results: list[dict] = []
    with Pool(workers) as pool:
        for i, r in enumerate(pool.imap_unordered(clean_one, tasks, chunksize=4), 1):
            results.append(r)
            if i % 500 == 0:
                log(f"  cleaned {i}/{len(tasks)}")
    ok = sorted((r for r in results if r["ok"]), key=lambda r: (r["cik"], r["accession"]))
    bad = [r for r in results if not r["ok"]]
    rejects += [{"object": r["object"], "cik": r["cik"], "accession": r["accession"], "reason": r["reason"]} for r in bad]
    return ok, rejects


def stripped_content(b: bytes) -> tuple[str, bool, int]:
    """The cleaned_sha256 basis for a 10-K / 10-Q primary document: decoded, SGML shell removed, injected CDN script
    removed. Used by the pilot/ vs raw/ comparison (D2) so both sides go through exactly the same function."""
    s = sgml.decode_bytes(b)
    s, had_shell, _ = sgml.strip_sgml_shell(s)
    s, n = sgml.strip_cdn_script(s)
    return s, had_shell, n
