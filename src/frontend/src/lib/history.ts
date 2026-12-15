import type { Claim } from "../api/types";

/** One point of the chart: a probability as a weekly run published it (contract 1.5.0, ADR-0051), or the one served now. */
export interface Point {
  as_of: string;
  horizon: string | null;
  p: number;
  run: string | null; // the serving run that published it; null for the probability served now
}

/**
 * The published points: every probability an earlier weekly run published (`dynamic.published`), then the one served now. Empty
 * unless the dynamic probability is available (held-out claims: withheld).
 */
export function publishedPoints(it: Claim): Point[] {
  const d = it.dynamic;
  if (d.status !== "available" || d.p_fulfilled === null || !d.as_of) return [];
  const byDay = new Map<string, Point>();
  for (const s of d.published ?? []) byDay.set(s.as_of, { as_of: s.as_of, horizon: s.horizon, p: s.p_fulfilled, run: s.serving_run });
  byDay.set(d.as_of, { as_of: d.as_of, horizon: d.horizon, p: d.p_fulfilled, run: null });
  return [...byDay.values()].sort((a, b) => a.as_of.localeCompare(b.as_of));
}

/** One point of the replay: the weekly probability the current model recomputes from the filings public at that date. */
export interface ReplayPoint {
  as_of: string;
  horizon: string | null;
  p: number;
}

/**
 * The replay (`dynamic.history`): one point per week from the claim date, recomputed by every weekly run with the current frozen
 * model, so these values were not shown at their dates (ADR-0051, amended 2026-12-15: charted, labelled as a replay). Empty unless
 * the dynamic probability is available.
 */
export function replayPoints(it: Claim): ReplayPoint[] {
  const d = it.dynamic;
  if (d.status !== "available") return [];
  return (d.history ?? [])
    .filter((h) => h.p_fulfilled !== null && h.p_fulfilled !== undefined && h.as_of)
    .map((h) => ({ as_of: h.as_of, horizon: h.horizon, p: h.p_fulfilled as number }))
    .sort((a, b) => a.as_of.localeCompare(b.as_of));
}
