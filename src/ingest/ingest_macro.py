"""Original-agency macro snapshots (ADR-0009). Run from the repository root.

fetch downloads/caches exact response bytes; check rebuilds evidence offline;
upload is a separate create-only operation; verify downloads only this snapshot
and checks every published byte hash. No FRED, model features or claim joins.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlparse, urlencode
import uuid
import xml.etree.ElementTree as ET
import zipfile

import requests
import yaml

from ingest_edgar import RawStore

HERE = Path(__file__).resolve().parent
DEFAULT_CONFIG = HERE / "config/macro.yaml"
FETCHER = "macro-v0.1"
NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
ALLOWED_HOSTS = {"apps.bea.gov", "www.bea.gov", "api.bls.gov", "www.bls.gov",
                 "www.census.gov", "www.federalreserve.gov", "home.treasury.gov",
                 "oui.doleta.gov"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def encode(obj) -> bytes:
    return (json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()


def validate_request(spec: dict) -> None:
    """No credentials, arbitrary hosts, path escapes or unapproved provider redirects."""
    u = urlparse(spec["url"])
    if u.scheme != "https" or u.hostname not in ALLOWED_HOSTS or u.username or u.password:
        raise ValueError("request must use an approved official HTTPS host")
    if re.search(r"api.?key|token|password|secret|authorization", json.dumps(spec), re.I):
        raise ValueError("credentials are not accepted in macro source configuration")
    for key in ("provider", "dataset", "file"):
        if key in spec and not re.fullmatch(r"[A-Za-z0-9_.-]+", str(spec[key])):
            raise ValueError(f"unsafe {key}")
        if spec.get(key) in (".", ".."):
            raise ValueError(f"unsafe {key}")


def source_specs(cfg: dict) -> list[dict]:
    specs = list(cfg["sources"])
    t = cfg["treasury"]
    for year in range(int(cfg["observation_start"][:4]), cfg["end_year"] + 1):
        for curve, opts in t["curves"].items():
            specs.append({"provider": "treasury", "dataset": "yield-curves", "kind": "treasury",
                          "curve": curve, "field": opts["field"], "year": year,
                          "file": f"{curve}_{year}.xml", "url": t["url"],
                          "params": {"data": opts["data"], "field_tdr_date_value": str(year)}})
    # Release indexes supplement the histories; a blocked index is an explicit
    # availability gap, never evidence that the statistical history is missing.
    specs += [{**s, "kind": "documentation", "optional": True} for s in cfg["documentation"]]
    for s in specs:
        validate_request(s)
    return specs


class HttpClient:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "ClaimLedger AC215 original-agency macro acquisition"
        self.last_request = 0.0

    def get(self, spec: dict) -> tuple[bytes, dict]:
        validate_request(spec)
        for attempt in range(4):
            time.sleep(max(0, 0.5 - (time.monotonic() - self.last_request)))
            self.last_request = time.monotonic()
            kw = {k: spec[k] for k in ("params", "json") if k in spec}
            if "form" in spec:
                kw["data"] = spec["form"]
            try:
                # Handle redirects ourselves, before contacting a new host.
                url = spec["url"]
                for redirect in range(6):
                    response = self.session.request(spec.get("method", "GET"), url,
                                                    timeout=(15, 90), allow_redirects=False, **kw)
                    if response.status_code not in (301, 302, 303, 307, 308):
                        break
                    from urllib.parse import urljoin
                    url = urljoin(url, response.headers["Location"])
                    validate_request({"url": url})
                else:
                    raise ValueError("too many redirects")
                if response.status_code in (429, 500, 502, 503, 504):
                    if attempt < 3:
                        time.sleep(min(2 ** (attempt + 1), 8))
                        continue
                response.raise_for_status()
                meta = {"retrieved_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                        "response_url": response.url, "content_type": response.headers.get("Content-Type", ""),
                        "http_date": response.headers.get("Date", ""),
                        "http_last_modified": response.headers.get("Last-Modified", ""),
                        "http_etag": response.headers.get("ETag", "")}
                return response.content, meta
            except (requests.Timeout, requests.ConnectionError):
                if attempt == 3:
                    raise RuntimeError("official source connection failed") from None
                time.sleep(2 ** (attempt + 1))
        raise RuntimeError("official source retries exhausted")


def xlsx_sheets(data: bytes):
    """Read source cells with stdlib only, without altering the original workbook."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if z.testzip():
            raise ValueError("corrupt workbook")
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            shared = ["".join(n.itertext()) for n in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        rels = {r.attrib["Id"]: r.attrib["Target"]
                for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        for sheet in ET.fromstring(z.read("xl/workbook.xml")).find("s:sheets", NS):
            rid = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
            target = rels[rid]
            target = target.lstrip("/") if target.startswith("/") else "xl/" + target
            rows = []
            for row in ET.fromstring(z.read(target)).findall(".//s:sheetData/s:row", NS):
                cells = {}
                for cell in row:
                    v = cell.find("s:v", NS)
                    text = v.text or "" if v is not None else "".join(cell.itertext())
                    if cell.attrib.get("t") == "s":
                        text = shared[int(text)]
                    cells[re.sub(r"\d", "", cell.attrib["r"])] = text
                rows.append(cells)
            yield sheet.attrib["name"], rows


def numeric(value: str) -> bool:
    try:
        return Decimal(str(value).replace(",", "")).is_finite()
    except InvalidOperation:
        return False


def summary(points: list[tuple[str, str]], start: str) -> dict:
    """Observation dates describe periods, never their availability."""
    records = sorted((d, str(v)) for d, v in points if d >= start and numeric(v))
    if not records:
        raise ValueError("no numeric observations in requested window")
    dates = [d for d, _ in records]
    if len(dates) != len(set(dates)):
        raise ValueError("duplicate observation periods")
    return {"rows_in_window": len(records), "observation_min": dates[0], "observation_max": dates[-1],
            "first": {"period": dates[0], "value": records[0][1]},
            "last": {"period": dates[-1], "value": records[-1][1]}}


def missing_periods(points: list[tuple[str, str]], start: str, frequency: str) -> list[str]:
    """Report absent monthly/quarterly periods inside coverage; never fill them."""
    dates = sorted(d for d, v in points if d >= start and numeric(v))
    if not dates or frequency not in ("M", "Q"):
        return []
    present = set(dates)
    date, end = dt.date.fromisoformat(dates[0]), dt.date.fromisoformat(dates[-1])
    step, missing = (1 if frequency == "M" else 3), []
    while date <= end:
        if date.isoformat() not in present:
            missing.append(date.isoformat())
        month = date.month - 1 + step
        date = dt.date(date.year + month // 12, month % 12 + 1, 1)
    return missing


def inspect_source(spec: dict, data: bytes, cfg: dict) -> tuple[dict, dict]:
    """Return indicator observations and auxiliary evidence, without inventing vintages."""
    kind = spec["kind"]
    selected = {k: v for k, v in cfg["indicators"].items()
                if v["provider"] == spec["provider"] and v["dataset"] == spec["dataset"]}
    points, extra = {}, {}
    if kind == "documentation":
        if b"<html" not in data.lower() and b"<!doctype" not in data.lower():
            raise ValueError("expected source HTML documentation")
        return {}, {"kind": "release_documentation"}
    if kind == "bls":
        obj = json.loads(data)
        if obj.get("status") != "REQUEST_SUCCEEDED":
            raise ValueError("BLS did not return REQUEST_SUCCEEDED")
        series = {s["seriesID"]: s["data"] for s in obj["Results"]["series"]}
        if set(series) != set(spec["json"]["seriesid"]):
            raise ValueError("BLS response omitted requested series")
        for key, item in selected.items():
            points[key] = [(f"{r['year']}-{int(r['period'][1:]):02d}-01", r["value"])
                           for r in series[item["code"]] if re.fullmatch(r"M(0[1-9]|1[0-2])", r["period"])]
    elif kind in ("bea", "retail", "orders", "gdp-vintages"):
        sheets = dict(xlsx_sheets(data))
        if kind == "bea":
            for key, item in selected.items():
                rows = sheets[item["sheet"]]
                periods = next(r for r in rows if any(re.fullmatch(r"\d{4}[QM]\d{1,2}", v) for v in r.values()))
                row = next(r for r in rows if r.get("C") == item["code"])
                def date(p):
                    year, typ, number = re.fullmatch(r"(\d{4})([QM])(\d+)", p).groups()
                    month = (int(number) - 1) * 3 + 1 if typ == "Q" else int(number)
                    return f"{year}-{month:02d}-01"
                points[key] = [(date(p), row.get(col, "")) for col, p in periods.items()
                               if re.fullmatch(r"\d{4}[QM]\d{1,2}", p)]
                extra.setdefault("release_labels", {})[key] = [v for r in rows[:7] for v in r.values()
                                                               if v.startswith("Data published")]
        elif kind == "retail":
            vals = []
            for year, rows in sheets.items():
                if not re.fullmatch(r"\d{4}", year):
                    continue
                adjusted = False
                for row in rows:
                    label = row.get("B", "").strip()
                    if label.startswith("ADJUSTED"):
                        adjusted = True
                    if label.startswith("NOT ADJUSTED"):
                        adjusted = False
                    if adjusted and label.lower() == "retail and food services sales, total":
                        vals += [(f"{year}-{m:02d}-01", row.get(chr(66 + m), "")) for m in range(1, 13)]
            points["RSAFS"] = vals
        elif kind == "orders":
            points["NEWORDER"] = [(f"{row['B']}-{m:02d}-01", row.get(chr(66 + m), ""))
                                  for rows in sheets.values() for row in rows if row.get("A") == "ANXANO"
                                  for m in range(1, 13)]
        else:
            quarter, revisions = None, []
            for row in sheets["Vintage History"]:
                if re.fullmatch(r"\d{4}Q[1-4]", row.get("A", "")):
                    quarter = row["A"]
                if quarter and numeric(row.get("E", "")) and row.get("G"):
                    revisions.append({"quarter": quarter, "release_label": row.get("B"),
                                      "real_gdp_growth_percent": row["E"], "release_date_text": row["G"]})
            if not revisions:
                raise ValueError("no GDP vintage evidence")
            extra = {"kind": "vintage_history", "rows": len(revisions),
                     "note": "GDP growth/current-dollar vintages; not historical real-GDP level vintages",
                     "revision_examples": revisions[:6]}
    elif kind == "fed":
        member = "H15_data.xml" if spec["dataset"] == "h15" else "H10_data.xml"
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.testzip():
                raise ValueError("corrupt Fed ZIP")
            root = ET.fromstring(z.read(member))
        series = {s.attrib["SERIES_NAME"]: s for s in root.iter() if s.tag.endswith("Series")}
        for key, item in selected.items():
            s = series[item["code"]]
            points[key] = [(o.attrib["TIME_PERIOD"], o.attrib["OBS_VALUE"]) for o in s
                           if o.tag.endswith("Obs") and o.attrib.get("OBS_STATUS") == "A"]
            extra.setdefault("source_attributes", {})[key] = s.attrib
    elif kind == "g17":
        vals = []
        for line in data.decode("utf-8-sig").splitlines():
            tokens = line.split()
            if len(tokens) >= 3 and tokens[0] == '"B50001"' and re.fullmatch(r"\d{4}", tokens[1]):
                vals += [(f"{tokens[1]}-{m:02d}-01", value) for m, value in enumerate(tokens[2:14], 1)]
        points["INDPRO"] = vals
    elif kind == "claims":
        root = ET.fromstring(data)
        if root.tag != "r539cyNational":
            raise ValueError("expected national DOL claims XML")
        points["ICSA"] = [(dt.datetime.strptime(w.findtext("weekEnded"), "%m/%d/%Y").date().isoformat(),
                           w.findtext("InitialClaims/SA")) for w in root.findall("week")]
        extra["rundate"] = root.attrib.get("rundate")
    elif kind == "treasury":
        root = ET.fromstring(data)
        ns = {"a": "http://www.w3.org/2005/Atom", "d": "http://schemas.microsoft.com/ado/2007/08/dataservices"}
        vals = []
        for e in root.findall("a:entry", ns):
            date = e.find(".//d:NEW_DATE", ns)
            value = e.find(f".//d:{spec['field']}", ns)
            if date is not None and value is not None and value.text and numeric(value.text):
                if int(date.text[:4]) != spec["year"]:
                    raise ValueError("Treasury returned wrong year")
                vals.append((date.text[:10], value.text))
        if not vals:
            raise ValueError("Treasury response has no target 5-year observations")
        extra = {"kind": "derived_inputs", "curve": spec["curve"], "points": vals}
    else:
        raise ValueError(f"unsupported source kind {kind}")
    for key, vals in points.items():
        summary(vals, cfg["observation_start"])
    return points, extra


def request_id(spec: dict) -> str:
    return sha(encode({k: spec[k] for k in ("url", "method", "params", "json", "form") if k in spec}))


def t5yie_csv(curves: dict, snapshot: str) -> tuple[bytes, list, dict]:
    """Exact decimal subtraction on matching dates; never impute missing rates."""
    common = sorted(curves["nominal"].keys() & curves["real"].keys())
    if not common:
        raise ValueError("no matching nominal/real 5-year inputs")
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["observation_date", "nominal_5y", "real_5y", "breakeven_pp", "source_snapshot"])
    vals = []
    for date in common:
        n, r = curves["nominal"][date], curves["real"][date]
        value = str(Decimal(n) - Decimal(r))
        writer.writerow([date, n, r, value, snapshot])
        vals.append((date, value))
    evidence = {"formula": "BC_5YEAR minus TC_5YEAR; percentage points; no imputation",
                "nominal_dates": len(curves["nominal"]), "real_dates": len(curves["real"]),
                "unmatched_dates": len(curves["nominal"].keys() ^ curves["real"].keys())}
    return stream.getvalue().encode(), vals, evidence


def fetch(cfg: dict, out: Path, snapshot: str, offline: bool = False, client=None) -> dict:
    if not re.fullmatch(r"macro_\d{8}_r\d+", snapshot):
        raise ValueError("snapshot must be macro_YYYYMMDD_rN")
    client = client or HttpClient()
    out.mkdir(parents=True, exist_ok=True)
    prior_path = out / "manifest.json"
    prior_gaps = {g["file"]: g for g in json.loads(prior_path.read_text()).get("gaps", [])} if prior_path.exists() else {}
    artifacts, all_points, curves, evidence, failures, gaps = [], {}, {"nominal": {}, "real": {}}, [], [], []
    for spec in source_specs(cfg):
        rel = Path("raw") / spec["provider"] / spec["dataset"] / spec["file"]
        path = out / rel
        sidecar = path.with_name(path.name + ".http.json")
        if spec.get("optional") and not path.exists() and rel.as_posix() in prior_gaps:
            gaps.append(prior_gaps[rel.as_posix()])
            continue
        try:
            if path.exists():
                http = json.loads(sidecar.read_text())
                data = path.read_bytes()
                if http["request_id"] != request_id(spec) or http["sha256"] != sha(data):
                    raise ValueError("cached bytes/request do not match sidecar")
            else:
                if offline:
                    raise FileNotFoundError(f"missing cached {rel}")
                data, http = client.get(spec)
                # Validate before accepting a successful HTTP response as data.
                inspect_source(spec, data, cfg)
                path.parent.mkdir(parents=True, exist_ok=True)
                http.update({"request_id": request_id(spec), "sha256": sha(data)})
                path.write_bytes(data)
                sidecar.write_bytes(encode(http))
            points, extra = inspect_source(spec, data, cfg)
            for key, vals in points.items():
                all_points.setdefault(key, []).extend(vals)
            if spec["kind"] == "treasury":
                curves[spec["curve"]].update(dict(extra.pop("points")))
            if spec["kind"] == "gdp-vintages":
                evidence.append(extra)
            object_path = f"raw/macro/{spec['provider']}/{spec['dataset']}/{snapshot}/{spec['file']}"
            ids = sorted(points) or (["T5YIE"] if spec["kind"] == "treasury" else [])
            url = spec["url"] + ("?" + urlencode(spec["params"]) if "params" in spec else "")
            artifacts.append({"local_path": rel.as_posix(), "object_path": object_path,
                              "bytes": len(data), "sha256": sha(data), "provider": spec["provider"],
                              "dataset": spec["dataset"], "kind": spec["kind"], "indicator_ids": ids,
                              "source_url": url, "request": spec, "http": http, "evidence": extra})
            print(f"cached {rel}: {len(data)} bytes", flush=True)
        except Exception as e:
            target = gaps if spec.get("optional") else failures
            target.append({"file": rel.as_posix(), "error": type(e).__name__, "detail": str(e)[:250]})
            print(f"FAILED {rel}: {type(e).__name__}: {str(e)[:150]}", file=sys.stderr, flush=True)
    coverage = {}
    for key, item in cfg["indicators"].items():
        if key == "T5YIE":
            continue
        try:
            coverage[key] = {**item, **summary(all_points.get(key, []), cfg["observation_start"]),
                             "availability": "source release evidence required before historical feature joins",
                             "missing_periods": missing_periods(all_points.get(key, []), cfg["observation_start"], item["frequency"]),
                             "historical_vintages_complete": False}
        except ValueError as e:
            failures.append({"indicator": key, "detail": str(e)})
    if curves["nominal"].keys() & curves["real"].keys():
        data, vals, derived_evidence = t5yie_csv(curves, snapshot)
        path = out / "derived/t5yie.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        artifacts.append({"local_path": "derived/t5yie.csv", "object_path": f"processed/{snapshot}/macro/t5yie.csv",
                          "bytes": len(data), "sha256": sha(data), "provider": "claimledger", "dataset": "t5yie",
                          "kind": "derived", "indicator_ids": ["T5YIE"], "source_url": cfg["treasury"]["url"],
                          "evidence": derived_evidence})
        coverage["T5YIE"] = {**cfg["indicators"]["T5YIE"], **summary(vals, cfg["observation_start"]),
                             "historical_vintages_complete": False, "availability": "release time not inferred"}
    else:
        failures.append({"indicator": "T5YIE", "detail": "no matching nominal/real 5-year inputs"})
    gates = {"all_22_indicators": len(coverage) == 22, "required_source_failures_zero": not failures,
             "all_start_in_2011": all(c["observation_min"].startswith("2011-") for c in coverage.values()),
             "all_reach_2026": all(c["observation_max"].startswith("2026-") for c in coverage.values())}
    manifest = {"schema": 1, "snapshot": snapshot, "fetcher": FETCHER, "gates": gates,
                "config_sha256": sha(encode(cfg)), "collector_sha256": sha(Path(__file__).read_bytes()),
                "observation_start": cfg["observation_start"], "coverage": dict(sorted(coverage.items())),
                "excluded": cfg["excluded"], "artifacts": artifacts, "failures": failures, "gaps": gaps,
                "revision_policy": "TBD (D23); preserve latest revised histories; no later data backfilled to t0",
                "alignment": "By release/availability date, never observation month or retrieval time",
                "historical_vintages_complete": False, "vintage_evidence": evidence,
                "license": cfg["license"]}
    (out / "manifest.json").write_bytes(encode(manifest))
    return manifest


def load_verified(out: Path) -> dict:
    m = json.loads((out / "manifest.json").read_text())
    if m["failures"] or len(m["coverage"]) != 22:
        raise ValueError("publication refused: incomplete acquisition (need 22 indicators, no failures)")
    required_gates = {"all_22_indicators", "required_source_failures_zero", "all_start_in_2011", "all_reach_2026"}
    if set(m.get("gates", {})) != required_gates or not all(m["gates"].values()):
        raise ValueError("publication refused: coverage gate failed")
    if m["collector_sha256"] != sha(Path(__file__).read_bytes()):
        raise ValueError("collector changed since fetch; rebuild and verify manifest before publication")
    for a in m["artifacts"]:
        path = (out / a["local_path"]).resolve()
        if not path.is_relative_to(out.resolve()):
            raise ValueError("artifact escapes run directory")
        data = path.read_bytes()
        if sha(data) != a["sha256"] or len(data) != a["bytes"]:
            raise ValueError("artifact hash/size mismatch")
    return m


def upload(out: Path, bucket: str, dry_run: bool = False, client=None) -> dict:
    m = load_verified(out)
    store = RawStore(bucket, prefix="", dry_run=dry_run, client=client, fetcher=FETCHER)
    results = []
    for a in m["artifacts"]:
        meta = {"source_type": "macro-derived" if a["kind"] == "derived" else "macro-" + a["kind"],
                "source_url": a["source_url"], "license": m["license"], "snapshot": m["snapshot"],
                "provider": a["provider"], "indicator_ids": ",".join(a["indicator_ids"]),
                "historical_vintages_complete": "false", "revision_policy": "TBD-D23",
                "source_retrieved_at": a.get("http", {}).get("retrieved_at", ""),
                "http_last_modified": a.get("http", {}).get("http_last_modified", ""),
                "collector_sha256": m["collector_sha256"], "config_sha256": m["config_sha256"]}
        outcome = store.put(a["object_path"], (out / a["local_path"]).read_bytes(),
                            a.get("http", {}).get("content_type", "text/csv"), meta)
        results.append({"path": a["object_path"], "outcome": outcome, "sha256": a["sha256"], "bytes": a["bytes"]})
        if outcome == "conflict":
            raise ValueError("existing object differs; publication stopped without overwrite")
    manifest_path = f"raw/macro/_manifests/{m['snapshot']}/manifest.json"
    outcome = store.put(manifest_path, (out / "manifest.json").read_bytes(), "application/json",
                        {"source_type": "macro-manifest", "source_url": "repo:src/ingest/config/macro.yaml",
                         "license": m["license"], "snapshot": m["snapshot"], "collector_sha256": m["collector_sha256"]})
    if outcome == "conflict":
        raise ValueError("existing manifest differs; use a new snapshot id")
    results.append({"path": manifest_path, "outcome": outcome,
                    "sha256": sha((out / "manifest.json").read_bytes()), "bytes": (out / "manifest.json").stat().st_size})
    report = {"snapshot": m["snapshot"], "dry_run": dry_run, "stats": dict(store.stats), "objects": results,
              "manifest_path": manifest_path, "indicator_count": len(m["coverage"]),
              "historical_vintages_complete": False, "failures": [], "gaps": m.get("gaps", [])}
    if not dry_run:
        name = f"runs/macro_{m['snapshot']}_{uuid.uuid4().hex[:8]}.json"
        report["report_path"] = name
        store.put(name, encode(report), "application/json", {"source_type": "macro-run", "source_url": manifest_path,
                  "license": m["license"], "snapshot": m["snapshot"]})
    (out / ("upload_dry_run.json" if dry_run else "upload_report.json")).write_bytes(encode(report))
    return report


def verify(out: Path, bucket: str) -> dict:
    from google.cloud import storage
    m = load_verified(out)
    b = storage.Client().bucket(bucket)
    items = [(a["object_path"], a["sha256"]) for a in m["artifacts"]]
    items.append((f"raw/macro/_manifests/{m['snapshot']}/manifest.json", sha((out / "manifest.json").read_bytes())))
    total = 0
    for path, digest in items:
        blob = b.get_blob(path)
        if blob is None or (blob.metadata or {}).get("sha256") != digest:
            raise ValueError(f"missing object or metadata mismatch: {path}")
        data = blob.download_as_bytes()
        if sha(data) != digest:
            raise ValueError(f"published byte hash mismatch: {path}")
        total += len(data)
    result = {"verified_objects": len(items), "downloaded_bytes": total, "all_sha256_match": True}
    (out / "verification.json").write_bytes(encode(result))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["fetch", "check", "upload", "verify"])
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--snapshot", default="macro_20261015_r1")
    parser.add_argument("--bucket", default="claimledger")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if args.command in ("fetch", "check"):
        cfg = yaml.safe_load(args.config.read_text())
        previous = (args.out / "manifest.json").read_bytes() if args.command == "check" else None
        m = fetch(cfg, args.out, args.snapshot, offline=args.command == "check")
        if previous is not None and previous != encode(m):
            raise ValueError("offline replay differs from earlier manifest")
        print(json.dumps({"indicators": len(m["coverage"]), "artifacts": len(m["artifacts"]), "failures": m["failures"]}))
        return int(bool(m["failures"]))
    result = upload(args.out, args.bucket, args.dry_run) if args.command == "upload" else verify(args.out, args.bucket)
    print(json.dumps({k: v for k, v in result.items() if k != "objects"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
