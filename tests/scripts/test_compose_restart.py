"""Release gate item C (docs/release/release-gate-20261210.md, first run 2026-12-10): on the local stack, `docker compose restart api
frontend` left the frontend down in 6 of 7 tries. nginx resolves its upstream `api` once, when it starts (`proxy_pass ${API_UPSTREAM}/`
in src/frontend/nginx.conf.template, `API_UPSTREAM=http://api:9000` in src/frontend/Dockerfile); when the api container is not yet
resolvable at that moment, nginx exits with `[emerg] host not found in upstream "api"`. The frontend service therefore keeps a restart
policy that starts it again after such an exit, until `api` resolves (evidence: docs/evidence/ms5/compose_restart/).

Offline: reads docker-compose.yml only, no Docker needed.
"""
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
SERVICES = yaml.safe_load((REPO / "docker-compose.yml").read_text())["services"]


def test_the_frontend_is_started_again_after_it_exits_with_an_error():
    restart = str(SERVICES["frontend"].get("restart", "no"))
    # "on-failure[:n]", "unless-stopped" and "always" all start nginx again after the [emerg] exit (status 1); "no" does not
    assert restart.split(":")[0] in {"on-failure", "unless-stopped", "always"}, (
        f"frontend restart policy is {restart!r}: a joint restart of api and frontend can leave it down (release gate item C)")


def test_the_one_shot_pipeline_services_are_not_restarted():
    # extract, resolve and predict run once and exit 0; the api waits for them with service_completed_successfully
    for name in ("extract", "resolve", "predict"):
        assert str(SERVICES[name].get("restart", "no")) == "no", name
