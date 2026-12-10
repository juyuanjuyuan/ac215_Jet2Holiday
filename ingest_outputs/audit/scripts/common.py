"""Shared read-only helpers for the claimledger raw-layer audit.

* GCS access uses the JSON API with the *active gcloud account's* access token (must be the Harvard account).
  Only GET requests are ever issued (list / metadata / media). Every byte received is metered.
* SEC access uses SecClient from src/ingest/ingest_edgar.py (imported, not modified), wrapped so every request is logged.
"""
import atexit
import json
import os
import subprocess
import sys
import threading
import time
import urllib.parse

import requests

ROOT = "/Users/juyuan/Desktop/AC215/ac215_Jet2Holidy"
AUDIT = f"{ROOT}/ingest_outputs/audit"
BUCKET = "claimledger"
API = "https://storage.googleapis.com/storage/v1"
USAGE_LOG = f"{AUDIT}/usage_log.jsonl"
SEC_UA = os.environ.get("SEC_USER_AGENT", "")   # SEC User-Agent with a contact (ADR-0017 B2); never in the repo
HARVARD = os.environ.get("AUDIT_GCLOUD_ACCOUNT", "")   # the Harvard Google account the audit must run as

_lock = threading.Lock()
_stats = {"gcs_requests": 0, "gcs_list_bytes": 0, "gcs_meta_bytes": 0, "gcs_media_bytes": 0, "sec_requests": 0}
_label = os.path.basename(sys.argv[0]) if sys.argv else "?"
_t0 = time.time()


def _flush():
    import multiprocessing
    if multiprocessing.current_process().name != "MainProcess":
        return
    rec = dict(label=_label, argv=sys.argv[1:], started=_t0, ended=time.time(), **_stats)
    with open(USAGE_LOG, "a") as f:
        f.write(json.dumps(rec) + "\n")


atexit.register(_flush)


def bump(**kw):
    with _lock:
        for k, v in kw.items():
            _stats[k] += v


# ------------------------------------------------------------------ auth
_tok = {"v": None, "t": 0.0}


def check_account():
    if not HARVARD:
        sys.exit("STOP: set AUDIT_GCLOUD_ACCOUNT to the Harvard Google account the audit runs as.")
    acct = subprocess.run(["gcloud", "config", "get-value", "account"], capture_output=True, text=True).stdout.strip()
    if acct != HARVARD:
        sys.exit(f"STOP: active gcloud account is {acct!r}, not {HARVARD}. Ask the user to re-login; not working around it.")
    return acct


def token(force=False):
    with _lock:
        if force or _tok["v"] is None or time.time() - _tok["t"] > 1200:
            r = subprocess.run(["gcloud", "auth", "print-access-token"], capture_output=True, text=True)
            if r.returncode != 0 or not r.stdout.strip():
                sys.exit(f"STOP: gcloud token failure ({r.stderr.strip()[:200]}). Ask the user to re-login.")
            _tok["v"], _tok["t"] = r.stdout.strip(), time.time()
        return _tok["v"]


_tls = threading.local()


def _sess():
    if not hasattr(_tls, "s"):
        _tls.s = requests.Session()
        a = requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=4, max_retries=0)
        _tls.s.mount("https://", a)
    return _tls.s


def _get(url, params=None, headers=None, stream=False, kind="meta", retries=5):
    for attempt in range(retries):
        h = {"Authorization": f"Bearer {token()}"}
        if headers:
            h.update(headers)
        try:
            r = _sess().get(url, params=params, headers=h, stream=stream, timeout=120)
        except requests.RequestException as e:
            time.sleep(min(2 ** attempt, 20))
            last = e
            continue
        bump(gcs_requests=1)
        if r.status_code == 401:
            token(force=True)
            continue
        if r.status_code in (403,):
            sys.exit(f"STOP: 403 from GCS on {url} :: {r.text[:200]}. Ask the user to re-login; not working around it.")
        if r.status_code in (429, 500, 502, 503, 504):
            r.close()
            time.sleep(min(2 ** attempt, 20))
            continue
        return r
    raise RuntimeError(f"giving up on {url}")


# ------------------------------------------------------------------ GCS reads
def get_bucket(fields=None):
    r = _get(f"{API}/b/{BUCKET}", params={"fields": fields} if fields else None)
    bump(gcs_meta_bytes=len(r.content))
    r.raise_for_status()
    return r.json()


def list_objects(prefix="", versions=False, soft_deleted=False, fields=None):
    """Yield (item) for every object; counts listing bytes."""
    token_ = None
    while True:
        p = {"maxResults": 1000}
        if prefix:
            p["prefix"] = prefix
        if versions:
            p["versions"] = "true"
        if soft_deleted:
            p["softDeleted"] = "true"
        if fields:
            p["fields"] = fields
        if token_:
            p["pageToken"] = token_
        r = _get(f"{API}/b/{BUCKET}/o", params=p)
        bump(gcs_list_bytes=len(r.content))
        r.raise_for_status()
        j = r.json()
        for it in j.get("items", []):
            yield it
        for pre in j.get("prefixes", []):
            pass
        token_ = j.get("nextPageToken")
        if not token_:
            break


def obj_url(name):
    return f"{API}/b/{BUCKET}/o/{urllib.parse.quote(name, safe='')}"


def read_range(name, start, end, generation=None):
    """Bytes [start, end] inclusive via HTTP Range."""
    p = {"alt": "media"}
    if generation:
        p["generation"] = generation
    r = _get(obj_url(name), params=p, headers={"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"}, kind="media")
    bump(gcs_media_bytes=len(r.content))
    if r.status_code not in (200, 206):
        raise RuntimeError(f"{r.status_code} reading {name}: {r.text[:200]}")
    return r.content


def stream(name, generation=None, chunk=1 << 20):
    """Yield chunks of the full object; meter bytes as they arrive."""
    p = {"alt": "media"}
    if generation:
        p["generation"] = generation
    r = _get(obj_url(name), params=p, headers={"Accept-Encoding": "identity"}, stream=True, kind="media")
    if r.status_code != 200:
        body = r.text[:200]
        r.close()
        raise RuntimeError(f"{r.status_code} streaming {name}: {body}")
    try:
        for c in r.iter_content(chunk_size=chunk):
            bump(gcs_media_bytes=len(c))
            yield c
    finally:
        r.close()


# ------------------------------------------------------------------ SEC
_sec = None


def sec():
    """Rate-limited (5 rps) SecClient, wrapped to log every request."""
    global _sec
    if _sec is None:
        sys.path.insert(0, f"{ROOT}/src/ingest")
        from ingest_edgar import SecClient  # imported, not modified

        class Logged(SecClient):
            def get(self, url):
                before = self.n_requests
                try:
                    return super().get(url)
                finally:
                    bump(sec_requests=self.n_requests - before)

        if not SEC_UA:
            sys.exit("STOP: SEC fair access needs a User-Agent with a contact: set SEC_USER_AGENT (ADR-0017 B2)")
        _sec = Logged(SEC_UA, max_rps=5.0)
    return _sec


def load_inventory(path=f"{AUDIT}/inventory.csv"):
    import csv

    with open(path, newline="") as f:
        return list(csv.DictReader(f))
