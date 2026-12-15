import { useEffect, useRef, useState } from "react";
import type { Claim } from "../api/types";
import { pct, VERDICT_LABEL } from "../lib/format";
import { eventMarks, eventText, publishedPoints, replayPoints, type EventMark, type Point, type ReplayPoint } from "../lib/history";
import { DISCLAIMER } from "./notice";

const HORIZON: Record<string, string> = {
  t0: "model at issue",
  "90": "90-day model",
  "30": "30-day model",
  "7": "7-day model",
};
const DAY = 86_400_000;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function day(iso: string): number {
  return Date.parse(`${iso.slice(0, 10)}T00:00:00Z`);
}

function horizonLabel(h: string | null): string {
  return h ? (HORIZON[h] ?? `${h}-day model`) : "model not stated";
}

/** Month starts between two days, thinned to at most `max` labels. */
function monthTicks(lo: number, hi: number, max: number): number[] {
  const start = new Date(lo);
  const ticks: number[] = [];
  for (let y = start.getUTCFullYear(), m = start.getUTCMonth() + 1; ; m++) {
    const t = Date.UTC(y + Math.floor(m / 12), m % 12, 1);
    if (t > hi) break;
    ticks.push(t);
  }
  const step = Math.max(1, Math.ceil(ticks.length / Math.max(1, max)));
  return ticks.filter((_, i) => i % step === 0);
}

function monthLabel(t: number): string {
  const d = new Date(t);
  return `${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
}

/** The container's width in px (ResizeObserver), so text keeps its real size on a phone; `fallback` where none is measured. */
function useWidth(fallback: number) {
  const ref = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(fallback);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(([e]) => {
      if (e && e.contentRect.width > 0) setW(Math.round(e.contentRect.width));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w] as const;
}

const H = 260;
const M = { top: 34, right: 58, bottom: 34, left: 46 };

/** The replay split where the model horizon changes, without the claim-date point (drawn on its own). */
function replaySegments(replay: ReplayPoint[]): ReplayPoint[][] {
  const segs: ReplayPoint[][] = [];
  for (const r of replay) {
    if (r.horizon === "t0") continue;
    const last = segs[segs.length - 1];
    if (last && last[last.length - 1].horizon === r.horizon) last.push(r);
    else segs.push([r]);
  }
  return segs;
}

const EVENT_ROWS = 32;
const EVENT_Y = [14, 30] as const; // the baselines of the report row and the guidance row

/**
 * The event labels, placed in two rows above the plot (a day's report in the first, its guidance in the second), each right of its
 * line or left of it near the right edge. A label that would overlap the one before it in its row is left out; the hover readout and
 * the table still name it.
 */
function placeEventLabels(events: EventMark[], x: (t: number) => number, W: number) {
  const out: { date: string; row: 0 | 1; x: number; anchor: "start" | "end"; text: string }[] = [];
  const end = [-Infinity, -Infinity];
  for (const e of events) {
    const xe = x(day(e.date));
    ([[0, e.report], [1, e.guidance]] as const).forEach(([row, text]) => {
      if (!text) return;
      const w = text.length * 6.4;
      const right = xe + 4 + w < W;
      const lo = right ? xe + 4 : xe - 4 - w;
      if (lo < end[row] + 6) return;
      end[row] = lo + w;
      out.push({ date: e.date, row, x: right ? xe + 4 : xe - 4, anchor: right ? "start" : "end", text });
    });
  }
  return out;
}

export function ProbabilityChart({ points, replay, t0, resolved, events = [] }: {
  points: Point[];
  replay: ReplayPoint[];
  t0: string | null;
  resolved: { date: string; label: string; tone: "met" | "missed" | "neutral" } | null;
  events?: EventMark[];
}) {
  const [box, width] = useWidth(720);
  const [active, setActive] = useState<string | null>(null);
  const W = Math.max(320, width);
  // two rows above the plot for the event labels (reports, then guidance) when there are events (contract 1.6.0, ADR-0052)
  const EV = events.length ? EVENT_ROWS : 0;
  const T = M.top + EV;
  const HH = H + EV;
  const dates = [...new Set([...points.map((p) => p.as_of), ...replay.map((r) => r.as_of)])].sort();
  const marks = [t0 ? day(t0) : null, resolved ? day(resolved.date) : null, ...events.map((e) => day(e.date))].filter(
    (v): v is number => v !== null,
  );
  let lo = Math.min(...dates.map(day), ...marks);
  let hi = Math.max(...dates.map(day), ...marks);
  const pad = Math.max(3 * DAY, (hi - lo) * 0.03);
  lo -= pad;
  hi += pad;
  const x = (t: number) => M.left + ((t - lo) / (hi - lo)) * (W - M.left - M.right);
  const y = (p: number) => T + (1 - p) * (HH - T - M.bottom);
  const path = (ps: { as_of: string; p: number }[]) =>
    ps.map((p, i) => `${i ? "L" : "M"} ${x(day(p.as_of)).toFixed(1)} ${y(p.p).toFixed(1)}`).join(" ");
  const segs = replaySegments(replay);
  const replayT0 = replay.find((r) => r.horizon === "t0") ?? null;
  const last = points[points.length - 1] ?? null;
  const ticks = monthTicks(lo, hi, Math.floor((W - M.left - M.right) / 90));
  const pubAt = new Map(points.map((p) => [p.as_of, p]));
  const repAt = new Map(replay.map((r) => [r.as_of, r]));

  // a marker's label sits right of its line, or left of it near the right edge, so it never leaves the chart
  const markLabel = (t: number, text: string, cls: string) => {
    const right = x(t) + 6 + text.length * 7 < W;
    return (
      <text x={right ? x(t) + 6 : x(t) - 6} y={T - 12} textAnchor={right ? "start" : "end"} className={cls}>
        {text}
      </text>
    );
  };

  const onMove = (e: React.PointerEvent<SVGRectElement>) => {
    const r = e.currentTarget.ownerSVGElement?.getBoundingClientRect();
    if (!r || r.width === 0) return;
    const vx = ((e.clientX - r.left) / r.width) * W;
    let best = dates[0];
    for (const d of dates) if (Math.abs(x(day(d)) - vx) < Math.abs(x(day(best)) - vx)) best = d;
    setActive(best);
  };

  const ap = active ? pubAt.get(active) ?? null : null;
  const ar = active ? repAt.get(active) ?? null : null;
  // the events filed since the previous charted date, up to this one: what the replay of this week could read for the first time
  const prev = active ? dates[dates.indexOf(active) - 1] ?? null : null;
  const filed = active
    ? events.filter((e) => e.date <= active && (prev === null || e.date > prev)).flatMap((e) => e.events.map(eventText))
    : [];
  const tipLines = filed.length > 3 ? [...filed.slice(0, 2), `and ${filed.length - 2} more`] : filed;
  const tip = active ? { cx: x(day(active)), cy: y((ap ?? ar)!.p) } : null;
  const tipW = 230;
  const tipH = 68 + (tipLines.length ? 18 * (tipLines.length + 1) : 0);
  const tipLeft = tip ? (tip.cx + 12 + tipW <= W ? tip.cx + 12 : tip.cx - 12 - tipW) : 0;
  const tipTop = tip ? Math.min(Math.max(tip.cy - 30, 2), HH - M.bottom - tipH) : 0;

  const parts = ["Probability the guidance is met."];
  if (replay.length) {
    parts.push(`Replayed weekly by the current model: ${pct(replay[0].p)} on ${replay[0].as_of} to ${pct(replay[replay.length - 1].p)} on ${replay[replay.length - 1].as_of}.`);
  }
  if (points.length) parts.push(`Published: ${pct(points[0].p)} on ${points[0].as_of} to ${pct(last!.p)} on ${last!.as_of}.`);
  const filedOn = events.map((e) => `${[e.report, e.guidance].filter(Boolean).join(" and ")} ${e.date}`);
  const summary =
    parts.join(" ") +
    `${t0 ? ` Issued ${t0}` : ""}${resolved ? `; ${resolved.label} ${resolved.date}` : ""}` +
    (filedOn.length ? `. Filed since: ${filedOn.join("; ")}` : "");
  const labels = placeEventLabels(events, x, W);

  return (
    <div ref={box} className="history-chart">
      <ul className="history-key" aria-label="Series">
        <li>
          <span className="swatch replay" aria-hidden="true" />
          Replayed: the current model, from the filings public each week (recomputed by every weekly run; not shown at the time)
        </li>
        <li>
          <span className="swatch published" aria-hidden="true" />
          Published: the value the app showed that week
        </li>
        {events.length > 0 && (
          <li>
            <span className="swatch event" aria-hidden="true" />
            Filed: the company's quarterly reports and later statements of this guidance (when filed, not what moved the line)
          </li>
        )}
      </ul>
      <svg width={W} height={HH} viewBox={`0 0 ${W} ${HH}`} role="img" aria-label={summary}>
        {[0, 0.25, 0.5, 0.75, 1].map((g) => (
          <g key={g}>
            <line x1={M.left} x2={W - M.right} y1={y(g)} y2={y(g)} className={g === 0 ? "baseline" : "grid"} />
            <text x={M.left - 8} y={y(g) + 4} textAnchor="end" className="tick">
              {pct(g)}
            </text>
          </g>
        ))}
        {ticks.map((t) => (
          <text key={t} x={x(t)} y={HH - M.bottom + 20} textAnchor="middle" className="tick">
            {monthLabel(t)}
          </text>
        ))}
        {t0 && (
          <g className="mark-t0">
            <line x1={x(day(t0))} x2={x(day(t0))} y1={T - 6} y2={HH - M.bottom} className="mark-line" />
            {markLabel(day(t0), `issued ${t0}`, "mark-text")}
          </g>
        )}
        {resolved && (
          <g className={`mark-verdict ${resolved.tone}`}>
            <line x1={x(day(resolved.date))} x2={x(day(resolved.date))} y1={T - 6} y2={HH - M.bottom} className="mark-line" />
            <circle cx={x(day(resolved.date))} cy={T - 6} r={4} className="verdict-dot" />
            {markLabel(day(resolved.date), `${resolved.label} ${resolved.date}`, "mark-text")}
          </g>
        )}
        {events.map((e) => (
          <line
            key={e.date}
            x1={x(day(e.date))}
            x2={x(day(e.date))}
            y1={e.report ? EVENT_Y[0] + 4 : EVENT_Y[1] + 4}
            y2={HH - M.bottom}
            className={`event-line${e.report ? " report" : ""}`}
            data-date={e.date}
          />
        ))}
        {labels.map((l) => (
          <text key={`${l.row}-${l.date}`} x={l.x} y={EVENT_Y[l.row]} textAnchor={l.anchor} className="event-text">
            {l.text}
          </text>
        ))}
        {tip && <line x1={tip.cx} x2={tip.cx} y1={T} y2={HH - M.bottom} className="crosshair" />}
        <g className="replay">
          {segs.map((sg) => (
            <path key={sg[0].as_of} d={path(sg)} className="replay-line" data-horizon={sg[0].horizon ?? ""} />
          ))}
          {replayT0 && <circle cx={x(day(replayT0.as_of))} cy={y(replayT0.p)} r={4} className="replay-t0" />}
        </g>
        {points.length > 1 && <path d={path(points)} className="series" />}
        {points.map((p) => (
          <circle
            key={p.as_of}
            cx={x(day(p.as_of))}
            cy={y(p.p)}
            r={p.as_of === active ? 6 : 4.5}
            className="dot"
            tabIndex={0}
            aria-label={`${p.as_of}: ${pct(p.p)}, ${horizonLabel(p.horizon)}, ${p.run ? `published by ${p.run}` : "served now"}`}
            onFocus={() => setActive(p.as_of)}
            onBlur={() => setActive(null)}
          />
        ))}
        {last && (
          <text x={x(day(last.as_of)) + 10} y={y(last.p) + 5} className="end-label">
            {pct(last.p)}
          </text>
        )}
        <rect
          x={M.left}
          y={T}
          width={W - M.left - M.right}
          height={HH - T - M.bottom}
          className="hit"
          onPointerMove={onMove}
          onPointerLeave={() => setActive(null)}
        />
        {active && tip && (
          <g className="tooltip" pointerEvents="none">
            <rect x={tipLeft} y={tipTop} width={tipW} height={tipH} rx={8} />
            <text x={tipLeft + 12} y={tipTop + 19} className="tip-text">
              {active}
            </text>
            <text x={tipLeft + 12} y={tipTop + 38} className="tip-text">
              Published: {ap ? `${pct(ap.p)} · ${horizonLabel(ap.horizon)}` : "none that week"}
            </text>
            <text x={tipLeft + 12} y={tipTop + 56} className="tip-text">
              Replayed: {ar ? `${pct(ar.p)} · ${horizonLabel(ar.horizon)}` : "none that week"}
            </text>
            {tipLines.length > 0 && (
              <text x={tipLeft + 12} y={tipTop + 78} className="tip-text">
                Filed since the previous point:
              </text>
            )}
            {tipLines.map((t, i) => (
              <text key={t} x={tipLeft + 20} y={tipTop + 96 + 18 * i} className="tip-text">
                {t}
              </text>
            ))}
          </g>
        )}
      </svg>
    </div>
  );
}

function verdictMark(it: Claim): { date: string; label: string; tone: "met" | "missed" | "neutral" } | null {
  const v = it.verdict;
  if (!v.resolved_at || v.status === "not_resolved" || v.status === "not_scored") return null;
  const tone = v.status === "fulfilled" ? "met" : v.status === "not_fulfilled" ? "missed" : "neutral";
  return { date: v.resolved_at, label: VERDICT_LABEL[v.status], tone };
}

/**
 * The claim page's "Probability over time": the replayed weekly probability (`dynamic.history`, recomputed by the current model from
 * the filings public at each date) and the values each weekly run published (contract 1.5.0), each labelled as such (ADR-0051, amended
 * 2026-12-15), with the claim's issue date and, once resolved, its verdict and date. A held-out claim shows no prediction (ADR-0025).
 */
export function ProbabilityHistory({ it }: { it: Claim }) {
  const d = it.dynamic;
  const t0 = it.source.t0_date;
  const resolved = verdictMark(it);
  const points = publishedPoints(it);
  const replay = replayPoints(it);
  const marks = eventMarks(it);
  const dates = (
    <p className="small">
      Issued {t0 ?? "on an unknown date"}
      {resolved ? `; resolved ${resolved.date}, ${resolved.label}` : ""}.
    </p>
  );
  let body: React.ReactNode;
  if (d.status === "withheld") {
    body = (
      <>
        <p className="why">Withheld: {d.reason ?? "held-out claim"}. The chart is not shown for held-out claims.</p>
        {dates}
      </>
    );
  } else if (points.length === 0 && replay.length < 2) {
    body = (
      <>
        <p className="why">No weekly probability was published for this claim{d.reason ? `: ${d.reason}` : ""}.</p>
        {dates}
      </>
    );
  } else if (points.length === 1 && replay.length < 2) {
    const p = points[0];
    body = (
      <>
        <div className="single-point">
          <span className="big">{pct(p.p)}</span>
          <span>
            as of {p.as_of}, {horizonLabel(p.horizon)}. Only one weekly value has been published for this claim so far; each later
            weekly run adds a point here.
          </span>
        </div>
        {dates}
      </>
    );
  } else {
    const versions = [...new Set((d.published ?? []).map((s) => s.model_version).concat(d.model_version ?? []))];
    body = (
      <figure className="history">
        <ProbabilityChart points={points} replay={replay} t0={t0} resolved={resolved} events={marks} />
        <figcaption className="small">
          {replay.length > 0 && (
            <>
              The grey line is a replay: the current model recomputes the probability for every week since the claim was made, using
              only the filings public at that date. Every weekly run recomputes it, so a past week can move a little, and these values
              were not shown at the time. A break in the line is a change of model horizon; the open dot is the model at the claim
              date.{" "}
            </>
          )}
          The gold dots are the values the app published each week, as shown then; they are never recomputed.
          {t0 && points.length > 0 && day(points[0].as_of) - day(t0) > 14 * DAY ? ` The first value published for this claim is dated ${points[0].as_of}.` : ""}{" "}
          The vertical lines mark when the claim was issued{resolved ? " and when it was resolved" : ""}
          {marks.length > 0
            ? "; the dashed ones mark what the company filed since: its quarterly reports and later statements of this guidance, from the filings this site serves (it serves only filings with an extracted claim, so a report without one is not marked). They say when something was filed, not that it moved the probability"
            : ""}
          . Model {versions.join(", ") || "not stated"}.
          {d.status === "available" && d.events !== undefined && marks.length === 0
            ? ` No report or later statement of this guidance by the company between ${t0 ?? "the claim date"} and ${d.as_of} is in the filings this site serves (it serves only filings that carry a claim).`
            : ""}
        </figcaption>
        {marks.length > 0 && (
          <details className="history-table">
            <summary>The {marks.reduce((n, m) => n + m.events.length, 0)} filings marked on the chart</summary>
            <table>
              <thead>
                <tr>
                  <th scope="col">Date</th>
                  <th scope="col">Filed</th>
                  <th scope="col">Source</th>
                </tr>
              </thead>
              <tbody>
                {marks.flatMap((m) =>
                  m.events.map((e) => (
                    <tr key={`${e.date}-${e.kind}-${e.source_id}`}>
                      <td>{e.date}</td>
                      <td>{eventText(e)}</td>
                      <td>{e.filing_url ? <a href={e.filing_url} target="_blank" rel="noreferrer">SEC filing</a> : e.source_id}</td>
                    </tr>
                  )),
                )}
              </tbody>
            </table>
          </details>
        )}
        {points.length > 0 && (
          <details className="history-table">
            <summary>The {points.length} published values</summary>
            <table>
              <thead>
                <tr>
                  <th scope="col">Date</th>
                  <th scope="col">Probability</th>
                  <th scope="col">Model</th>
                  <th scope="col">Published by</th>
                </tr>
              </thead>
              <tbody>
                {points.map((p) => (
                  <tr key={p.as_of}>
                    <td>{p.as_of}</td>
                    <td>{pct(p.p)}</td>
                    <td>{horizonLabel(p.horizon)}</td>
                    <td>{p.run ?? "served now"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        )}
        {replay.length > 0 && (
          <details className="history-table">
            <summary>The {replay.length} replayed values (recomputed, not shown at the time)</summary>
            <table>
              <thead>
                <tr>
                  <th scope="col">Week</th>
                  <th scope="col">Probability</th>
                  <th scope="col">Model</th>
                </tr>
              </thead>
              <tbody>
                {replay.map((r) => (
                  <tr key={r.as_of}>
                    <td>{r.as_of}</td>
                    <td>{pct(r.p)}</td>
                    <td>{horizonLabel(r.horizon)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        )}
      </figure>
    );
  }
  return (
    <section className="section" aria-labelledby="probability-history">
      <h2 id="probability-history">Probability over time</h2>
      {body}
      <p className="small">{DISCLAIMER}</p>
    </section>
  );
}
