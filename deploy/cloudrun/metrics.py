"""Read-only: Cloud Run's built-in metrics of the API for a time window, per minute (runbook: deploy/cloudrun/README.md, Monitoring).

    python3 deploy/cloudrun/metrics.py --start 2026-12-08T16:40:00Z --end 2026-12-08T16:46:00Z [--revision <name>] [--out <dir>]

Prints and (with --out) writes metrics.csv: per minute, the container memory utilisation (share of the memory limit, p50/p95/p99/max
over the instances' samples), the instance count by state (active, idle), the request count by response class (2xx, 4xx, 5xx) and
the request latency p50/p99 that Cloud Run measures. Reads Cloud Monitoring with your gcloud login (Monitoring Viewer or the project's
Viewer is enough); standard library only. Cloud Monitoring keeps these metrics about six weeks, and new points appear after 2-3 minutes.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

API = "https://monitoring.googleapis.com/v3/projects/{project}/timeSeries"


def token() -> str:
    r = subprocess.run(["gcloud", "auth", "print-access-token"], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("gcloud is not logged in, or the login expired: run 'gcloud auth login' yourself, then retry")
    return r.stdout.strip()


def series(project: str, tok: str, metric: str, flt: str, start: str, end: str, aligner: str,
           reducer: str | None = None, group_by: list[str] | None = None) -> list[dict]:
    q = {"filter": f'metric.type="{metric}" AND {flt}', "interval.startTime": start, "interval.endTime": end,
         "aggregation.alignmentPeriod": "60s", "aggregation.perSeriesAligner": aligner, "pageSize": "1000"}
    if reducer:
        q["aggregation.crossSeriesReducer"] = reducer
    out, page = [], None
    while True:
        params = list(q.items()) + [("aggregation.groupByFields", g) for g in group_by or []]
        if page:
            params.append(("pageToken", page))
        req = urllib.request.Request(API.format(project=project) + "?" + urllib.parse.urlencode(params),
                                     headers={"Authorization": f"Bearer {tok}"})
        for attempt in range(6):   # the Monitoring read quota answers 429 to bursts: back off and retry
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    body = json.load(r)
                break
            except urllib.error.HTTPError as e:
                if e.code not in (429, 503) or attempt == 5:
                    raise
                time.sleep(2 ** attempt)
        out += body.get("timeSeries", [])
        page = body.get("nextPageToken")
        if not page:
            return out


def value(p: dict) -> float:
    v = p["value"]
    return float(v.get("doubleValue", v.get("int64Value", 0)))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", required=True, help="RFC 3339 UTC, e.g. 2026-12-08T16:40:00Z")
    ap.add_argument("--end", required=True)
    ap.add_argument("--project", default="ac215-508218")
    ap.add_argument("--service", default="claimledger-api")
    ap.add_argument("--revision", help="only this revision (default: every revision of the service)")
    ap.add_argument("--out", help="directory for metrics.csv")
    a = ap.parse_args()

    tok = token()
    flt = f'resource.type="cloud_run_revision" AND resource.labels.service_name="{a.service}"'
    if a.revision:
        flt += f' AND resource.labels.revision_name="{a.revision}"'
    rows: dict[str, dict] = defaultdict(dict)

    # memory utilisation is a distribution per instance sample: a percentile over all instances, per minute
    mem = "run.googleapis.com/container/memory/utilizations"
    for name, red in (("mem_p50", "REDUCE_PERCENTILE_50"), ("mem_p95", "REDUCE_PERCENTILE_95"), ("mem_p99", "REDUCE_PERCENTILE_99")):
        for s in series(a.project, tok, mem, flt, a.start, a.end, "ALIGN_DELTA", red):
            for p in s["points"]:
                rows[p["interval"]["endTime"]][name] = round(value(p), 3)
    for s in series(a.project, tok, mem, flt, a.start, a.end, "ALIGN_PERCENTILE_99", "REDUCE_MAX"):
        for p in s["points"]:
            rows[p["interval"]["endTime"]]["mem_max"] = round(value(p), 3)
    for s in series(a.project, tok, "run.googleapis.com/container/instance_count", flt, a.start, a.end, "ALIGN_MAX",
                    "REDUCE_SUM", ["metric.labels.state"]):
        st = s["metric"]["labels"].get("state", "all")
        for p in s["points"]:
            rows[p["interval"]["endTime"]][f"instances_{st}"] = int(value(p))
    for s in series(a.project, tok, "run.googleapis.com/request_count", flt, a.start, a.end, "ALIGN_DELTA",
                    "REDUCE_SUM", ["metric.labels.response_code_class"]):
        cls = s["metric"]["labels"].get("response_code_class", "all")
        for p in s["points"]:
            rows[p["interval"]["endTime"]][f"req_{cls}"] = int(value(p))
    lat = "run.googleapis.com/request_latencies"
    for name, red in (("lat_p50_ms", "REDUCE_PERCENTILE_50"), ("lat_p99_ms", "REDUCE_PERCENTILE_99")):
        for s in series(a.project, tok, lat, flt, a.start, a.end, "ALIGN_DELTA", red):
            for p in s["points"]:
                rows[p["interval"]["endTime"]][name] = round(value(p), 1)

    cols = ["minute_end_utc", "mem_p50", "mem_p95", "mem_p99", "mem_max", "instances_active", "instances_idle",
            "req_2xx", "req_4xx", "req_5xx", "lat_p50_ms", "lat_p99_ms"]
    table = [{"minute_end_utc": t, **{c: rows[t].get(c, "") for c in cols[1:]}} for t in sorted(rows)]
    print("  ".join(f"{c:>14}" for c in cols))
    for r in table:
        print("  ".join(f"{str(r[c]):>14}" for c in cols))
    if a.out:
        Path(a.out).mkdir(parents=True, exist_ok=True)
        with open(Path(a.out) / "metrics.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(table)
    if not table:
        print("no points in this window (new points take 2-3 minutes to appear)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
