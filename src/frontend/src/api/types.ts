// Types of the fields the frontend reads, written from docs/api/openapi.yaml (contract 1.3.0, ADR-0021). A field the API removes or
// renames shows up here as a type error at build time; the contract marks the fields the page reads with `x-frontend: true`.

export type MetricFamily = "revenue" | "gross_margin" | "capex" | "other" | "none";
export type Horizon = "quarter" | "half" | "year";
export type VerdictStatus = "fulfilled" | "not_fulfilled" | "withdrawn" | "indeterminate" | "not_scored" | "not_resolved";
export type Availability = "available" | "not_available" | "withheld";

export interface Interval {
  low: number;
  high: number;
  level: number;
  method: "wilson";
}

export interface ApiErrorBody {
  error: { status: number; code: string; message: string; request_id: string };
  data_version: string;
  model_version: string;
}

export interface Version {
  api_version: string;
  contract_version: string;
  code_commit: string;
  data_version: string;
  model_version: string;
  processed_run: string | null;
}

export interface Company {
  cik: string;
  ticker: string | null;
  name: string | null;
  fye_month: number | null;
  n_filings: number;
  n_claims: number;
}

export interface CompanyList {
  data_version: string;
  model_version: string;
  n: number;
  items: Company[];
  notice: string;
}

export interface Guidance {
  op: string | null;
  value: number | null;
  low: number | null;
  high: number | null;
  unit: string | null;
}

export interface Baseline {
  id: "b1" | "b2" | "b3" | "b4";
  name: string;
  kind: "probability" | "number";
  value: number | null;
  p_fulfilled: number | null;
  implied_fulfilled: boolean | null;
  note: string | null;
}

export interface ModelEstimate {
  status: Availability;
  model_version: string | null;
  kind: "number";
  value: number | null;
  low: number | null;
  high: number | null;
  level: number | null;
  unit: "usd" | "pct" | null;
  fit: string | null;
  note: string | null;
  as_of: string | null;
  first_issue_id: string | null;
  reason: string | null;
}

export interface Snapshot {
  as_of: string;
  horizon: string;
  p_fulfilled: number;
}

export interface SnapshotProbability {
  status: Availability;
  display: "shown" | "reported_only" | null;
  p_fulfilled: number | null;
  horizon: string | null;
  as_of: string | null;
  expected_release: string | null;
  model: string | null;
  model_version: string | null;
  previous: Snapshot | null;
  history: Snapshot[];
  reason: string | null;
}

export interface FamilyProbability {
  status: Availability;
  display: "shown" | "reported_only" | null;
  family: string | null;
  p_fulfilled: number | null;
  base_rate: { p_fulfilled: number; n: number; interval: Interval } | null;
  as_of: string | null;
  model_version: string | null;
  reason: string | null;
}

export interface Claim {
  claim_id: string;
  cik: string;
  ticker: string | null;
  claim: {
    metric_family: string | null;
    metric_text: string | null;
    basis: string | null;
    target_period: string | null;
    target_period_kind: string | null;
    horizon: Horizon | null;
    comparison: string | null;
    base_period: string | null;
    guidance: Guidance;
    conditionality: string | null;
  };
  source: {
    accession: string | null;
    form: string | null;
    t0_date: string | null;
    sent_id: string | null;
    text: string | null;
    filing_url: string | null;
  };
  scorable: boolean;
  verdict: { status: VerdictStatus; reason: string | null };
  actual: {
    status: "available" | "not_available";
    value: number | null;
    base_value: number | null;
    unit: string | null;
    fact_accession: string | null;
    reported_on: string | null;
    filing_url: string | null;
    reason: string | null;
  };
  prediction: {
    status: "available" | "not_available";
    source: string;
    unit: string | null;
    baselines: Baseline[];
    reason: string | null;
    model: ModelEstimate;
  };
  dynamic: SnapshotProbability;
  analyst_probability: SnapshotProbability;
  combined_probability: SnapshotProbability;
  family_probability: FamilyProbability;
  resolver_version: string | null;
}

export interface ClaimList {
  data_version: string;
  model_version: string;
  cik: string;
  counts: { propositions: number; scored: number; by_status: Record<string, number> };
  total: number;
  limit: number;
  offset: number;
  n: number;
  items: Claim[];
  note: string | null;
  notice: string;
}

export interface ClaimDetail {
  data_version: string;
  model_version: string;
  item: Claim;
  notice: string;
}

export interface PeerRate {
  n_companies: number;
  n_scored: number;
  n_fulfilled: number;
  fulfilled_rate: number | null;
  interval: Interval | null;
}

export interface LedgerRow {
  metric_family: string | null;
  horizon: Horizon | null;
  n_claims: number;
  n_scored: number;
  n_fulfilled: number;
  n_not_fulfilled: number;
  n_withdrawn: number;
  fulfilled_rate: number | null;
  interval: Interval | null;
  peer: PeerRate;
}

export interface Ledger {
  data_version: string;
  model_version: string;
  cik: string;
  ticker: string | null;
  peer_group: string;
  n_rows: number;
  rows: LedgerRow[];
  note: string;
  notice: string;
}
