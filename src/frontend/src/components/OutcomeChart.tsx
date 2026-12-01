import type { Claim } from "../api/types";
import { money } from "../lib/format";

const W = 1000;
const PAD = 60;
const AXIS = 78;

/**
 * The guidance (a band for a range, a marker for a single value), the reported figure and the model's interval on one number line, in
 * the claim's unit. Drawn only when the guidance has a number and at least one other value is in the same unit.
 */
export function OutcomeChart({ it }: { it: Claim }) {
  const g = it.claim.guidance;
  const unit = g.unit;
  const a = it.actual;
  const m = it.prediction.model;
  const gLow = g.low ?? g.value;
  const gHigh = g.high ?? g.value;
  if (gLow === null || gHigh === null || !unit) return null;
  const actual = a.status === "available" && a.value !== null && a.unit === unit ? a.value : null;
  const model = m.status === "available" && m.value !== null && m.low !== null && m.high !== null && m.unit === unit ? m : null;
  if (actual === null && model === null) return null;

  const values = [gLow, gHigh, actual, model?.low, model?.high].filter((v): v is number => v !== null && v !== undefined);
  let lo = Math.min(...values);
  let hi = Math.max(...values);
  const span = hi - lo || Math.abs(hi) * 0.1 || 1;
  lo -= span * 0.2;
  hi += span * 0.2;
  const x = (v: number) => PAD + ((v - lo) / (hi - lo)) * (W - 2 * PAD);
  // the diamond says what the verdict says: green only for fulfilled, red for not fulfilled, neutral for every other verdict
  const tone = it.verdict.status === "fulfilled" ? "met" : it.verdict.status === "not_fulfilled" ? "missed" : "neutral";
  const range = gHigh > gLow;
  const H = model ? 150 : 124;

  const parts = [`Guidance ${money(gLow, unit)}${range ? ` to ${money(gHigh, unit)}` : ""}`];
  if (actual !== null) parts.push(`reported ${money(actual, unit)}`);
  if (model) parts.push(`model ${money(model.low, unit)} to ${money(model.high, unit)}`);

  return (
    <figure className="outcome-chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={parts.join("; ")}>
        <line x1={PAD / 2} x2={W - PAD / 2} y1={AXIS} y2={AXIS} className="axis" />
        {/* guidance */}
        {range ? (
          <rect x={x(gLow)} y={AXIS - 16} width={Math.max(3, x(gHigh) - x(gLow))} height={32} rx={6} className="guidance-band" />
        ) : (
          <line x1={x(gLow)} x2={x(gLow)} y1={AXIS - 20} y2={AXIS + 20} className="guidance-line" />
        )}
        <text x={(x(gLow) + x(gHigh)) / 2} y={AXIS - 24} textAnchor="middle" className="label guidance-text">
          guidance
        </text>
        <text x={x(gLow)} y={AXIS + 36} textAnchor={range ? "end" : "middle"} className="tick">
          {money(gLow, unit)}
        </text>
        {range && (
          <text x={x(gHigh)} y={AXIS + 36} textAnchor="start" className="tick">
            {money(gHigh, unit)}
          </text>
        )}
        {/* model interval */}
        {model && (
          <g className="model">
            <line x1={x(model.low as number)} x2={x(model.high as number)} y1={AXIS + 56} y2={AXIS + 56} className="model-bar" />
            <line x1={x(model.value as number)} x2={x(model.value as number)} y1={AXIS + 48} y2={AXIS + 64} className="model-mid" />
            <text x={x(model.high as number) + 10} y={AXIS + 61} className="label">
              model {Math.round((model.level ?? 0) * 100)}% interval
            </text>
          </g>
        )}
        {/* reported */}
        {actual !== null && (
          <g className={`actual ${tone}`}>
            <line x1={x(actual)} x2={x(actual)} y1={30} y2={AXIS - 12} className="actual-stem" />
            <path d={`M ${x(actual)} ${AXIS - 13} l 11 13 l -11 13 l -11 -13 z`} className="actual-mark" />
            <text x={x(actual)} y={22} textAnchor="middle" className="label strong">
              reported {money(actual, unit)}
            </text>
          </g>
        )}
      </svg>
      <figcaption className="small">
        Blue band: what the company guided. Diamond: the first-reported figure
        {model ? "; grey bar: the model's interval, made at the claim's date" : ""}.
      </figcaption>
    </figure>
  );
}
