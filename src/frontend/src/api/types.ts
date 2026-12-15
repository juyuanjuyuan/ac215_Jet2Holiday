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

/** Contract 1.5.0 (ADR-0051): a probability an earlier weekly serving run published, as it was shown then. */
export interface PublishedSnapshot {
  as_of: string;
  horizon: string;
  p_fulfilled: number;
  model_version: string;
  serving_run: string;
}

/**
 * Contract 1.6.0 (ADR-0052): something the company filed between the claim date and the current snapshot: a 10-Q / 10-K report or a
 * later mention of the same guidance. Derived by the API from the served claims and filings, so a report that carries no claim is missed.
 */
export interface DynamicEvent {
  date: string;
  kind: "guidance_reaffirmed" | "guidance_updated" | "quarter_reported";
  source_id: string;
  filing_url: string | null;
  form: string | null;
  fiscal_period: "Q1" | "Q2" | "Q3" | "FY" | null;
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
  published?: PublishedSnapshot[];   // added in 1.5.0, on `dynamic` only; absent from an older API
  events?: DynamicEvent[];   // added in 1.6.0, on `dynamic` only; absent from an older API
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
    resolvability_tier?: number | null;     // added in 1.4.0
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
  verdict: {
    status: VerdictStatus;
    reason: string | null;
    // added in 1.4.0
    source?: "xbrl" | "company_release" | "sec_filing_text" | "web" | null;
    evidence?: {
      kind: "xbrl_fact" | "sec_sentence" | "web_page";
      accession: string | null;
      sent_id: string | null;
      quote: string | null;
      url: string | null;
      filing_url: string | null;
      retrieved_at: string | null;
      content_hash: string | null;
    }[];
    resolved_at?: string | null;
    directional?: { status: VerdictStatus; reason: string | null; direction: "increase" | "decrease" | "flat" | null };
  };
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
  explanation?: ExplanationRef | null;      // added in 1.4.0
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

// ---- added in contract 1.4.0 (M4-05, ADR-0048): claim search and a typed claim for POST /v1/predict ----

export interface ClaimSearch {
  data_version: string;
  model_version: string;
  total: number;
  limit: number;
  offset: number;
  n: number;
  items: Claim[];
  note: string | null;
  notice: string;
}

export interface PredictClaimInput {
  cik: string;
  metric_family: "revenue" | "gross_margin" | "capex";
  target_period: string;
  comparison: "level" | "yoy_pct";
  guidance: { op: "=" | ">=" | "<=" | "between"; value?: number; low?: number; high?: number; unit?: "usd" | "pct" };
}

export interface ExplanationRef {
  status: string;
  kind: string | null;
  href: string | null;
}

export interface PredictResponse {
  data_version: string;
  model_version: string;
  claim_id: string;
  status: "available" | "insufficient_support" | "withheld";
  target: { metric_family: string | null; target_period: string | null; horizon: Horizon | null; t0_date: string | null };
  threshold: Guidance;
  prediction: {
    kind: "probability";
    p_fulfilled: number;
    interval: Interval;
    n: number;
    method: string;
    as_of: string;
    outcome: ModelEstimate;
  } | null;
  dynamic: SnapshotProbability;
  analyst_probability: SnapshotProbability;
  combined_probability: SnapshotProbability;
  reason: string | null;
  notice: string;
  input: PredictClaimInput | null;
  explanation?: ExplanationRef | null;
}

// ---- screens 4 and 5 and the explanation panel (contract 1.4.0) ----

export interface TableStatus {
  status: "available" | "unavailable";
  reason: string | null;
  producer: string;
  computed_at: string | null;
}

export interface NumericScore {
  model: string;
  model_label: string;
  year: string;
  n: number;
  unit: "pp" | "pct";
  mae: number | null;
  pinball: number | null;
  coverage: number | null;
  mean_width: number | null;
  level: number | null;
}

export interface ProbabilityScore {
  source: "base_rate" | "dynamic_B2" | "dynamic_B2p" | "llm_baseline";
  horizon: "t0" | "90" | "30" | "7" | null;
  n: number;
  brier: number | null;
  brier_minus_base_rate: { value: number; low: number; high: number } | null;
  ece: number | null;
  bins: { low: number; high: number; n: number; mean_p: number | null; observed: number | null }[];
}

export interface Calibration {
  data_version: string;
  model_version: string;
  metric_family: string;
  set: "development" | "heldout";
  numeric: { table: TableStatus; rows: NumericScore[] };
  probability: { table: TableStatus; rows: ProbabilityScore[] };
  note: string;
  notice: string;
}

export interface Rate {
  n: number;
  k: number;
  rate: number | null;
  interval: Interval | null;
}

export interface Estimate {
  method: "naive" | "ladder_extrapolated" | "ipw" | "bounds_worst_case" | "bounds_monotone";
  label: string;
  value: number | null;
  low: number | null;
  high: number | null;
  n: number | null;
  assumption: string | null;
  status: TableStatus;
}

export interface SourceRate {
  verdict_source: string;
  n_scored: number;
  n_fulfilled: number;
  n_not_fulfilled: number;
  n_withdrawn: number;
  fulfilled_rate: number | null;
  interval: Interval | null;
}

export interface LadderResponse {
  data_version: string;
  model_version: string;
  metric_family: string;
  predicate: string;
  set: "development" | "heldout";
  tiers: { table: TableStatus; rows: { tier: number; n_claims: number; fulfilled: Rate }[] };
  not_falsifiable: { table: TableStatus; share: Rate; definition: string };
  selection: Estimate[];
  by_source: SourceRate[];
  note: string;
  notice: string;
}

export interface Explanation {
  kind: "llm" | "template";
  text: string;
  probability: { p_fulfilled: number; interval: Interval | null; source: string; as_of: string };
  threshold: Guidance;
  drivers: { feature: string; label: string; sign: "raises" | "lowers" }[];
  track_record: { company: Rate; peer: Rate };
  citations: { accession: string; sent_id: string; text: string; filing_url: string | null }[];
  caveats: string[];
  notice: string;
  versions: Record<string, string | null>;
}

export interface ExplanationResponse {
  data_version: string;
  model_version: string;
  claim_id: string;
  status: "available" | "unavailable";
  reason: string | null;
  explanation: Explanation | null;
  notice: string;
}
