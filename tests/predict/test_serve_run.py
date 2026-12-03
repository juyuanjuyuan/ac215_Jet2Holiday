"""The run functions of src/predict/serve.py (M4-07.9): `t0_main` end to end against a frozen A0 run made by `predictor.main` on the
synthetic label store of test_m401.py, `dynamic_main` on synthetic snapshots with a stub classifier, the consensus child process and
the CLI. Offline: no gitignored input, no network, no held-out read, no torch or TabPFN (CI installs the default dependency group)."""
import json
import shutil
import sys
import types
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.predict import consensus, dynamic, freeze, models, predictor, price, serve
from src.resolve import split

from .test_freeze import development
from .test_m401 import SMALL, _store
from .test_points import QN, Stub

REPO = Path(__file__).resolve().parents[2]


# ---- t0: the frozen A0 on a label run -----------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def a0(tmp_path_factory):
    """The synthetic store and a frozen A0 run on it (`predictor.main`, withdrawn claims dropped), as the served A0 was made."""
    root = tmp_path_factory.mktemp("serve_t0")
    s = _store(root)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(models, "CONFIG", SMALL)
        mp.setattr(split, "ACCESS_LOG", root / "heldout_access.jsonl")
        assert predictor.main(["--labels", s["labels"], "--processed-dir", s["processed"], "--records", *s["records"],
                               "--bootstrap", "20", "--out", str(root / "a0_frozen")]) == 0
    return {**s, "root": root, "run": root / "a0_frozen", "log": root / "heldout_access.jsonl"}


@pytest.fixture
def t0_env(a0, monkeypatch):
    monkeypatch.setattr(models, "CONFIG", SMALL)                   # the refit of the development folds uses the frozen run's config
    monkeypatch.setattr(split, "ACCESS_LOG", a0["log"])
    return a0


def _t0_args(s, model_run, out) -> list[str]:
    return ["t0", "--labels", s["labels"], "--processed-dir", s["processed"], "--records", *s["records"], "--model-run", str(model_run),
            "--out", str(out)]


def test_t0_reproduces_the_frozen_runs_development_rows_and_scores_the_live_claims(t0_env, tmp_path):
    s, out = t0_env, tmp_path / "t0"
    assert serve.main(_t0_args(s, s["run"], out)) == 0
    T, F = pd.read_parquet(out / "predictions.parquet"), pd.read_parquet(s["run"] / "predictions.parquet")
    r, frun = json.loads((out / "run.json").read_text()), json.loads((s["run"] / "run.json").read_text())
    c = r["counts"]
    assert (r["candidate"], r["model_version"], r["model_run"]) == ("A0", frun["model_version"], "a0_frozen")
    # every development row is the frozen run's, value for value (the model is loaded, the folds refitted with the same seed)
    dev = T[T.split == "development"].set_index("claim_id").sort_index()
    fdev = F[F.split == "development"].set_index("claim_id").sort_index()
    assert c["development_rows_compared_with_the_frozen_run"] == len(fdev) > 0
    assert c["development_rows_only_here"] == c["development_rows_only_in_the_frozen_run"] == 0
    cols = [k for k in predictor.PRED_COLUMNS if k not in ("claim_id", "label_run_id")]
    pd.testing.assert_frame_equal(dev[cols], fdev.loc[dev.index, cols])
    assert all(g <= serve.VALUE_RTOL for g in c["development_value_max_relative_gap"].values())
    # live claims come from the saved final model, and the record says what was read
    live = T[T.split != "development"]
    assert len(live) > 0 and c["live_claims"] > 0 and c["rows"] == len(T) and sum(c["rows_by_split"].values()) == len(T)
    assert live.p_fulfilled.between(0, 1).all()
    assert r["model_files_sha256"] == {f.name: predictor.sha256(f) for f in sorted((s["run"] / "model").iterdir()) if f.is_file()}
    assert r["input_sha256"]["labels"] == predictor.sha256(s["labels"]) and r["label_run_ids"] == sorted(set(T.label_run_id))
    assert r["heldout_access_log_lines"] == {"before": 0, "after": 0} and not s["log"].exists()   # the held-out split is never read


def test_t0_refuses_when_a_development_row_differs_from_the_frozen_run(t0_env, tmp_path):
    s, run = t0_env, tmp_path / "a0_tampered"
    shutil.copytree(t0_env["run"], run)
    F = pd.read_parquet(run / "predictions.parquet")
    k = F.index[F.split == "development"][0]
    F.loc[k, "p_fulfilled"] = 1.0 - F.loc[k, "p_fulfilled"] if F.loc[k, "p_fulfilled"] != 0.5 else 0.25
    F.to_parquet(run / "predictions.parquet", index=False)
    with pytest.raises(AssertionError, match=r"development rows differ from the frozen run's in \['p_fulfilled'\]"):
        serve.main(_t0_args(s, run, tmp_path / "t0"))
    assert not (tmp_path / "t0" / "run.json").exists()


def test_t0_refuses_if_the_heldout_access_log_grows_during_the_run(t0_env, tmp_path, monkeypatch):
    lines = iter([0, 1])
    monkeypatch.setattr(predictor, "heldout_log_lines", lambda: next(lines))
    with pytest.raises(AssertionError, match="held-out access log changed"):
        serve.main(_t0_args(t0_env, t0_env["run"], tmp_path / "t0"))
    assert not (tmp_path / "t0" / "run.json").exists()


@pytest.mark.parametrize("cand,stop", [("A4", "has no saved final model"), ("A1", "builds the base features only")])
def test_t0_stops_before_reading_anything_for_a_run_it_cannot_serve(tmp_path, monkeypatch, cand, stop):
    run = tmp_path / "frozen"
    run.mkdir()
    (run / "run.json").write_text(json.dumps({"candidate": {"id": cand}, "seed": 1, "withdrawn": {"handling": "drop"},
                                              "model_version": "x"}))
    monkeypatch.setattr(serve.dataset, "development_claims", lambda *a, **k: pytest.fail("read the labels"))
    with pytest.raises(SystemExit, match=stop):
        serve.main(["t0", "--labels", "x", "--processed-dir", "x", "--records", "x", "--model-run", str(run),
                    "--out", str(tmp_path / "o")])


# ---- dynamic: B2p, B2px and the consensus-only model on live claims ------------------------------------------------------------------

N_CO, AS_OF, CLAIM_T0 = 8, "2025-06-30", pd.Timestamp(2025, 3, 10)   # _store's live claims: FY2025, issued 2025-03-10, one per company


def _dynamic_store(root: Path) -> dict:
    """_store plus what the dynamic blocks read: every company's earnings 8-Ks for the quarters of fiscal 2023 and 2024, released 30 + c
    days after the period end (company c), and an empty XBRL period table (no reported quarter)."""
    s = _store(root, n_companies=N_CO)
    P = Path(s["processed"])
    rows = [{"cik": f"{c + 1:010d}", "source_type": "8-K-2.02", "fiscal_year": fy, "fiscal_quarter": fq, "period_basis": "fiscal",
             "t0_date": pd.Timestamp(fy, 3 * fq, 1) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=30 + c)}
            for c in range(N_CO) for fy in (2023, 2024) for fq in (1, 2, 3, 4)]
    pd.DataFrame(rows).to_parquet(P / "filings.parquet")
    cols = {"cik": str, "period_type": str, "period_status": str, "revenue_concept_suspect": bool, "revenue_first_reported": float,
            "fiscal_year": float, "fiscal_quarter": float, "known_date_revenue": "datetime64[ns]", "period_end": "datetime64[ns]",
            "revenue_first_accn": str}
    pd.DataFrame({c: pd.Series(dtype=t) for c, t in cols.items()}).to_parquet(P / "fin_periods.parquet")
    return s


@pytest.fixture(scope="module")
def dyn(tmp_path_factory):
    """The store and three bundles fitted on test_freeze's synthetic development snapshots: B2p and B2px with the stub classifier, and
    the consensus-only model (LightGBM, small enough to fit in a second)."""
    root = tmp_path_factory.mktemp("serve_dynamic")
    s = _dynamic_store(root)
    D, X = development()
    freeze.Frozen("B2p", QN, factory=Stub).fit(D, X).save(root / "b2p")
    freeze.Frozen("tpfnt_dyn_xg_px", QN, factory=Stub).fit(D, X).save(root / "b2px")
    freeze.FrozenConsensus(QN).fit(D, X).save(root / "cons")
    return {**s, "root": root, "dev": D}


class _StubFrozen(freeze.Frozen):
    @classmethod
    def load(cls, path, factory=None):
        return super().load(path, factory=Stub)


@pytest.fixture
def dyn_env(dyn, monkeypatch):
    monkeypatch.setattr(split, "ACCESS_LOG", dyn["root"] / "heldout_access.jsonl")
    monkeypatch.setattr(freeze, "Frozen", _StubFrozen)                                     # the saved contexts, the stub classifier
    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace(set_num_threads=lambda n: None))   # CI installs no torch
    return dyn


def _dyn_args(s, bundle, out, *extra) -> list[str]:
    return ["dynamic", "--labels", s["labels"], "--processed-dir", s["processed"], "--records", *s["records"], "--bundle", str(bundle),
            "--as-of", AS_OF, "--verify", "3", "--out", str(out), *extra]


def _read(out: Path) -> tuple[pd.DataFrame, dict]:
    return pd.read_parquet(out / "predictions_dynamic.parquet").set_index("first_issue_id").sort_index(), \
        json.loads((out / "run.json").read_text())


def test_dynamic_b2p_serves_every_live_claim_with_rule_r2_and_the_expected_release(dyn_env, tmp_path):
    s, out = dyn_env, tmp_path / "b2p"
    assert serve.main(_dyn_args(s, s["root"] / "b2p", out)) == 0
    L, r = _read(out)
    c = r["counts"]
    weeks = len(pd.date_range(CLAIM_T0, AS_OF, freq="7D"))
    assert c["live_claims"] == c["rows"] == c["claims_available"] == N_CO and c["live_snapshots"] == N_CO * weeks
    assert c["scored_snapshots"] == c["live_snapshots"] and c["snapshots_gated"] == c["snapshots_without_expected_release"] == 0
    # R2: the t0 model on the issue date, then the 90-day model while the release is at least 90 days away (all of fiscal 2025 here)
    assert c["served_points"] == {"t0": N_CO, "90": N_CO * (weeks - 1)}
    assert (L.status == "available").all() and (L.horizon == "90").all() and L.p_fulfilled.between(0, 1).all()
    assert (L.model == "B2p").all() and (L.model_version == "m4-11-b2p:b2p").all() and L.claim_id.notna().all()
    # expected release: FY2025's end plus the company's lag over its fourth-quarter releases (30 + c days), from serve_points
    want = {f"l{k}": (pd.Timestamp(2025, 12, 31) + pd.Timedelta(days=30 + k)).date().isoformat() for k in range(N_CO)}
    assert L.expected_release.to_dict() == want
    for h in L.history.map(json.loads):
        assert len(h) == weeks and h[0] == {**h[0], "as_of": CLAIM_T0.date().isoformat(), "horizon": "t0"}
        assert max(e["as_of"] for e in h) <= AS_OF                                       # nothing after the serving date
    meta = json.loads((s["root"] / "b2p" / "bundle.json").read_text())
    assert (r["model"], r["as_of"], r["consensus"], r["prices"]) == ("B2p", AS_OF, None, None)
    assert r["input_sha256"]["context.parquet"] == meta["context_sha256"] == predictor.sha256(s["root"] / "b2p" / "context.parquet")
    assert r["heldout_access_log_lines"] == {"before": 0, "after": 0} and not (s["root"] / "heldout_access.jsonl").exists()


def test_dynamic_sample_serves_only_the_first_live_claims(dyn_env, tmp_path):
    out = tmp_path / "sample"
    assert serve.main(_dyn_args(dyn_env, dyn_env["root"] / "b2p", out, "--sample", "3")) == 0
    L, r = _read(out)
    assert list(L.index) == ["l0", "l1", "l2"] and r["counts"]["live_claims"] == 3 and r["sample"] == 3


def test_dynamic_refuses_if_the_heldout_access_log_grows_during_the_run(dyn_env, tmp_path, monkeypatch):
    lines = iter([0, 1])
    monkeypatch.setattr(predictor, "heldout_log_lines", lambda: next(lines))
    with pytest.raises(AssertionError, match="held-out access log changed"):
        serve.main(_dyn_args(dyn_env, dyn_env["root"] / "b2p", tmp_path / "o", "--sample", "1"))
    assert not (tmp_path / "o" / "run.json").exists()


def test_dynamic_max_days_to_release_withholds_every_snapshot_further_out(dyn_env, tmp_path, monkeypatch):
    monkeypatch.setattr(_StubFrozen, "predict", lambda self, S: pytest.fail("a gated snapshot was scored"))
    out = tmp_path / "gated"
    assert serve.main(_dyn_args(dyn_env, dyn_env["root"] / "b2p", out, "--max-days-to-release", "30")) == 0
    L, r = _read(out)
    c = r["counts"]
    assert c["snapshots_gated"] == c["live_snapshots"] and c["scored_snapshots"] == c["claims_available"] == 0 and c["rows"] == N_CO
    assert (L.status == "not_available").all() and L.reason.str.startswith("shown only within 30 days").all()
    assert L.p_fulfilled.isna().all() and r["max_days_to_release"] == 30


def test_dynamic_b2px_adds_the_price_block(dyn_env, tmp_path, monkeypatch):
    R = pd.DataFrame({"cik": "0000000001", "date": pd.to_datetime(["2025-06-26", "2025-06-27"]), "ret": 0.0, "siccd": 3570})
    monkeypatch.setattr(price, "load_returns", lambda d: R)
    seen = []

    def block(S, X, R_):
        seen.append(len(S))
        rng = np.random.default_rng(0)
        return pd.DataFrame({**{c: rng.normal(size=len(S)) for c in price.PX}, "px_known": S.tau - pd.Timedelta(days=1)}, index=S.index)

    monkeypatch.setattr(price, "price_block", block)
    out = tmp_path / "b2px"
    assert serve.main(_dyn_args(dyn_env, dyn_env["root"] / "b2px", out, "--price-dir", str(tmp_path))) == 0
    L, r = _read(out)
    assert seen == [r["counts"]["live_snapshots"]] and (L.model == "B2px").all() and (L.status == "available").all()
    assert r["prices"] == {"last_trading_day": "2025-06-27", "dir": str(tmp_path)}


def _fake_consensus(age_by_claim: dict, known_shift_days: int = -1):
    """consensus_block's stand-in: the consensus age of each snapshot by claim (NaN: no consensus), dated `known_shift_days` from it."""
    def block(S, X, cal, summ, links):
        pid = X.loc[S.i, "proposition_id"].to_numpy()
        age = np.array([age_by_claim.get(p, 10.0) for p in pid], dtype=float)
        C = pd.DataFrame({c: 0.1 for c in consensus.CONS}, index=S.index)
        C["c_age_days"] = age
        C["c_known"] = (S.tau + pd.Timedelta(days=known_shift_days)).where(~np.isnan(age))
        return C
    return block


@pytest.fixture
def ibes(tmp_path, monkeypatch):
    d = tmp_path / "ibes"
    d.mkdir()
    (d / "ibes_sal_summary_2025.parquet").write_bytes(b"read through a patched loader")
    monkeypatch.setattr(consensus, "load_ibes_serving",
                        lambda path: (pd.DataFrame({"statpers": pd.to_datetime(["2025-05-15", "2025-06-19"])}), pd.DataFrame()))
    return d


@pytest.mark.parametrize("max_age,available", [(45, ["l4", "l5", "l6", "l7"]), (90, ["l2", "l3", "l4", "l5", "l6", "l7"])])
def test_dynamic_consensus_only_gates_missing_and_stale_consensus(dyn_env, ibes, tmp_path, monkeypatch, max_age, available):
    monkeypatch.setattr(consensus, "consensus_block", _fake_consensus({"l0": np.nan, "l1": np.nan, "l2": 60.0, "l3": 60.0}))
    scored = []

    def probabilities(bundle_dir, D):
        scored.append(D)
        return np.full(len(D), 0.6)

    monkeypatch.setattr(serve, "consensus_probabilities", probabilities)
    out = tmp_path / "cons"
    bundle = dyn_env["root"] / "cons"
    assert serve.main(_dyn_args(dyn_env, bundle, out, "--ibes-dir", str(ibes), "--consensus-max-age-days", str(max_age))) == 0
    L, r = _read(out)
    assert sorted(L.index[L.status == "available"]) == available and (L.p_fulfilled[available] == 0.6).all()
    assert L.reason["l0"] == L.reason["l1"] == "no analyst consensus for this claim's period"
    if max_age == 45:
        assert L.reason["l2"] == "analyst consensus older than 45 days (latest I/B/E/S statistics 2025-06-19)"
    assert len(scored) == 1 and (scored[0].c_age_days <= max_age).all()                 # only fresh snapshots are scored
    weeks = len(pd.date_range(CLAIM_T0, AS_OF, freq="7D"))
    c, meta = r["counts"], json.loads((bundle / "bundle.json").read_text())
    assert c["snapshots_gated"] == (N_CO - len(available)) * weeks and c["claims_issued_before_2025"] == 0
    assert (r["model"], r["model_version"]) == ("consensus", "m4-11-consensus:cons")
    assert r["consensus"] == {"latest_statistics": "2025-06-19", "max_age_days": max_age,
                              "files_sha256": {"ibes_sal_summary_2025.parquet": predictor.sha256(ibes / "ibes_sal_summary_2025.parquet")}}
    assert r["input_sha256"]["model_files"] == meta["files_sha256"] and "context.parquet" not in r["input_sha256"]


def test_dynamic_refuses_a_consensus_dated_after_its_snapshot(dyn_env, ibes, tmp_path, monkeypatch):
    monkeypatch.setattr(consensus, "consensus_block", _fake_consensus({}, known_shift_days=1))
    with pytest.raises(AssertionError, match="a consensus dated after its snapshot"):
        serve.main(_dyn_args(dyn_env, dyn_env["root"] / "cons", tmp_path / "o", "--ibes-dir", str(ibes)))
    assert not (tmp_path / "o" / "run.json").exists()


@pytest.mark.parametrize("model,stop", [("consensus", "needs consensus features: pass --ibes-dir"),
                                        ("tpfnt_dyn_xg_cons", "needs consensus features: pass --ibes-dir"),
                                        ("tpfnt_dyn_xg_px", "needs price features: pass --price-dir")])
def test_dynamic_stops_before_reading_anything_when_a_bundle_lacks_its_inputs(tmp_path, monkeypatch, model, stop):
    b = tmp_path / "bundle"
    b.mkdir()
    (b / "bundle.json").write_text(json.dumps({"model": model}))
    monkeypatch.setattr(serve.dataset, "development_claims", lambda *a, **k: pytest.fail("read the labels"))
    with pytest.raises(SystemExit, match=stop):
        serve.main(["dynamic", "--labels", "x", "--processed-dir", "x", "--records", "x", "--bundle", str(b), "--as-of", AS_OF,
                    "--out", str(tmp_path / "o")])


# ---- the consensus child process and the CLI ---------------------------------------------------------------------------------------

def _snapshots(dyn) -> pd.DataFrame:
    D = dyn["dev"]
    return D[D.point.isin(["t0", "90", "30", "7"])].head(60)


def test_the_consensus_child_returns_the_bundles_own_probabilities(dyn, tmp_path, monkeypatch):
    monkeypatch.chdir(REPO)                       # the child runs `python -m src.predict.serve` from the working directory
    S, bundle = _snapshots(dyn), dyn["root"] / "cons"
    want = freeze.FrozenConsensus.load(bundle).predict(S)
    assert np.array_equal(serve.consensus_probabilities(bundle, S), want)
    # the child's own entry point, in this process
    cols = list(dict.fromkeys(["target_is_fy", *dynamic.CATS, *freeze.FrozenConsensus(["_"]).nums[0], *freeze.FrozenConsensus(["_"]).nums[1]]))
    S[cols].reset_index(drop=True).to_parquet(tmp_path / "s.parquet", index=False)
    assert serve.main(["_consensus_predict", str(bundle), str(tmp_path / "s.parquet"), str(tmp_path / "p.npy")]) == 0
    assert np.array_equal(np.load(tmp_path / "p.npy"), want)


def test_a_failing_consensus_child_is_reported(dyn, tmp_path, monkeypatch):
    monkeypatch.chdir(REPO)
    with pytest.raises(RuntimeError, match=r"consensus child failed \(1\)"):
        serve.consensus_probabilities(tmp_path / "no_bundle", _snapshots(dyn))


def test_the_cli_defaults_and_dispatch(monkeypatch):
    got = {}
    monkeypatch.setattr(serve, "dynamic_main", lambda a: got.setdefault("dynamic", a) and 0)
    monkeypatch.setattr(serve, "t0_main", lambda a: got.setdefault("t0", a) and 0)
    assert serve.main(["dynamic", "--labels", "L", "--processed-dir", "P", "--records", "r1", "r2", "--bundle", "B", "--as-of", AS_OF,
                       "--out", "O"]) == 0
    d = vars(got["dynamic"])
    assert d == {"cmd": "dynamic", "labels": "L", "processed_dir": "P", "records": ["r1", "r2"], "bundle": "B", "as_of": AS_OF,
                 "verify": 20, "threads": 4, "sample": 0, "ibes_dir": None, "price_dir": None, "consensus_max_age_days": 45,
                 "max_days_to_release": None, "out": "O", "snapshots_out": None, "snapshots_only": False}
    assert serve.main(["t0", "--labels", "L", "--processed-dir", "P", "--records", "r", "--model-run", "M", "--out", "O"]) == 0
    assert vars(got["t0"]) == {"cmd": "t0", "labels": "L", "processed_dir": "P", "records": ["r"], "model_run": "M", "out": "O"}
    with pytest.raises(SystemExit):
        serve.main(["dynamic", "--labels", "L"])                                        # required arguments
