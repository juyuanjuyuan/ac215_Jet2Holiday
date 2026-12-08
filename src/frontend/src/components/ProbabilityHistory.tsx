import { useEffect, useRef, useState } from "react";
import type { Claim } from "../api/types";
import { pct, VERDICT_LABEL } from "../lib/format";
import { publishedPoints, type Point } from "../lib/history";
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

export function PublishedChart({ points, t0, resolved }: {
  points: Point[];
  t0: string | null;
  resolved: { date: string; label: string; tone: "met" | "missed" | "neutral" } | null;
}) {
  const [box, width] = useWidth(720);
  const [active, setActive] = useState<number | null>(null);
  const W = Math.max(320, width);
  const days = points.map((p) => day(p.as_of));
  const marks = [t0 ? day(t0) : null, resolved ? day(resolved.date) : null].filter((v): v is number => v !== null);
  let lo = Math.min(...days, ...marks);
  let hi = Math.max(...days, ...marks);
  const pad = Math.max(3 * DAY, (hi - lo) * 0.03);
  lo -= pad;
  hi += pad;
  const x = (t: number) => M.left + ((t - lo) / (hi - lo)) * (W - M.left - M.right);
  const y = (p: number) => M.top + (1 - p) * (H - M.top - M.bottom);
  const last = points[points.length - 1];
  const line = points.map((p, i) => `${i ? "L" : "M"} ${x(day(p.as_of)).toFixed(1)} ${y(p.p).toFixed(1)}`).join(" ");
  const ticks = monthTicks(lo, hi, Math.floor((W - M.left - M.right) / 90));

  // a marker's label sits right of its line, or left of it near the right edge, so it never leaves the chart
  const markLabel = (t: number, text: string, cls: string) => {
    const right = x(t) + 6 + text.length * 7 < W;
    return (
      <text x={right ? x(t) + 6 : x(t) - 6} y={M.top - 12} textAnchor={right ? "start" : "end"} className={cls}>
        {text}
      </text>
    );
  };

  const onMove = (e: React.PointerEvent<SVGRectElement>) => {
    const r = e.currentTarget.ownerSVGElement?.getBoundingClientRect();
    if (!r || r.width === 0) return;
    const vx = ((e.clientX - r.left) / r.width) * W;
    let best = 0;
    days.forEach((d, i) => {
      if (Math.abs(x(d) - vx) < Math.abs(x(days[best]) - vx)) best = i;
    });
    setActive(best);
  };

  const a = active !== null ? points[active] : null;
  const tip = a ? { cx: x(day(a.as_of)), cy: y(a.p) } : null;
  const tipW = 210;
  const tipLeft = tip ? (tip.cx + 12 + tipW <= W ? tip.cx + 12 : tip.cx - 12 - tipW) : 0;
  const tipTop = tip ? Math.min(Math.max(tip.cy - 26, 2), H - M.bottom - 52) : 0;

  const summary =
    `Probability the guidance is met, as published each week: ${pct(points[0].p)} on ${points[0].as_of}` +
    ` to ${pct(last.p)} on ${last.as_of}${t0 ? `; issued ${t0}` : ""}${resolved ? `; ${resolved.label} ${resolved.date}` : ""}`;

  return (
    <div ref={box} className="history-chart">
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={summary}>
        {[0, 0.25, 0.5, 0.75, 1].map((g) => (
          <g key={g}>
            <line x1={M.left} x2={W - M.right} y1={y(g)} y2={y(g)} className={g === 0 ? "baseline" : "grid"} />
            <text x={M.left - 8} y={y(g) + 4} textAnchor="end" className="tick">
              {pct(g)}
            </text>
          </g>
        ))}
        {ticks.map((t) => (
          <text key={t} x={x(t)} y={H - M.bottom + 20} textAnchor="middle" className="tick">
            {monthLabel(t)}
          </text>
        ))}
        {t0 && (
          <g className="mark-t0">
            <line x1={x(day(t0))} x2={x(day(t0))} y1={M.top - 6} y2={H - M.bottom} className="mark-line" />
            {markLabel(day(t0), `issued ${t0}`, "mark-text")}
          </g>
        )}
        {resolved && (
          <g className={`mark-verdict ${resolved.tone}`}>
            <line x1={x(day(resolved.date))} x2={x(day(resolved.date))} y1={M.top - 6} y2={H - M.bottom} className="mark-line" />
            <circle cx={x(day(resolved.date))} cy={M.top - 6} r={4} className="verdict-dot" />
            {markLabel(day(resolved.date), `${resolved.label} ${resolved.date}`, "mark-text")}
          </g>
        )}
        {tip && <line x1={tip.cx} x2={tip.cx} y1={M.top} y2={H - M.bottom} className="crosshair" />}
        <path d={line} className="series" />
        {points.map((p, i) => (
          <circle
            key={p.as_of}
            cx={x(day(p.as_of))}
            cy={y(p.p)}
            r={i === active ? 6 : 4.5}
            className="dot"
            tabIndex={0}
            aria-label={`${p.as_of}: ${pct(p.p)}, ${horizonLabel(p.horizon)}, ${p.run ? `published by ${p.run}` : "served now"}`}
            onFocus={() => setActive(i)}
            onBlur={() => setActive(null)}
          />
        ))}
        <text x={x(day(last.as_of)) + 10} y={y(last.p) + 5} className="end-label">
          {pct(last.p)}
        </text>
        <rect
          x={M.left}
          y={M.top}
          width={W - M.left - M.right}
          height={H - M.top - M.bottom}
          className="hit"
          onPointerMove={onMove}
          onPointerLeave={() => setActive(null)}
        />
        {a && tip && (
          <g className="tooltip" pointerEvents="none">
            <rect x={tipLeft} y={tipTop} width={tipW} height={50} rx={8} />
            <text x={tipLeft + 12} y={tipTop + 21} className="tip-value">
              {pct(a.p)}
            </text>
            <text x={tipLeft + 12} y={tipTop + 39} className="tip-text">
              {a.as_of} · {horizonLabel(a.horizon)}
            </text>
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
 * The claim page's "Probability over time": the probability that the guidance is met as each weekly run published it (contract
 * 1.5.0), with the claim's issue date and, once resolved, its verdict and date. A held-out claim shows no prediction (ADR-0025).
 */
export function ProbabilityHistory({ it }: { it: Claim }) {
  const d = it.dynamic;
  const t0 = it.source.t0_date;
  const resolved = verdictMark(it);
  const points = publishedPoints(it);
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
  } else if (points.length === 0) {
    body = (
      <>
        <p className="why">No weekly probability was published for this claim{d.reason ? `: ${d.reason}` : ""}.</p>
        {dates}
      </>
    );
  } else if (points.length === 1) {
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
        <PublishedChart points={points} t0={t0} resolved={resolved} />
        <figcaption className="small">
          Each point is the probability a weekly run published on that date, as it was shown then; no earlier point is recomputed.
          The vertical lines mark when the claim was issued{resolved ? " and when it was resolved" : ""}.
          {t0 && day(points[0].as_of) - day(t0) > 14 * DAY ? ` The first value published for this claim is dated ${points[0].as_of}.` : ""}{" "}
          Model {versions.join(", ") || "not stated"}.
        </figcaption>
        <details className="history-table">
          <summary>The {points.length} values</summary>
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
