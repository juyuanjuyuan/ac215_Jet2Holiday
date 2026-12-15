import type { Company, Guidance, Interval, VerdictStatus } from "../api/types";

export const VERDICT_LABEL: Record<VerdictStatus, string> = {
  fulfilled: "fulfilled",
  not_fulfilled: "not fulfilled",
  withdrawn: "withdrawn",
  indeterminate: "indeterminate",
  not_scored: "not scored",
  not_resolved: "not resolved",
};

/** The resolver's reason for a claim whose outcome is not public yet (ADR-0012; src/resolve/split.py). */
export const OPEN_REASON = "not_yet_reported";

type VerdictLike = { status: VerdictStatus; reason?: string | null };

/** An open claim: `indeterminate` with reason `not_yet_reported` (the sample data uses `not_resolved`). */
export function isOpen(v: VerdictLike): boolean {
  return v.status === "not_resolved" || (v.status === "indeterminate" && v.reason === OPEN_REASON);
}

/**
 * The label a reader sees for a verdict. `indeterminate` covers both a claim that is not decided yet and one that cannot be decided
 * (a fact missing, the company stopped reporting, ...); the reason tells them apart, so an open claim says so.
 */
export function verdictLabel(v: VerdictLike): string {
  if (isOpen(v)) return "open · not yet reported";
  return VERDICT_LABEL[v.status] ?? v.status;
}

/** The CSS class for a verdict's tag, chip and banner: `open` for an open claim, else the status. */
export function verdictClass(v: VerdictLike): string {
  return isOpen(v) ? "open" : v.status;
}

export const FAMILY_LABEL: Record<string, string> = {
  revenue: "Revenue",
  gross_margin: "Gross margin",
  capex: "Capex",
  other: "Other",
  none: "No metric",
};

/** Fewer scored claims than this: the page says the rate says little (shown anyway, with n and the interval). */
export const MIN_SCORED = 5;

export function familyLabel(f: string | null | undefined): string {
  if (!f) return "Unknown metric";
  return FAMILY_LABEL[f] ?? f;
}

export function pct(p: number | null | undefined, digits = 0): string {
  if (p === null || p === undefined || Number.isNaN(p)) return "n/a";
  return `${(p * 100).toFixed(digits)}%`;
}

export function interval(i: Interval | null | undefined): string {
  if (!i) return "no interval";
  return `${Math.round(i.level * 100)}% interval ${pct(i.low)}–${pct(i.high)}`;
}

export function money(v: number | null | undefined, unit: string | null | undefined): string {
  if (v === null || v === undefined) return "not available";
  if (unit === "pct") return `${v.toFixed(1)}%`;
  if (unit === "usd") {
    const a = Math.abs(v);
    if (a >= 1e9) return `$${(v / 1e9).toFixed(2)} billion`;
    if (a >= 1e6) return `$${(v / 1e6).toFixed(1)} million`;
    return `$${v.toLocaleString("en-US")}`;
  }
  return `${v}${unit ? ` ${unit}` : ""}`;
}

export function guidance(g: Guidance | null | undefined): string {
  if (!g || !g.op) return "not stated";
  if (g.low !== null && g.high !== null) return `${money(g.low, g.unit)} to ${money(g.high, g.unit)}`;
  const word: Record<string, string> = { ">=": "at least ", "<=": "at most ", "=": "about ", ">": "more than ", "<": "less than " };
  const v = g.value ?? g.low ?? g.high;
  return `${word[g.op] ?? `${g.op} `}${money(v, g.unit)}`;
}

/** Scored verdicts are the ones the track record counts (fulfilled, not fulfilled, withdrawn). */
export function isScored(s: VerdictStatus): boolean {
  return s === "fulfilled" || s === "not_fulfilled" || s === "withdrawn";
}

export function companyLabel(c: Company): string {
  return `${c.ticker ?? c.cik} – ${c.name ?? "name not available"}`;
}

export function sortCompanies(items: Company[]): Company[] {
  return items.slice().sort((a, b) => (a.ticker ?? a.name ?? a.cik).localeCompare(b.ticker ?? b.name ?? b.cik));
}

const SOURCE_LABEL: Record<string, string> = {
  base_rate: "Base rate",
  dynamic_B2: "Combined model (B2)",
  dynamic_B2p: "Filings-only model (B2p)",
  llm_baseline: "LLM baseline",
};

/** A probability source of the calibration tables, in words. */
export function sourceLabel(s: string): string {
  return SOURCE_LABEL[s] ?? s;
}
