import { vi } from "vitest";
import type { Claim, ClaimList, CompanyList, Ledger, PredictResponse, SnapshotProbability, Version } from "../api/types";

export const NOTICE = "Sample data. Not investment advice. A miss is not an accusation of bad faith.";

const notAvailable: SnapshotProbability = {
  status: "not_available", display: null, p_fulfilled: null, horizon: null, as_of: null, expected_release: null, model: null,
  model_version: null, previous: null, history: [], reason: "not a live claim",
};

export const version: Version = {
  api_version: "1.3.0", contract_version: "1.3.0", code_commit: "abc1234", data_version: "DATA_VERSION test",
  model_version: "m3-04-v0:test", processed_run: "proc_test",
};

export const companies: CompanyList = {
  data_version: "d", model_version: "m", n: 2, notice: NOTICE,
  items: [
    { cik: "0000789019", ticker: "MSFT", name: "Microsoft Corp", fye_month: 6, n_filings: 10, n_claims: 40 },
    { cik: "0000320193", ticker: "AAPL", name: "Apple Inc", fye_month: 9, n_filings: 12, n_claims: 296 },
  ],
};

export const ledger: Ledger = {
  data_version: "d", model_version: "m", cik: "0000320193", ticker: "AAPL", peer_group: "all other companies", n_rows: 2,
  note: "Rates are over scored claims only.", notice: NOTICE,
  rows: [
    {
      metric_family: "revenue", horizon: "quarter", n_claims: 30, n_scored: 17, n_fulfilled: 15, n_not_fulfilled: 2, n_withdrawn: 0,
      fulfilled_rate: 15 / 17, interval: { low: 0.66, high: 0.97, level: 0.95, method: "wilson" },
      peer: { n_companies: 40, n_scored: 900, n_fulfilled: 780, fulfilled_rate: 780 / 900, interval: { low: 0.84, high: 0.89, level: 0.95, method: "wilson" } },
    },
    {
      metric_family: "gross_margin", horizon: "quarter", n_claims: 5, n_scored: 3, n_fulfilled: 2, n_not_fulfilled: 1, n_withdrawn: 0,
      fulfilled_rate: 2 / 3, interval: { low: 0.21, high: 0.94, level: 0.95, method: "wilson" },
      peer: { n_companies: 0, n_scored: 0, n_fulfilled: 0, fulfilled_rate: null, interval: null },
    },
  ],
};

export function makeClaim(over: Partial<Claim> = {}): Claim {
  return {
    claim_id: "003282994f52de5a4694#1",
    cik: "0000320193",
    ticker: "AAPL",
    claim: {
      metric_family: "revenue", metric_text: "net sales", basis: "GAAP", target_period: "FY2016Q2", target_period_kind: "quarter",
      horizon: "quarter", comparison: "level", base_period: null,
      guidance: { op: "range", value: null, low: 50e9, high: 53e9, unit: "usd" }, conditionality: null,
    },
    source: {
      accession: "0001193125-16-438421", form: "8-K", t0_date: "2016-01-26", sent_id: "s1",
      text: "We expect revenue to be between $50 billion and $53 billion.", filing_url: "https://www.sec.gov/Archives/x.htm",
    },
    scorable: true,
    verdict: { status: "not_fulfilled", reason: "reported revenue below the low end of the range" },
    actual: {
      status: "available", value: 50.56e9, base_value: null, unit: "usd", fact_accession: "a", reported_on: "2016-04-26",
      filing_url: "https://www.sec.gov/Archives/y.htm", reason: null,
    },
    prediction: {
      status: "not_available", source: "m2_09_numeric_baselines", unit: "usd", baselines: [], reason: "label store",
      model: {
        status: "available", model_version: "m3-04-v0:test", kind: "number", value: 51.2e9, low: 49e9, high: 54e9, level: 0.8,
        unit: "usd", fit: "fold_2016", note: null, as_of: "2016-01-26", first_issue_id: null, reason: null,
      },
    },
    dynamic: notAvailable,
    analyst_probability: notAvailable,
    combined_probability: notAvailable,
    family_probability: {
      status: "not_available", display: null, family: "revenue", p_fulfilled: null, base_rate: null, as_of: null, model_version: null,
      reason: "not a live claim",
    },
    resolver_version: "resolver_test",
    ...over,
  };
}

export function claimList(items: Claim[]): ClaimList {
  return {
    data_version: "d", model_version: "m", cik: "0000320193",
    counts: { propositions: items.length, scored: items.length, by_status: { not_fulfilled: items.length } },
    total: items.length, limit: 500, offset: 0, n: items.length, items, note: null, notice: NOTICE,
  };
}

type Handler = (url: URL, init?: RequestInit) => { status?: number; body: unknown } | undefined;

/** Replaces fetch: each handler sees the request URL and may answer; unanswered paths are a 404 in the API's error shape. */
export function mockApi(...handlers: Handler[]) {
  const calls: string[] = [];
  const bodies: unknown[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    calls.push(url.pathname + url.search);
    if (init?.body) bodies.push(JSON.parse(String(init.body)));
    for (const h of handlers) {
      const r = h(url, init);
      if (r) return new Response(JSON.stringify(r.body), { status: r.status ?? 200, headers: { "Content-Type": "application/json" } });
    }
    const body = { error: { status: 404, code: "not_found", message: `no route ${url.pathname}`, request_id: "req-404" }, data_version: "d", model_version: "m" };
    return new Response(JSON.stringify(body), { status: 404, headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, bodies, fetchMock };
}

export const standard: Handler[] = [
  (u) => (u.pathname === "/api/v1/version" ? { body: version } : undefined),
  (u) => (u.pathname === "/api/v1/companies" ? { body: companies } : undefined),
  (u) => (u.pathname === "/api/v1/companies/0000320193/ledger" ? { body: ledger } : undefined),
  (u) => (u.pathname === "/api/v1/companies/0000320193/claims" ? { body: claimList([makeClaim()]) } : undefined),
  (u) => (u.pathname === "/api/v1/claims/003282994f52de5a4694%231" ? { body: { data_version: "d", model_version: "m", notice: NOTICE, item: makeClaim() } } : undefined),
];

export function predictResponse(over: Partial<PredictResponse> = {}): PredictResponse {
  const c = makeClaim();
  return {
    data_version: "d", model_version: "m", claim_id: "5ec5dd2ac2e27a0309f1#1", status: "available",
    target: { metric_family: "revenue", target_period: "FY2026Q3", horizon: "quarter", t0_date: "2026-07-30" },
    threshold: { op: "between", value: null, low: 197e9, high: 202e9, unit: "usd" },
    prediction: {
      kind: "probability", p_fulfilled: 0.9881, interval: { low: 0.9576, high: 0.9967, level: 0.95, method: "wilson" }, n: 168,
      method: "baseline: development base rate of the metric family (claims issued before 2025-01-01)", as_of: "2026-07-30",
      outcome: { ...c.prediction.model, status: "not_available", value: null, low: null, high: null, reason: "no M3-04 predictions in this deployment" },
    },
    dynamic: c.dynamic, analyst_probability: c.analyst_probability, combined_probability: c.combined_probability,
    reason: null, notice: NOTICE, input: null, explanation: null,
    ...over,
  };
}
