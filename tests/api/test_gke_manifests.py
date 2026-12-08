"""The GKE manifests (deploy/k8s/base, M5-01.2) agree with the API and the images they run. Offline: parses the YAML, no cluster.
Plan M5-01, assumption 3: the images start with the Kubernetes probes unchanged (the probe paths, ports and bundle path below)."""
import re
from pathlib import Path

import yaml

import src.api.main as main

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "deploy" / "k8s" / "base"


def _docs() -> dict[tuple[str, str], dict]:
    docs = {}
    for f in sorted(p for p in BASE.glob("*.yaml") if p.name != "kustomization.yaml"):
        for d in yaml.safe_load_all(f.read_text()):
            if d and "kind" in d:
                docs[(d["kind"], d["metadata"]["name"])] = d
    return docs


def _routes() -> set[str]:
    return {r.path for r in main.app.routes if "GET" in getattr(r, "methods", set())}


def _container(dep: dict, name: str, init: bool = False) -> dict:
    spec = dep["spec"]["template"]["spec"]
    return next(c for c in spec["initContainers" if init else "containers"] if c["name"] == name)


def test_kustomization_lists_every_manifest():
    kust = yaml.safe_load((BASE / "kustomization.yaml").read_text())
    assert sorted(kust["resources"]) == sorted(p.name for p in BASE.glob("*.yaml") if p.name != "kustomization.yaml")
    assert kust["namespace"] == "claimledger"


def test_api_probes_ports_and_bundle_path():
    docs = _docs()
    dep, api = docs[("Deployment", "api")], _container(docs[("Deployment", "api")], "api")
    dockerfile = (ROOT / "deploy" / "cloudrun" / "Dockerfile").read_text()
    port = int(re.search(r"PORT=(\d+)", dockerfile).group(1))
    assert api["ports"][0]["containerPort"] == port == int(docs[("ConfigMap", "api-config")]["data"]["PORT"])
    assert {api["readinessProbe"]["httpGet"]["path"], api["livenessProbe"]["httpGet"]["path"]} <= _routes()
    # a busy pod must not fail its probes by answering in more than the 1 s default (2026-12-08: 502 failed_to_pick_backend)
    assert api["readinessProbe"]["timeoutSeconds"] >= 5 and api["livenessProbe"]["timeoutSeconds"] >= 5
    assert docs[("BackendConfig", "api")]["spec"]["healthCheck"]["requestPath"] in _routes()
    assert docs[("BackendConfig", "api")]["spec"]["healthCheck"]["port"] == port
    # the init container writes where the API reads: the volume, the ConfigMap and the image's BUNDLE_DIR agree
    bundle_dir = re.search(r"BUNDLE_DIR=(\S+)", dockerfile).group(1)
    assert docs[("ConfigMap", "api-config")]["data"]["BUNDLE_DIR"] == bundle_dir
    assert _container(dep, "bundle", init=True)["volumeMounts"][0]["mountPath"] == bundle_dir
    assert api["volumeMounts"][0]["mountPath"] == bundle_dir and api["volumeMounts"][0]["readOnly"] is True
    # Autopilot bills requests: every container states them, limits equal requests
    for c in dep["spec"]["template"]["spec"]["containers"] + dep["spec"]["template"]["spec"]["initContainers"]:
        assert c["resources"]["requests"] == c["resources"]["limits"]
    assert dep["spec"]["template"]["spec"]["serviceAccountName"] == "claimledger-api"
    # the GKE command is the image's (deploy/cloudrun/Dockerfile CMD) plus a keep-alive longer than the load balancer's 600 s
    cmd = re.search(r'CMD \["sh", "-c", "(.*)"\]', dockerfile).group(1)
    assert api["args"][-1].startswith(cmd) and "--timeout-keep-alive 620" in api["args"][-1]


def test_frontend_port_and_upstream():
    docs = _docs()
    fe = _container(docs[("Deployment", "frontend")], "frontend")
    nginx = (ROOT / "src" / "frontend" / "nginx.conf.template").read_text()
    assert fe["ports"][0]["containerPort"] == int(re.search(r"listen (\d+);", nginx).group(1))
    upstream = next(e["value"] for e in fe["env"] if e["name"] == "API_UPSTREAM")
    svc = docs[("Service", "api")]
    assert upstream == f"http://{svc['metadata']['name']}:{svc['spec']['ports'][0]['port']}"


def test_ingress_routes_the_contract_paths_to_the_api():
    docs = _docs()
    ing = docs[("Ingress", "claimledger")]
    paths = {p["path"]: p["backend"]["service"]["name"] for p in ing["spec"]["rules"][0]["http"]["paths"]}
    assert paths["/"] == "frontend" and ing["spec"]["defaultBackend"]["service"]["name"] == "frontend"
    assert all(paths[p] == "api" for p in ("/v1", "/docs", "/openapi.json"))
    assert {"/v1/health", "/v1/version", "/docs", "/openapi.json"} <= _routes()
    assert ing["metadata"]["annotations"]["networking.gke.io/managed-certificates"] == "claimledger-cert"
    assert ("ManagedCertificate", "claimledger-cert") in docs
