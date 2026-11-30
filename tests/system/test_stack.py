"""M4-07.3 system test, first part: the running sample stack (`make run`: extract replay -> resolve -> predict -> api -> frontend; no
credentials, no bucket). CI's `system` job starts the stack, waits for health and runs this file with SYSTEM_STACK=1.

  - the primary user flow (companies -> a company's claims -> its ledger -> one claim -> a prediction, and two bad requests) through the
    frontend's same-origin `/api` proxy, as the page calls it, with the checks of `scripts/smoke_cloudrun.py`;
  - the same checks directly against the API;
  - the page is served (and its client routes fall back to it), and the API behind the proxy is the API of this stack.
The Playwright browser test of the same flow is the second part of M4-07.3, once the M4-06 React frontend exists.

Without SYSTEM_STACK=1 every test is skipped with that reason (a skipped test is not a passed test): start the stack with `make run`,
then `SYSTEM_STACK=1 uv run --no-project --with pytest python -m pytest tests/system -q -rs`. Standard library HTTP only.
"""
import importlib.util
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
API = os.environ.get("SYSTEM_API_URL", "http://localhost:9000").rstrip("/")
WEB = os.environ.get("SYSTEM_WEB_URL", "http://localhost:3000").rstrip("/")

pytestmark = pytest.mark.skipif(os.environ.get("SYSTEM_STACK") != "1",
                                reason="no running stack: start it with `make run`, then set SYSTEM_STACK=1 (CI's system job does both)")

_spec = importlib.util.spec_from_file_location("smoke_cloudrun", REPO / "scripts" / "smoke_cloudrun.py")
smoke = importlib.util.module_from_spec(_spec)
sys.modules["smoke_cloudrun"] = smoke
_spec.loader.exec_module(smoke)


def get(url: str) -> tuple[int, str, str]:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "*/*"}), timeout=30) as r:
        return r.status, r.headers.get("Content-Type", ""), r.read().decode("utf-8", errors="replace")


def _passes(base: str) -> None:
    s = smoke.run(base)
    assert s.n >= 10, f"only {s.n} requests were made against {base}"
    assert s.failed == 0, f"{s.failed} failed checks against {base}:\n" + "\n".join(s.transcript)


def test_primary_flow_through_the_frontends_api_proxy():
    _passes(WEB + "/api")


def test_the_api_answers_the_same_checks_directly():
    _passes(API)


def test_the_page_is_served_and_calls_the_api_on_its_own_origin():
    status, ctype, body = get(WEB + "/")
    assert status == 200 and ctype.startswith("text/html")
    assert "<title>Claim Ledger</title>" in body
    # the React build (M4-06) loads its code from a hashed asset; the API base "/api" (same origin) is in that script
    scripts = re.findall(r'<script[^>]*\bsrc="(/[^"]+\.js)"', body)
    assert scripts, "the page loads no script"
    s_status, _, code = get(WEB + scripts[0])
    assert s_status == 200 and '"/api"' in code
    status, _, routed = get(WEB + "/companies/0000320193")        # a client route falls back to the page (nginx try_files)
    assert status == 200 and routed == body


def test_the_proxy_reaches_this_stacks_api():
    _, _, direct = get(API + "/v1/version")
    _, _, proxied = get(WEB + "/api/v1/version")
    d, p = json.loads(direct), json.loads(proxied)
    keys = ("api_version", "contract_version", "code_commit", "data_version", "model_version", "processed_run")
    assert {k: d.get(k) for k in keys} == {k: p.get(k) for k in keys}
    assert d["resolved_file"] and d["predictions_file"]                      # the pipeline's outputs reached the API
    assert d["stages"]["extract"]["implemented"] and d["stages"]["resolve"]["implemented"]
