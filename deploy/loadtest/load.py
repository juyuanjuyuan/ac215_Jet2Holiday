"""Closed-loop load generator for the Claim Ledger API (M5-01.5). Standard library only, so it runs on any machine with python3.

A fixed number of workers each keep one HTTP(S) connection open and send read requests back to back: company ledger, claims, open
claims, peers, calibration, ladder, and POST /v1/predict on an open claim (cached predictions, no paid LLM call per request). With a
fixed number of workers, more API replicas show up as more requests per second and lower latency.

    python3 deploy/loadtest/load.py https://<host> --workers 24 --duration 600 --out docs/evidence/ms5/scaling/<run>
    python3 deploy/loadtest/load.py http://localhost:8080 --workers 4 --duration 20 --out /tmp/load   # a local check

Every --interval seconds it prints and writes one row to intervals.csv: UTC time, phase, requests, requests/s, errors, p50/p95/p99
latency in ms. --phase-file names a file whose first line is the current phase label (deploy/loadtest/scaling_demo.sh writes it when it
scales); summary.md has the same numbers per phase at the end. Every request carries X-Request-ID load-<run>-<worker>-<n>.
"""
from __future__ import annotations

import argparse
import csv
import http.client
import json
import signal
import ssl
import sys
import threading
import time
import urllib.parse
from pathlib import Path

RUN = time.strftime("%Y%m%dT%H%M%S", time.gmtime())
DEFAULT_CIK = "0000320193"   # Apple: served in every bundle since labels_20261106_r1


def percentile(values: list[float], q: float) -> float:
    if not values:
        return float("nan")
    s = sorted(values)
    return s[min(len(s) - 1, max(0, round(q / 100 * (len(s) - 1))))]


class Target:
    def __init__(self, base: str, timeout: float):
        u = urllib.parse.urlsplit(base.rstrip("/"))
        if u.scheme not in ("http", "https"):
            raise SystemExit(f"base URL must be http(s): {base}")
        self.https, self.host, self.prefix, self.timeout = u.scheme == "https", u.netloc, u.path, timeout
        self.ctx = ssl.create_default_context() if self.https else None

    def connect(self) -> http.client.HTTPConnection:
        if self.https:
            return http.client.HTTPSConnection(self.host, timeout=self.timeout, context=self.ctx)
        return http.client.HTTPConnection(self.host, timeout=self.timeout)


def request(conn: http.client.HTTPConnection, method: str, path: str, body: bytes | None, rid: str) -> int:
    headers = {"Accept": "application/json", "X-Request-ID": rid, "Connection": "keep-alive"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    conn.request(method, path, body=body, headers=headers)
    r = conn.getresponse()
    r.read()
    return r.status


def discover(t: Target, cik: str) -> list[tuple[str, str, bytes | None]]:
    """The request mix: fixed read paths plus POST /v1/predict on one open claim the API serves (if any)."""
    p = t.prefix
    mix: list[tuple[str, str, bytes | None]] = [
        ("GET", f"{p}/v1/companies/{cik}/ledger", None),
        ("GET", f"{p}/v1/companies/{cik}/claims?metric=revenue&limit=100", None),
        ("GET", f"{p}/v1/claims?state=open&limit=20", None),
        ("GET", f"{p}/v1/companies/{cik}/peers", None),
        ("GET", f"{p}/v1/calibration?metric=revenue&set=development", None),
        ("GET", f"{p}/v1/ladder?metric=revenue", None),
    ]
    conn = t.connect()
    try:
        conn.request("GET", f"{p}/v1/claims?state=open&limit=5", headers={"X-Request-ID": f"load-{RUN}-discover"})
        r = conn.getresponse()
        body = json.loads(r.read() or b"{}")
        items = body.get("items") or body.get("claims") or body.get("data") or []
        if r.status == 200 and items and items[0].get("claim_id"):
            mix.append(("POST", f"{p}/v1/predict", json.dumps({"claim_id": items[0]["claim_id"]}).encode()))
        else:
            print(f"no open claim found (HTTP {r.status}): POST /v1/predict is not in the mix", file=sys.stderr)
    finally:
        conn.close()
    return mix


class Recorder:
    def __init__(self):
        self.lock = threading.Lock()
        self.window: list[tuple[float, bool]] = []          # (latency ms, ok) since the last interval
        self.by_phase: dict[str, list[tuple[float, bool]]] = {}
        self.phase = "start"
        self.errors: dict[str, int] = {}

    def add(self, ms: float, ok: bool, err: str | None = None):
        with self.lock:
            self.window.append((ms, ok))
            self.by_phase.setdefault(self.phase, []).append((ms, ok))
            if err:
                self.errors[err] = self.errors.get(err, 0) + 1

    def take(self) -> list[tuple[float, bool]]:
        with self.lock:
            w, self.window = self.window, []
            return w


def worker(i: int, t: Target, mix, rec: Recorder, stop: threading.Event):
    conn, n = t.connect(), 0
    while not stop.is_set():
        method, path, body = mix[(i + n) % len(mix)]
        n += 1
        start = time.perf_counter()
        try:
            status = request(conn, method, path, body, f"load-{RUN}-{i}-{n}")
            rec.add((time.perf_counter() - start) * 1000, 200 <= status < 300, None if status < 400 else f"HTTP {status}")
        except Exception as e:   # connection reset, timeout: count it, reconnect
            rec.add((time.perf_counter() - start) * 1000, False, type(e).__name__)
            conn.close()
            conn = t.connect()
            time.sleep(0.2)
    conn.close()


def stats(rows: list[tuple[float, bool]], seconds: float) -> dict:
    lat = [ms for ms, ok in rows if ok]
    return {"requests": len(rows), "rps": round(len(rows) / seconds, 2) if seconds > 0 else 0.0,
            "errors": sum(not ok for _, ok in rows),
            "p50_ms": round(percentile(lat, 50), 1), "p95_ms": round(percentile(lat, 95), 1), "p99_ms": round(percentile(lat, 99), 1)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base_url")
    ap.add_argument("--workers", type=int, default=24, help="concurrent connections (default 24)")
    ap.add_argument("--duration", type=float, default=300, help="seconds (default 300)")
    ap.add_argument("--interval", type=float, default=10, help="seconds per reported row (default 10)")
    ap.add_argument("--timeout", type=float, default=30, help="per-request timeout in seconds (default 30)")
    ap.add_argument("--cik", default=DEFAULT_CIK, help=f"company for the ledger, claims and peers paths (default {DEFAULT_CIK})")
    ap.add_argument("--phase-file", help="file whose first line is the current phase label")
    ap.add_argument("--out", help="directory for intervals.csv and summary.md")
    a = ap.parse_args()

    # a script that started this in the background stops it with SIGTERM (background jobs of a non-interactive shell ignore SIGINT)
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    t = Target(a.base_url, a.timeout)
    mix = discover(t, a.cik)
    print(f"run {RUN}: {a.workers} workers for {a.duration:.0f} s against {a.base_url}; mix: "
          + ", ".join(f"{m} {p.split('?')[0]}" for m, p, _ in mix), flush=True)
    out = Path(a.out) if a.out else None
    if out:
        out.mkdir(parents=True, exist_ok=True)
    rec, stop = Recorder(), threading.Event()

    def read_phase() -> str:
        if not a.phase_file:
            return "steady"
        try:
            return (Path(a.phase_file).read_text().splitlines() or ["start"])[0].strip() or "start"
        except OSError:
            return "start"

    rec.phase = read_phase()
    threads = [threading.Thread(target=worker, args=(i, t, mix, rec, stop), daemon=True) for i in range(a.workers)]
    t0 = time.time()
    for th in threads:
        th.start()
    fields = ["utc", "elapsed_s", "phase", "requests", "rps", "errors", "p50_ms", "p95_ms", "p99_ms"]
    f = open(out / "intervals.csv", "w", newline="") if out else None
    w = csv.DictWriter(f, fieldnames=fields) if f else None
    if w:
        w.writeheader()
    print("  ".join(f"{h:>9}" for h in fields), flush=True)
    last = t0
    try:
        while time.time() - t0 < a.duration:
            time.sleep(max(0.0, min(a.interval, a.duration - (time.time() - t0))))
            now = time.time()
            row = {"utc": time.strftime("%H:%M:%S", time.gmtime(now)), "elapsed_s": round(now - t0), "phase": rec.phase,
                   **stats(rec.take(), now - last)}
            last = now
            print("  ".join(f"{str(row[h]):>9}" for h in fields), flush=True)
            if w:
                w.writerow(row)
                f.flush()
            rec.phase = read_phase()
    except KeyboardInterrupt:
        pass
    stop.set()
    for th in threads:
        th.join(timeout=a.timeout + 5)
    if f:
        f.close()

    # per-phase summary (the phase is the label at the time each request finished)
    lines = [f"# Load summary, run {RUN}", "",
             f"Target {a.base_url}; {a.workers} workers (closed loop); {round(time.time() - t0)} s; started "
             f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t0))}.", "",
             "Requests per second are over the whole phase (including the time pods were starting or stopping).", "",
             "| phase | requests | errors | error rate | p50 ms | p95 ms | p99 ms |", "|---|---|---|---|---|---|---|"]
    for phase, rows in rec.by_phase.items():
        s = stats(rows, 1)
        rate = f"{100 * s['errors'] / s['requests']:.2f}%" if s["requests"] else "-"
        lines.append(f"| {phase} | {s['requests']} | {s['errors']} | {rate} | {s['p50_ms']} | {s['p95_ms']} | {s['p99_ms']} |")
    if rec.errors:
        lines += ["", "Errors by kind: " + ", ".join(f"{k} {v}" for k, v in sorted(rec.errors.items()))]
    text = "\n".join(lines) + "\n"
    print("\n" + text)
    if out:
        (out / "summary.md").write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
