import type { Claim, Guidance, ModelEstimate } from "../api/types";
import { money } from "../lib/format";

const W = 1000;
const PAD = 60;
const AXIS = 78;

type Tone = "met" | "missed" | "neutral";

export interface NumberLineProps {
  guidance: Guidance;
  actual?: number | null;
  actualTone?: Tone;
  model?: ModelEstimate | null;
}

/**
 * The guidance (a band for a range, a marker for a single value), the reported figure and the model's interval on one number line, in
 * the guidance's unit. Renders nothing unless the guidance has a number and at least one other value is in the same unit.
 */
export function NumberLine({ guidance: g, actual, actualTone = "neutral", model }: NumberLineProps) {
  const unit = g.unit;
  const gLow = g.low ?? g.value;
  const gHigh = g.high ?? g.value;
  if (gLow === null || gHigh === null || !unit) return null;
  const a = actual ?? null;
  const m = model && model.status === "available" && model.value !== null && model.low !== null && model.high !== null && model.unit === unit ? model : null;
  if (a === null && m === null) return null;

  const values = [gLow, gHigh, a, m?.low, m?.high].filter((v): v is number => v !== null && v !== undefined);
  let lo = Math.min(...values);
  let hi = Math.max(...values);
  const span = hi - lo || Math.abs(hi) * 0.1 || 1;
  lo -= span * 0.2;
  hi += span * 0.2;
  const x = (v: number) => PAD + ((v - lo) / (hi - lo)) * (W - 2 * PAD);
  const range = gHigh > gLow;
  // labels near an edge are anchored inward so they are never cut off (the text is large on phones)
  const edge = 260;
  const anchor = (px: number): "start" | "middle" | "end" => (px < edge ? "start" : px > W - edge ? "end" : "middle");
  // a range whose end labels would hit an edge gets one combined label under the band instead
  const combined = range && (x(gLow) < edge || x(gHigh) > W - edge);
  const mid = (x(gLow) + x(gHigh)) / 2;
  const H = m ? 150 : 124;

  const label = [`Guidance ${money(gLow, unit)}${range ? ` to ${money(gHigh, unit)}` : ""}`];
  if (a !== null) label.push(`reported ${money(a, unit)}`);
  if (m) label.push(`model ${money(m.low, unit)} to ${money(m.high, unit)}`);

  return (
    <figure className="outcome-chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label.join("; ")}>
        <line x1={PAD / 2} x2={W - PAD / 2} y1={AXIS} y2={AXIS} className="axis" />
        {range ? (
          <rect x={x(gLow)} y={AXIS - 16} width={Math.max(3, x(gHigh) - x(gLow))} height={32} rx={6} className="guidance-band" />
        ) : (
          <line x1={x(gLow)} x2={x(gLow)} y1={AXIS - 20} y2={AXIS + 20} className="guidance-line" />
        )}
        <text x={mid} y={AXIS - 24} textAnchor={anchor(mid)} className="label guidance-text">
          guidance
        </text>
        {combined ? (
          <text x={mid} y={AXIS + 36} textAnchor={anchor(mid)} className="tick">
            {money(gLow, unit)} to {money(gHigh, unit)}
          </text>
        ) : (
          <>
            <text x={x(gLow)} y={AXIS + 36} textAnchor={range ? "end" : anchor(x(gLow))} className="tick">
              {money(gLow, unit)}
            </text>
            {range && (
              <text x={x(gHigh)} y={AXIS + 36} textAnchor="start" className="tick">
                {money(gHigh, unit)}
              </text>
            )}
          </>
        )}
        {m && (
          <g className="model">
            <line x1={x(m.low as number)} x2={x(m.high as number)} y1={AXIS + 56} y2={AXIS + 56} className="model-bar" />
            <line x1={x(m.value as number)} x2={x(m.value as number)} y1={AXIS + 48} y2={AXIS + 64} className="model-mid" />
            {/* the label goes right of the bar, else left of it, so it never runs off the chart */}
            {x(m.high as number) + 10 + 260 <= W ? (
              <text x={x(m.high as number) + 10} y={AXIS + 61} className="label">
                model {Math.round((m.level ?? 0) * 100)}% interval
              </text>
            ) : (
              <text x={Math.max(x(m.low as number) - 10, 260)} y={AXIS + 61} textAnchor="end" className="label">
                model {Math.round((m.level ?? 0) * 100)}% interval
              </text>
            )}
          </g>
        )}
        {a !== null && (
          <g className={`actual ${actualTone}`}>
            <line x1={x(a)} x2={x(a)} y1={30} y2={AXIS - 12} className="actual-stem" />
            <path d={`M ${x(a)} ${AXIS - 13} l 11 13 l -11 13 l -11 -13 z`} className="actual-mark" />
            <text x={x(a)} y={22} textAnchor={anchor(x(a))} className="label strong">
              reported {money(a, unit)}
            </text>
          </g>
        )}
      </svg>
      {/* on phones the text inside the chart is too small to read, so the same values are written out here (CSS shows it there) */}
      <p className="chart-summary">{label.join("; ")}</p>
      <figcaption className="small">
        Blue band: what the company guided.{a !== null ? " Diamond: the first-reported figure." : ""}
        {m ? " Grey bar: the model's interval, made at the claim's date." : ""}
      </figcaption>
    </figure>
  );
}

/** The claim page's chart: the reported figure coloured by the verdict (green only when fulfilled, red when not, grey otherwise). */
export function OutcomeChart({ it }: { it: Claim }) {
  const a = it.actual;
  const actual = a.status === "available" && a.value !== null && a.unit === it.claim.guidance.unit ? a.value : null;
  const tone: Tone = it.verdict.status === "fulfilled" ? "met" : it.verdict.status === "not_fulfilled" ? "missed" : "neutral";
  return <NumberLine guidance={it.claim.guidance} actual={actual} actualTone={tone} model={it.prediction.model} />;
}
