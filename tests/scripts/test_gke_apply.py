"""deploy/gke/gke.sh apply keeps the live replica counts (M5-06.5, M5-02.4). The base manifests say `replicas: 1` and `kubectl apply`
sets every field whose live value differs from the manifest, so without this a merge to main (deploy on merge runs `gke.sh apply`) would
undo `gke.sh scale 2` during the showcase. Runs the script with a fake `kubectl` first on PATH: no cluster, no cloud. When a real
`kubectl` is installed, the fake also renders the kustomization with it, so the Deployments' `replicas` are checked as applied."""
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
GKE = REPO / "deploy" / "gke" / "gke.sh"
REAL_KUBECTL = shutil.which("kubectl") or ""
BUNDLE = "us-central1-docker.pkg.dev/ac215-508218/claimledger/api-bundle:labels_test-0123456789ab"

FAKE = r"""#!/usr/bin/env bash
# fake kubectl for tests/scripts/test_gke_apply.py: logs its arguments, answers the reads gke.sh apply makes
echo "$*" >> "$FAKE_DIR/calls.log"
args="$*"
case "$args" in
  *"get deployment api -o jsonpath={.spec.replicas}"*)
    [ -n "$FAKE_API" ] && { printf '%s' "$FAKE_API"; exit 0; }
    echo 'Error from server (NotFound): deployments.apps "api" not found' >&2; exit 1 ;;
  *"get deployment frontend -o jsonpath={.spec.replicas}"*)
    [ -n "$FAKE_FRONTEND" ] && { printf '%s' "$FAKE_FRONTEND"; exit 0; }
    echo 'Error from server (NotFound): deployments.apps "frontend" not found' >&2; exit 1 ;;
  "kustomize "*)
    dir="${args#kustomize }"
    cp "$dir/kustomization.yaml" "$FAKE_DIR/kustomization.yaml"
    if [ -n "$REAL_KUBECTL" ]; then "$REAL_KUBECTL" kustomize "$dir"; else echo "# rendered"; fi ;;
  "apply -f -") cat > "$FAKE_DIR/applied.yaml" ;;
  "config current-context") echo fake-context ;;
  *) ;;
esac
"""


def run_apply(tmp_path, api="", frontend="", keep=None):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    fake = bindir / "kubectl"
    fake.write_text(FAKE, encoding="utf-8")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    env = {**os.environ, "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}", "FAKE_DIR": str(tmp_path), "FAKE_API": api,
           "FAKE_FRONTEND": frontend, "REAL_KUBECTL": REAL_KUBECTL, "BUNDLE_IMAGE": BUNDLE,
           "GIT_COMMIT": "0123456789abcdef0123456789abcdef01234567"}
    env.pop("KEEP_REPLICAS", None)
    if keep is not None:
        env["KEEP_REPLICAS"] = keep
    out = subprocess.run(["bash", str(GKE), "apply"], cwd=REPO, env=env, capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    kust = yaml.safe_load((tmp_path / "kustomization.yaml").read_text(encoding="utf-8"))
    calls = (tmp_path / "calls.log").read_text(encoding="utf-8")
    applied = (tmp_path / "applied.yaml").read_text(encoding="utf-8")
    return kust, calls, applied, out.stdout


def deployment_replicas(applied):
    return {d["metadata"]["name"]: d["spec"].get("replicas") for d in yaml.safe_load_all(applied) if d and d.get("kind") == "Deployment"}


def test_apply_keeps_the_live_replica_counts(tmp_path):
    kust, calls, applied, stdout = run_apply(tmp_path, api="2", frontend="3")
    assert kust["replicas"] == [{"name": "api", "count": 2}, {"name": "frontend", "count": 3}]
    assert "kept live api=2 frontend=3" in stdout
    images = {i["name"].rsplit("/", 1)[1]: i for i in kust["images"]}
    assert images["api-code"]["newTag"] == images["frontend"]["newTag"] == "0123456789ab"
    if REAL_KUBECTL:
        assert deployment_replicas(applied) == {"api": 2, "frontend": 3}


def test_a_first_deploy_takes_the_manifests_count(tmp_path):
    kust, calls, applied, stdout = run_apply(tmp_path)
    assert "replicas" not in kust
    assert "replicas: from the manifests" in stdout
    if REAL_KUBECTL:
        assert deployment_replicas(applied) == {"api": 1, "frontend": 1}


def test_keep_replicas_0_applies_the_manifests_count(tmp_path):
    kust, calls, applied, stdout = run_apply(tmp_path, api="2", frontend="2", keep="0")
    assert "replicas" not in kust
    assert "{.spec.replicas}" not in calls
    if REAL_KUBECTL:
        assert deployment_replicas(applied) == {"api": 1, "frontend": 1}


def test_a_non_numeric_answer_is_ignored(tmp_path):
    kust, calls, applied, stdout = run_apply(tmp_path, api="2", frontend="")
    assert kust["replicas"] == [{"name": "api", "count": 2}]


@pytest.mark.skipif(not REAL_KUBECTL, reason="kubectl is not installed: the rendered Deployments are not checked")
def test_the_base_manifests_still_say_one_replica():
    rendered = subprocess.run([REAL_KUBECTL, "kustomize", str(REPO / "deploy" / "k8s" / "overlays" / "showcase")],
                              capture_output=True, text=True, check=True).stdout
    assert deployment_replicas(rendered) == {"api": 1, "frontend": 1}
