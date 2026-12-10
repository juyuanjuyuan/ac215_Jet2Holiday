"""M4-02.3: the one entry point that reads held-out rows for the final evaluation (AGENTS.md section 5; plan M4-02; protocol
docs/experiments/ms4-heldout-protocol.md, machine-readable part src/eval/config/ms4_heldout.yaml).

    uv run --project src/eval python -m src.eval.heldout check --protocol src/eval/config/ms4_heldout.yaml
    uv run --project src/eval python -m src.eval.heldout run --protocol src/eval/config/ms4_heldout.yaml --candidate <id> \\
        --candidate-dir <dir with the candidate's artifacts> --labels <labels.parquet> --out docs/evidence/ms4/heldout/<id>/

`check` reads no held-out row: it lists what the protocol still lacks before a run. `run` refuses (exit 2, nothing read) unless
  1. the protocol is `frozen`, every freeze field is filled, and the YAML file and its document are committed and unchanged locally;
  2. the code paths it names (less the protocol file and its document) are unchanged between its frozen commit and HEAD, and not
     modified in the working tree;
  3. the label file and every artifact of the candidate match the sha256 recorded in the protocol;
  4. the ledger holds fewer attempts for the candidate than 1 plus its approved reruns (`reruns` in the protocol).
Then it reserves the attempt create-only in the ledger (`attempt_<n>.start.json`), so the attempt counts even if the run fails, reads
the held-out rows once through `split.read_split(..., final_evaluation=True)` (which logs the read), checks that the access log grew by
exactly one line, sorts the rows into `scored`, `indeterminate`, `after_cutoff` (the prospective set, ADR-0036) and `out_of_scope`,
calls the candidate's scorer and writes the run record to `--out` and, create-only, as `attempt_<n>.result.json` to the ledger.
The command takes no option that changes what is computed: everything comes from the frozen protocol (no selection after access).

Two optional protocol fields serve a later evaluation window (M5-05, ADR-0036): `outcome_after` (rows whose outcome became public on or
before it form the group `before_window`, an earlier protocol's rows, counted and never scored again) and `training_labels` (the label run
the candidates were trained on, when the evaluation label run is a newer one: `--training-labels`, checked against its sha256, is what the
scorers' preflights compare with the models' run records and where they read development rows). Without them nothing changes.

Scorers are registered by `kind` (`all_scorers()`). `manifest` (M4-02.2) writes the held-out rows' identity, dates and group, never a
verdict or a realized value; `prospective_manifest` (`src/eval/prospective.py`, M5-04.7) does the same for the prospective set. `quantile_model` (`src/eval/candidates.py`, M4-02.6/.7/.8) scores a frozen t0 value model with the
baselines B1-B4 and the early LLM score on the same claims. A scorer's `preflight` runs after the hash checks and before the
reservation, so an input that is missing or differs from the training run's is refused without spending the attempt.

    uv run --project src/eval python -m src.eval.heldout preflight --protocol src/eval/config/ms4_heldout.yaml --candidate <id> \\
        --candidate-dir <dir> --labels <labels.parquet>
rehearses those pre-run checks without the frozen-status and git checks (usable before the freeze), reads no held-out row, writes
nothing, and prints the sha256 of the labels and of every file in the candidate directory, to fill the protocol at the freeze.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import pandas as pd
import yaml

from src.resolve import split

DECISION = "M4-02"                                   # the plan that allows this file to read held-out rows (tests/resolve/test_split.py)
FREEZE_FIELDS = ("frozen_at", "code.commit", "labels.label_run_id", "labels.sha256", "outcome_cutoff")
KEY_COLUMNS = ["proposition_id", "cik", "metric_family", "quantity", "company_group", "inclusion_prob"]
GROUPS = ("scored", "indeterminate", "after_cutoff", "out_of_scope")
WINDOW_GROUPS = (*GROUPS[:3], "before_window", GROUPS[3])   # with `outcome_after`
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
ATTEMPT = re.compile(r"^attempt_(\d+)\.start\.json$")
NO_ARTIFACT_KINDS = ("manifest", "prospective_manifest", "selection_tables")   # kinds that read no candidate file


class Refused(Exception):
    """A guard failed before any held-out row was read."""


class LedgerConflict(Exception):
    """A create-only ledger write found the object already there."""


# ---- protocol ----------------------------------------------------------------------------------------------------------------------

def load_protocol(path: str | Path) -> dict:
    P = yaml.safe_load(Path(path).read_text())
    if not isinstance(P, dict) or not ID.match(str(P.get("protocol_id", ""))):
        raise Refused(f"{path}: no valid protocol_id")
    return P


def _get(P: dict, dotted: str):
    v = P
    for k in dotted.split("."):
        v = v.get(k) if isinstance(v, dict) else None
    return v


def missing_fields(P: dict) -> list[str]:
    """Freeze fields that are still empty, and candidate entries that are incomplete."""
    miss = [f for f in FREEZE_FIELDS if _get(P, f) in (None, "")]
    cands = P.get("candidates") or {}
    if not cands:
        miss.append("candidates")
    for cid, c in cands.items():
        if not ID.match(str(cid)):
            miss.append(f"candidates.{cid} (invalid id)")
        elif not isinstance(c, dict) or not c.get("kind"):
            miss.append(f"candidates.{cid}.kind")
        elif c["kind"] not in NO_ARTIFACT_KINDS and not c.get("artifacts"):
            miss.append(f"candidates.{cid}.artifacts")
        else:
            miss += [f"candidates.{cid}.artifacts.{rel}" for rel, h in (c.get("artifacts") or {}).items() if not h]
    for f in ("code.paths", "ledger", "doc"):
        if not _get(P, f):
            miss.append(f)
    if "outcome_after" in P:
        if P["outcome_after"] in (None, ""):
            miss.append("outcome_after")
        elif P.get("outcome_cutoff") not in (None, "") and pd.Timestamp(P["outcome_after"]) >= pd.Timestamp(P["outcome_cutoff"]):
            miss.append("outcome_after (not before outcome_cutoff)")
    if "training_labels" in P:
        miss += [f"training_labels.{k}" for k in ("label_run_id", "sha256") if (P["training_labels"] or {}).get(k) in (None, "")]
    return miss


def training_sha256(P: dict) -> str:
    """The sha256 of the label file the candidates were trained on: `training_labels` when the protocol evaluates on a newer label run,
    else `labels`."""
    return (P.get("training_labels") or P["labels"])["sha256"]


# ---- git ---------------------------------------------------------------------------------------------------------------------------

def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def repo_root(path: str | Path) -> Path:
    r = _git(Path(path).resolve().parent, "rev-parse", "--show-toplevel")
    if r.returncode != 0:
        raise Refused(f"{path} is not inside a git repository")
    return Path(r.stdout.strip()).resolve()


def git_state(repo: Path, protocol_path: Path, P: dict) -> dict:
    """The committed state the run is evaluated at; raises Refused if the protocol or the code is not as frozen."""
    try:
        proto = protocol_path.resolve().relative_to(repo)
    except ValueError as e:
        raise Refused(f"{protocol_path} is not inside {repo}") from e
    doc = Path(P.get("doc") or "")
    if not (repo / doc).is_file():
        raise Refused(f"protocol document {doc} does not exist")
    for f in (proto, doc):
        if _git(repo, "ls-files", "--error-unmatch", str(f)).returncode != 0:
            raise Refused(f"{f} is not committed")
    paths = [str(p) for p in P["code"]["paths"]]
    dirty = _git(repo, "status", "--porcelain", "--", str(proto), str(doc), *paths).stdout.strip()
    if dirty:
        raise Refused("uncommitted changes in the protocol or the frozen code paths:\n" + dirty)
    commit = str(P["code"]["commit"])
    if _git(repo, "cat-file", "-e", f"{commit}^{{commit}}").returncode != 0:
        raise Refused(f"frozen code commit {commit} is not in this repository")
    # the protocol and its document are committed after the frozen code, so they are not part of the code comparison
    spec = [*paths, f":(exclude){proto}", f":(exclude){doc}"]
    d = _git(repo, "diff", "--quiet", commit, "HEAD", "--", *spec)
    if d.returncode == 1:
        changed = _git(repo, "diff", "--name-only", commit, "HEAD", "--", *spec).stdout.split()
        raise Refused(f"frozen code paths changed since {commit}: {changed}")
    if d.returncode != 0:
        raise Refused(f"cannot compare HEAD with {commit}: {d.stderr.strip()[:300]}")
    proto_commit, _, proto_time = _git(repo, "log", "-1", "--format=%H%x09%cI", "--", str(proto)).stdout.strip().partition("\t")
    return {"head": _git(repo, "rev-parse", "HEAD").stdout.strip(), "frozen_code_commit": commit, "code_paths": paths,
            "protocol_commit": proto_commit, "protocol_committed_at": proto_time}


# ---- hashes ------------------------------------------------------------------------------------------------------------------------

def sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_artifacts(candidate_dir: Path | None, artifacts: dict) -> dict:
    """sha256 of every artifact the protocol lists for the candidate; raises Refused on a missing file or a mismatch."""
    if not artifacts:
        return {}
    if candidate_dir is None:
        raise Refused("the candidate has artifacts: pass --candidate-dir")
    base = Path(candidate_dir).resolve()
    seen = {}
    for rel, want in artifacts.items():
        f = (base / rel).resolve()
        if base not in f.parents:
            raise Refused(f"artifact path {rel} leaves --candidate-dir")
        if not f.is_file():
            raise Refused(f"artifact {rel} not found in {base}")
        got = sha256(f)
        if got != want:
            raise Refused(f"artifact {rel}: sha256 {got} differs from the frozen {want}")
        seen[rel] = got
    return seen


# ---- ledger ------------------------------------------------------------------------------------------------------------------------

class LocalLedger:
    """Ledger in a directory (tests, dry rehearsals). Create-only through open(..., 'x')."""

    def __init__(self, root: str | Path):
        self.root = Path(root)

    def location(self, pid: str, cand: str) -> str:
        return str(self.root / pid / cand) + "/"

    def names(self, pid: str, cand: str) -> list[str]:
        d = self.root / pid / cand
        return sorted(p.name for p in d.iterdir()) if d.is_dir() else []

    def create(self, pid: str, cand: str, name: str, record: dict) -> str:
        d = self.root / pid / cand
        d.mkdir(parents=True, exist_ok=True)
        try:
            with open(d / name, "x") as f:
                f.write(json.dumps(record, indent=1, default=str) + "\n")
        except FileExistsError as e:
            raise LedgerConflict(str(d / name)) from e
        return str(d / name)


class GcsLedger:
    """Ledger under a bucket prefix: `gcloud storage cp --if-generation-match=0` creates an object only if none exists."""

    def __init__(self, prefix: str, runner: Callable[[list[str]], subprocess.CompletedProcess] | None = None):
        self.prefix = prefix if prefix.endswith("/") else prefix + "/"
        self.run = runner or (lambda cmd: subprocess.run(cmd, capture_output=True, text=True))

    def location(self, pid: str, cand: str) -> str:
        return f"{self.prefix}{pid}/{cand}/"

    def names(self, pid: str, cand: str) -> list[str]:
        r = self.run(["gcloud", "storage", "ls", self.location(pid, cand)])
        if r.returncode == 0:
            return sorted(line.rstrip("/").rsplit("/", 1)[-1] for line in r.stdout.split() if line.strip())
        if "matched no objects" in (r.stderr or ""):
            return []
        raise Refused(f"cannot list the ledger {self.location(pid, cand)}: {(r.stderr or '').strip()[:300]}")

    def create(self, pid: str, cand: str, name: str, record: dict) -> str:
        dest = self.location(pid, cand) + name
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            f.write(json.dumps(record, indent=1, default=str) + "\n")
        try:
            r = self.run(["gcloud", "storage", "cp", "--if-generation-match=0", f.name, dest])
        finally:
            Path(f.name).unlink(missing_ok=True)
        if r.returncode == 0:
            return dest
        err = r.stderr or ""
        if "412" in err or "recondition" in err:
            raise LedgerConflict(dest)
        raise RuntimeError(f"ledger write {dest} failed: {err.strip()[:300]}")


def ledger_for(location: str, repo: Path):
    if str(location).startswith("gs://"):
        return GcsLedger(str(location))
    p = Path(location)
    return LocalLedger(p if p.is_absolute() else repo / p)


def attempts(names: list[str]) -> list[int]:
    return sorted(int(m.group(1)) for n in names if (m := ATTEMPT.match(n)))


# ---- rows --------------------------------------------------------------------------------------------------------------------------

def partition(rows: pd.DataFrame, P: dict) -> pd.DataFrame:
    """A copy of the held-out rows with `eval_group`: out_of_scope (family or quantity not scored), after_cutoff (outcome public after
    the cut-off: the prospective set), indeterminate (a resolver reason is set), else scored."""
    claims = P.get("claims") or {}
    out = rows.copy()
    in_scope = pd.Series(True, index=out.index)
    if claims.get("metric_family"):
        in_scope &= out["metric_family"].eq(claims["metric_family"])
    if claims.get("quantities"):
        in_scope &= out["quantity"].isin(claims["quantities"])
    resolved = pd.to_datetime(out["resolved_at"], errors="coerce")
    late = resolved.notna() & (resolved > pd.Timestamp(P["outcome_cutoff"]))
    unresolved = out["reason"].notna()
    out["eval_group"] = "scored"
    out.loc[unresolved, "eval_group"] = "indeterminate"
    out.loc[late, "eval_group"] = "after_cutoff"
    if P.get("outcome_after") not in (None, ""):
        out.loc[resolved.notna() & (resolved <= pd.Timestamp(P["outcome_after"])), "eval_group"] = "before_window"
    out.loc[~in_scope, "eval_group"] = "out_of_scope"
    return out


def in_window(rows: pd.DataFrame, P: dict) -> pd.Series:
    """Rows whose outcome became public after `outcome_after` (if set) and on or before `outcome_cutoff`, whatever their claim scope."""
    resolved = pd.to_datetime(rows["resolved_at"], errors="coerce")
    w = resolved.notna() & (resolved <= pd.Timestamp(P["outcome_cutoff"]))
    if P.get("outcome_after") not in (None, ""):
        w &= resolved > pd.Timestamp(P["outcome_after"])
    return w


def ids_sha256(ids) -> str:
    """sha256 of the sorted distinct proposition ids, one per line: the identity of a claim set, comparable between runs."""
    return hashlib.sha256("\n".join(sorted({str(i) for i in ids})).encode()).hexdigest()


def window_record(rows: pd.DataFrame, P: dict) -> dict:
    """With `outcome_after`: the window's dates and the identity of its rows (all of them, and the scored ones), so that every attempt
    of the protocol can be checked against the frozen prospective manifest."""
    w = in_window(rows, P)
    return {"outcome_after": str(P["outcome_after"]), "outcome_cutoff": str(P["outcome_cutoff"]),
            "rows_in_window": int(w.sum()), "window_ids_sha256": ids_sha256(rows.loc[w, "proposition_id"]),
            "scored_ids_sha256": ids_sha256(rows.loc[rows.eval_group == "scored", "proposition_id"])}


def counts(rows: pd.DataFrame, window: bool = False) -> dict:
    groups = WINDOW_GROUPS if window else GROUPS
    by = {g: int((rows.eval_group == g).sum()) for g in groups}
    return {
        "heldout_rows": int(len(rows)), "by_group": by,
        "by_group_and_quantity": {g: rows[rows.eval_group == g].quantity.value_counts().sort_index().to_dict() for g in groups},
        "by_group_and_company_group": {g: rows[rows.eval_group == g].company_group.value_counts().sort_index().to_dict() for g in groups},
        "indeterminate_by_reason": rows[rows.eval_group == "indeterminate"].reason.value_counts().sort_index().to_dict(),
    }


# ---- scorers -----------------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Context:
    protocol: dict
    candidate_id: str
    candidate: dict
    candidate_dir: Path | None
    labels: Path
    repo: Path | None = None
    prepared: object = None         # what the scorer's preflight returned as "state" (no held-out row in it)
    training_labels: Path | None = None   # the candidates' training label file, when the protocol has `training_labels`


def development_labels(ctx: Context) -> Path:
    """Where a scorer reads development rows (track records, base rates): the training label file if the protocol names one."""
    return ctx.training_labels or ctx.labels


@dataclass(frozen=True)
class Scorer:
    columns: list[str] | None       # label columns needed besides KEY_COLUMNS (None = all); read_split adds t0, resolved_at and reason
    score: Callable[[pd.DataFrame, Context], dict]   # -> {"metrics": {...}, "tables": {name: DataFrame}}
    # Runs after the hash checks and BEFORE the ledger reservation, so a missing input or an unusable artifact is refused without
    # spending the attempt. It must read no held-out row. -> {"record": {... written to the run record}, "state": <passed to score>}
    preflight: Callable[[Context], dict] | None = None


MANIFEST_COLUMNS = ["proposition_id", "cik", "accession", "metric_family", "quantity", "target_label", "company_group", "inclusion_prob",
                    "t0_date", "resolved_at", "reason", "eval_group"]


def _manifest(rows: pd.DataFrame, ctx: Context) -> dict:
    tab = rows[[c for c in MANIFEST_COLUMNS if c in rows]].sort_values(["t0_date", "proposition_id"]).reset_index(drop=True)
    return {"metrics": {"rows": int(len(tab))}, "tables": {"manifest": tab}}


SCORERS: dict[str, Scorer] = {
    "manifest": Scorer(columns=["accession", "target_label"], score=_manifest),    # M4-02.2: no verdict, no realized value
}


def all_scorers() -> dict[str, Scorer]:
    """SCORERS plus the candidate scorers of `src/eval/candidates.py` (M4-02.6/.7/.8), `src/eval/dynamic_scorers.py` (protocol row B2,
    ADR-0041), `src/eval/family_scorers.py` (M4-15's bundle, ADR-0043 item 8), `src/eval/prospective.py` (M5-04.7) and
    `src/eval/selection_scorer.py` (M5-05.4), imported here to avoid an import cycle."""
    from . import candidates, dynamic_scorers, family_scorers, prospective, selection_scorer
    return {**SCORERS, **candidates.SCORERS, **dynamic_scorers.SCORERS, **family_scorers.SCORERS, **prospective.SCORERS,
            **selection_scorer.SCORERS}


def check_training_labels(P: dict, training_labels: str | Path | None) -> tuple[Path | None, dict]:
    """With `training_labels` in the protocol: the file must be given and match its sha256. Without: it must not be given."""
    if "training_labels" not in P:
        if training_labels:
            raise Refused("--training-labels given, but the protocol has no training_labels")
        return None, {}
    if not training_labels:
        raise Refused("the protocol names training_labels: pass --training-labels")
    t = Path(training_labels)
    got = sha256(t)
    if got != P["training_labels"]["sha256"]:
        raise Refused(f"{t}: sha256 {got} differs from the frozen training labels {P['training_labels']['sha256']}")
    return t, {"label_run_id": P["training_labels"]["label_run_id"], "path": str(t), "sha256": got}


# ---- run ---------------------------------------------------------------------------------------------------------------------------

def _lines(path: Path) -> list[str]:
    return path.read_text().splitlines() if path.is_file() else []


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def run(protocol_path: str | Path, candidate: str, labels: str | Path, out: str | Path, candidate_dir: str | Path | None = None, *,
        scorers: dict[str, Scorer] | None = None, access_log: Path | None = None, ledger=None,
        training_labels: str | Path | None = None) -> dict:
    scorers = all_scorers() if scorers is None else scorers
    protocol_path, labels, out = Path(protocol_path), Path(labels), Path(out)
    P = load_protocol(protocol_path)
    pid = P["protocol_id"]
    if P.get("status") != "frozen":
        raise Refused(f"protocol {pid} is {P.get('status')!r}, not 'frozen': no held-out row is read before the freeze")
    if miss := missing_fields(P):
        raise Refused(f"protocol {pid} lacks: {', '.join(miss)}")
    if candidate not in P["candidates"]:
        raise Refused(f"candidate {candidate!r} is not in protocol {pid} ({sorted(P['candidates'])})")
    cand = P["candidates"][candidate]
    if cand["kind"] not in scorers:
        raise Refused(f"no scorer for kind {cand['kind']!r} (known: {sorted(scorers)})")
    repo = repo_root(protocol_path)
    state = git_state(repo, protocol_path, P)
    label_sha = sha256(labels)
    if label_sha != P["labels"]["sha256"]:
        raise Refused(f"{labels}: sha256 {label_sha} differs from the frozen {P['labels']['sha256']}")
    tlab, tlab_record = check_training_labels(P, training_labels)
    arts = check_artifacts(Path(candidate_dir) if candidate_dir else None, cand.get("artifacts") or {})
    if out.exists() and any(out.iterdir()):
        raise Refused(f"{out} is not empty: a run record is never overwritten")
    scorer = scorers[cand["kind"]]
    ctx = Context(P, candidate, cand, Path(candidate_dir) if candidate_dir else None, labels, repo, training_labels=tlab)
    pre = scorer.preflight(ctx) if scorer.preflight else {}
    ledger = ledger or ledger_for(P["ledger"], repo)
    approved = (P.get("reruns") or {}).get(candidate) or []
    done = attempts(ledger.names(pid, candidate))
    allowed = 1 + len(approved)
    if len(done) >= allowed:
        raise Refused(f"candidate {candidate} already has attempt(s) {done} in {ledger.location(pid, candidate)}; the protocol approves "
                      f"{allowed} attempt(s). A rerun needs an entry in `reruns`, committed before it")
    n = max(done, default=0) + 1
    log_path = Path(access_log) if access_log else split.ACCESS_LOG
    before = _lines(log_path)
    record = {"protocol_id": pid, "candidate": candidate, "kind": cand["kind"], "attempt": n, "attempts_allowed": allowed,
              "reruns_approved": approved, "started_at": _now(),
              "protocol_sha256": sha256(protocol_path), "doc_sha256": sha256(repo / P["doc"]), **state,
              "labels": {"label_run_id": P["labels"]["label_run_id"], "path": str(labels), "sha256": label_sha},
              **({"training_labels": tlab_record} if tlab_record else {}), "artifacts": arts, "preflight": pre.get("record", {}), "outcome_cutoff": str(P["outcome_cutoff"]),
              "access_log": str(log_path), "access_log_lines_before": len(before)}
    try:
        ledger.create(pid, candidate, f"attempt_{n}.start.json", record)
    except LedgerConflict as e:
        raise Refused(f"attempt {n} of {candidate} was reserved by another run: {e}") from e

    # From here the attempt counts: a failure is recorded as a failed attempt, never retried silently.
    try:
        cols = None if scorer.columns is None else sorted(set(KEY_COLUMNS) | set(scorer.columns))
        rows = split.read_split(labels, "heldout", final_evaluation=True, columns=cols, log_path=log_path,
                                purpose=f"{DECISION} final evaluation: protocol {pid}, candidate {candidate}, attempt {n}")
        after = _lines(log_path)
        record.update(access_log_lines_after=len(after), access_log_line=after[-1] if after else None)
        if len(after) != len(before) + 1:
            raise RuntimeError(f"the access log grew by {len(after) - len(before)} lines, expected exactly 1")
        rows = partition(rows, P)
        window = P.get("outcome_after") not in (None, "")
        record["counts"] = counts(rows, window)
        if window:
            record["window"] = window_record(rows, P)
        res = scorer.score(rows, Context(P, candidate, cand, ctx.candidate_dir, labels, repo, pre.get("state"), tlab))
        out.mkdir(parents=True, exist_ok=True)
        files = {}
        for name, tab in (res.get("tables") or {}).items():
            tab.to_parquet(out / f"{name}.parquet", index=False)
            files[f"{name}.parquet"] = sha256(out / f"{name}.parquet")
        record.update(status="ok", metrics=res.get("metrics", {}), output_files=files, finished_at=_now())
    except BaseException as e:
        record.update(status="failed", error=f"{type(e).__name__}: {e}", finished_at=_now())
        ledger.create(pid, candidate, f"attempt_{n}.result.json", record)
        raise
    (out / "run.json").write_text(json.dumps(record, indent=1, default=str) + "\n")
    record["ledger_result"] = ledger.create(pid, candidate, f"attempt_{n}.result.json", record)
    return record


def check(protocol_path: str | Path) -> dict:
    """What the protocol still lacks before a run; reads no held-out row."""
    protocol_path = Path(protocol_path)
    P = load_protocol(protocol_path)
    report = {"protocol_id": P["protocol_id"], "status": P.get("status"), "missing": missing_fields(P),
              "candidates": {c: v.get("kind") for c, v in (P.get("candidates") or {}).items()}, "ledger": P.get("ledger"),
              "unknown_kinds": sorted({v.get("kind") for v in (P.get("candidates") or {}).values()} - set(all_scorers()) - {None})}
    try:
        report["git"] = git_state(repo_root(protocol_path), protocol_path, P) if not report["missing"] else "not checked (fields missing)"
    except Refused as e:
        report["git"] = f"refused: {e}"
    report["ready"] = (report["status"] == "frozen" and not report["missing"] and not report["unknown_kinds"]
                       and isinstance(report["git"], dict))
    return report


def dir_hashes(candidate_dir: str | Path) -> dict[str, str]:
    """sha256 of every file under a candidate directory, by its path relative to it: the `artifacts` block to copy into the protocol at
    the freeze."""
    base = Path(candidate_dir).resolve()
    return {str(f.relative_to(base)): sha256(f) for f in sorted(base.rglob("*")) if f.is_file() and not f.is_symlink()}


def preflight(protocol_path: str | Path, candidate: str, labels: str | Path, candidate_dir: str | Path | None = None, *,
              scorers: dict[str, Scorer] | None = None, training_labels: str | Path | None = None) -> dict:
    """A rehearsal of what `run` checks before it reserves an attempt, without the frozen-status and git checks, so it can run before the
    freeze: the label sha256 and artifact hashes the protocol already lists, then the scorer's preflight. Reads no held-out row and
    writes nothing. Also returns the sha256 of the labels and of every file in --candidate-dir, to fill the protocol at the freeze."""
    scorers = all_scorers() if scorers is None else scorers
    protocol_path, labels = Path(protocol_path), Path(labels)
    P = load_protocol(protocol_path)
    cand = (P.get("candidates") or {}).get(candidate)
    if not isinstance(cand, dict) or cand.get("kind") not in scorers:
        raise Refused(f"candidate {candidate!r} is not in the protocol with a known kind")
    label_sha = sha256(labels)
    want = (P.get("labels") or {}).get("sha256")
    if want and label_sha != want:
        raise Refused(f"{labels}: sha256 {label_sha} differs from the protocol's {want}")
    tlab, _ = check_training_labels(P, training_labels)
    listed = {k: v for k, v in (cand.get("artifacts") or {}).items() if v}
    check_artifacts(Path(candidate_dir) if candidate_dir else None, listed)
    scorer = scorers[cand["kind"]]
    ctx = Context(P, candidate, cand, Path(candidate_dir) if candidate_dir else None, labels, repo_root(protocol_path),
                  training_labels=tlab)
    pre = scorer.preflight(ctx) if scorer.preflight else {}
    return {"candidate": candidate, "kind": cand["kind"], "labels_sha256": label_sha, "artifacts_checked": sorted(listed),
            "candidate_dir_sha256": dir_hashes(candidate_dir) if candidate_dir else {}, "preflight": pre.get("record", {})}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="src.eval.heldout", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="what the protocol still lacks; reads no held-out row")
    c.add_argument("--protocol", required=True)
    f = sub.add_parser("preflight", help="rehearse a candidate's pre-run checks; reads no held-out row, writes nothing")
    f.add_argument("--protocol", required=True)
    f.add_argument("--candidate", required=True)
    f.add_argument("--labels", required=True)
    f.add_argument("--candidate-dir", default=None)
    f.add_argument("--training-labels", default=None, help="the candidates' training labels.parquet, if the protocol names training_labels")
    r = sub.add_parser("run", help="one attempt for one frozen candidate (reads held-out rows once, logged)")
    r.add_argument("--protocol", required=True)
    r.add_argument("--candidate", required=True)
    r.add_argument("--labels", required=True, help="the frozen label run's labels.parquet (checked against its sha256)")
    r.add_argument("--candidate-dir", default=None, help="directory holding the candidate's artifacts (checked against their sha256)")
    r.add_argument("--out", required=True, help="empty directory for the run record and tables")
    r.add_argument("--training-labels", default=None, help="the candidates' training labels.parquet, if the protocol names training_labels")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "check":
            rep = check(a.protocol)
            print(json.dumps(rep, indent=1, default=str))
            return 0 if rep["ready"] else 1
        if a.cmd == "preflight":
            print(json.dumps(preflight(a.protocol, a.candidate, a.labels, a.candidate_dir, training_labels=a.training_labels), indent=1,
                             default=str))
            return 0
        rec = run(a.protocol, a.candidate, a.labels, a.out, a.candidate_dir, training_labels=a.training_labels)
    except Refused as e:
        print(f"refused, nothing read: {e}", file=sys.stderr)
        return 2
    print(json.dumps({k: rec[k] for k in ("protocol_id", "candidate", "attempt", "status", "counts", "ledger_result")}, indent=1,
                     default=str))
    return 0


if __name__ == "__main__":
    # `python -m` runs this file as `__main__`, a second module object beside `src.eval.heldout`, which the scorers in candidates.py
    # import and whose `Refused` they raise. Run the package module's main so that its `except Refused` catches them (exit 2).
    from src.eval.heldout import main as _main
    raise SystemExit(_main())
