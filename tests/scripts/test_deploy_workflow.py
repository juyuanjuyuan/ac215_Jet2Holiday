""".github/workflows/deploy.yml (M5-02.4, M5-02.5): deploy on merge stays safe as the file changes. No pull-request trigger (so no pull
request, from a fork or not, can reach the deploy identity), the cloud token only in the deploy job and only on main, the identity is the
one docs/deployment.md section 8 documents, the rollback runs only after the apply started, and the smoke test targets the overlay's
hostname. Static checks of the YAML; the deploy itself is proved on main (M5-02.6)."""
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
WF = yaml.safe_load((REPO / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8"))
TRIGGERS = WF.get("on", WF.get(True))   # PyYAML reads the key `on` as the boolean True
JOB = WF["jobs"]["deploy"]
STEPS = {s.get("id") or s.get("name") or s.get("uses"): s for s in JOB["steps"]}


def test_runs_only_on_pushes_to_main_and_by_hand():
    assert set(TRIGGERS) == {"push", "workflow_dispatch"}
    assert TRIGGERS["push"]["branches"] == ["main"]
    assert JOB["if"] == "github.ref == 'refs/heads/main'"


def test_the_paths_cover_what_the_images_and_manifests_are_built_from():
    paths = TRIGGERS["push"]["paths"]
    for p in ("src/api/**", "src/frontend/**", "docs/api/**", "deploy/cloudrun/Dockerfile", "deploy/entrypoint.sh", "deploy/k8s/**",
              "deploy/gke/gke.sh", ".github/workflows/deploy.yml"):
        assert p in paths


def test_the_cloud_token_is_only_in_the_deploy_job():
    assert WF["permissions"] == {"contents": "read"}
    assert JOB["permissions"] == {"contents": "read", "id-token": "write"}
    assert set(WF["jobs"]) == {"deploy"}


def test_the_identity_is_the_documented_deployer():
    doc = (REPO / "docs" / "deployment.md").read_text(encoding="utf-8")
    assert WF["env"]["WIF_PROVIDER"] in doc and WF["env"]["DEPLOYER"] in doc
    auth = next(s for s in JOB["steps"] if str(s.get("uses", "")).startswith("google-github-actions/auth@"))
    assert "credentials_json" not in auth["with"]


def test_one_deploy_at_a_time_and_none_cancelled():
    assert WF["concurrency"] == {"group": "deploy-gke", "cancel-in-progress": False}


def test_rollback_only_after_the_apply_started_and_only_of_this_commit():
    rb = STEPS["Roll back the deployments this run changed"]
    assert rb["if"] == "failure() && (steps.apply.outcome == 'failure' || steps.smoke.outcome == 'failure')"
    assert '[ "${live##*:}" = "$tag" ]' in rb["run"] and "deploy/gke/gke.sh rollback" in rb["run"]


def test_build_push_apply_smoke_in_order_and_the_smoke_waits_for_this_commit():
    runs = [s.get("run", "") for s in JOB["steps"]]
    order = [next(i for i, r in enumerate(runs) if c in r)
             for c in ("gke.sh build", "gke.sh push", "gke.sh apply", "smoke_cloudrun.py")]
    assert order == sorted(order)
    assert '--expect-commit "$GIT_COMMIT"' in STEPS["smoke"]["run"]
    assert WF["env"]["GIT_COMMIT"] == "${{ github.sha }}"


def test_the_smoke_url_is_the_overlays_hostname():
    overlay = (REPO / "deploy" / "k8s" / "overlays" / "showcase" / "kustomization.yaml").read_text(encoding="utf-8")
    domains = [p["value"] for patch in yaml.safe_load(overlay).get("patches", []) if isinstance(patch.get("patch"), str)
               for p in (yaml.safe_load(patch["patch"]) or []) if isinstance(p, dict) and p.get("path") == "/spec/domains"]
    assert domains and domains[0], "the showcase overlay should patch the ManagedCertificate's domains"
    assert "path: \\/spec\\/domains" in STEPS["before"]["run"]   # the step reads that patch


def test_the_smoke_test_waits_for_the_replaced_pods_to_stop():
    """Run 49461316073: a terminating api pod still answered with the old commit after the new one did, so the smoke test failed."""
    ids = [s.get("id") for s in JOB["steps"]]
    assert ids.index("apply") < ids.index("drain") < ids.index("smoke")
    run = STEPS["drain"]["run"]
    assert "deletionTimestamp" in run and "app.kubernetes.io/name in (api,frontend)" in run
    assert "exit 1" not in run   # pods that outlast the wait are a warning: the smoke test then decides

