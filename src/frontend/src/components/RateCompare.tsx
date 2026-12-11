import type { Interval } from "../api/types";
import { interval, pct } from "../lib/format";

interface Rate {
  label: string;
  rate: number | null;
  interval: Interval | null;
  n: number;
  tone: "company" | "peer";
}

const W = 320;
const ROW = 40;
const PAD_L = 96;
const PAD_R = 16;
const x = (p: number) => PAD_L + p * (W - PAD_L - PAD_R);

/** The company's fulfilled rate and the peer base rate on one 0-100% axis, each with its 95% interval (a dot and a whisker). */
export function RateCompare({ rows }: { rows: Rate[] }) {
  const shown = rows.filter((r) => r.rate !== null && r.n > 0);
  const h = shown.length * ROW + 26;
  const summary = rows
    .map((r) => (r.rate === null || r.n === 0 ? `${r.label}: no scored claims` : `${r.label}: ${pct(r.rate)} (n = ${r.n})`))
    .join("; ");
  return (
    <svg className="rate-compare" viewBox={`0 0 ${W} ${h}`} role="img" aria-label={summary}>
      {[0, 0.25, 0.5, 0.75, 1].map((t) => (
        <g key={t}>
          <line x1={x(t)} x2={x(t)} y1={4} y2={h - 16} className="grid" />
          <text x={x(t)} y={h - 4} className="tick" textAnchor="middle">
            {Math.round(t * 100)}%
          </text>
        </g>
      ))}
      {shown.map((r, i) => {
        const y = 4 + i * ROW + ROW / 2;
        return (
          <g key={r.label} className={r.tone}>
            <title>{`${r.label}: ${pct(r.rate)}, n = ${r.n}${r.interval ? `, ${interval(r.interval)}` : ""}`}</title>
            <text x={0} y={y + 5} className="row-label">
              {r.label}
            </text>
            {r.interval && <line x1={x(r.interval.low)} x2={x(r.interval.high)} y1={y} y2={y} className="whisker" />}
            {r.interval && <line x1={x(r.interval.low)} x2={x(r.interval.low)} y1={y - 7} y2={y + 7} className="whisker" />}
            {r.interval && <line x1={x(r.interval.high)} x2={x(r.interval.high)} y1={y - 7} y2={y + 7} className="whisker" />}
            <circle cx={x(r.rate as number)} cy={y} r={8} className="dot" />
          </g>
        );
      })}
    </svg>
  );
}
