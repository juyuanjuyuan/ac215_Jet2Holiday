import type { ProbabilityScore } from "../api/types";
import { pct, sourceLabel } from "../lib/format";

const S = 300;
const PAD = 40;

/** Reliability diagram: predicted probability (bin mean) against the observed share, one series per source; dot area ~ n. */
export function Reliability({ rows }: { rows: ProbabilityScore[] }) {
  const x = (p: number) => PAD + p * (S - PAD - 10);
  const y = (p: number) => S - PAD - p * (S - PAD - 10);
  const maxN = Math.max(1, ...rows.flatMap((r) => r.bins.map((b) => b.n)));
  const summary = rows
    .map((r) => `${sourceLabel(r.source)}: Brier ${r.brier?.toFixed(3) ?? "n/a"}, n = ${r.n}`)
    .join("; ");
  return (
    <figure className="reliability">
      <svg viewBox={`0 0 ${S} ${S}`} role="img" aria-label={`Reliability diagram. ${summary}`}>
        {[0, 0.25, 0.5, 0.75, 1].map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={y(0)} y2={y(1)} className="grid" />
            <line x1={x(0)} x2={x(1)} y1={y(t)} y2={y(t)} className="grid" />
            <text x={x(t)} y={S - PAD + 14} textAnchor="middle" className="tick">
              {pct(t)}
            </text>
            <text x={PAD - 6} y={y(t) + 3} textAnchor="end" className="tick">
              {pct(t)}
            </text>
          </g>
        ))}
        <line x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)} className="diagonal" />
        <text x={x(0.5)} y={S - 4} textAnchor="middle" className="axis-label">
          predicted probability
        </text>
        <text x={10} y={y(0.5)} textAnchor="middle" className="axis-label" transform={`rotate(-90 10 ${y(0.5)})`}>
          share that came true
        </text>
        {rows.map((r, i) => {
          const pts = r.bins.filter((b) => b.mean_p !== null && b.observed !== null && b.n > 0);
          return (
            <g key={r.source} className={`series s${i}`}>
              <polyline points={pts.map((b) => `${x(b.mean_p as number)},${y(b.observed as number)}`).join(" ")} className="line" />
              {pts.map((b) => (
                <circle key={b.low} cx={x(b.mean_p as number)} cy={y(b.observed as number)} r={2.5 + 6 * Math.sqrt(b.n / maxN)} className="dot">
                  <title>{`${sourceLabel(r.source)}: predicted ${pct(b.mean_p)}, came true ${pct(b.observed)}, n = ${b.n}`}</title>
                </circle>
              ))}
            </g>
          );
        })}
      </svg>
      <figcaption className="legend-row">
        {rows.map((r, i) => (
          <span key={r.source} className={`key s${i}`}>
            <span className="swatch" aria-hidden="true" /> {sourceLabel(r.source)}
          </span>
        ))}
        <span className="key">
          <span className="swatch diag" aria-hidden="true" /> perfectly calibrated
        </span>
      </figcaption>
    </figure>
  );
}
