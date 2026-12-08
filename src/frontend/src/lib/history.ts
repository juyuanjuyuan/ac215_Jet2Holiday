import type { Claim } from "../api/types";

/** One point of the chart: a probability as a weekly run published it (contract 1.5.0, ADR-0051), or the one served now. */
export interface Point {
  as_of: string;
  horizon: string | null;
  p: number;
  run: string | null; // the serving run that published it; null for the probability served now
}

/**
 * The points to chart: every probability an earlier weekly run published (`dynamic.published`), then the one served now. Never
 * `dynamic.history`, which each run recomputes. Empty unless the dynamic probability is available (held-out claims: withheld).
 */
export function publishedPoints(it: Claim): Point[] {
  const d = it.dynamic;
  if (d.status !== "available" || d.p_fulfilled === null || !d.as_of) return [];
  const byDay = new Map<string, Point>();
  for (const s of d.published ?? []) byDay.set(s.as_of, { as_of: s.as_of, horizon: s.horizon, p: s.p_fulfilled, run: s.serving_run });
  byDay.set(d.as_of, { as_of: d.as_of, horizon: d.horizon, p: d.p_fulfilled, run: null });
  return [...byDay.values()].sort((a, b) => a.as_of.localeCompare(b.as_of));
}
