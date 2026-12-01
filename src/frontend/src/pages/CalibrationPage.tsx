import { useState } from "react";
import { api } from "../api/client";
import type { NumericScore, ProbabilityScore } from "../api/types";
import { useApi } from "../api/useApi";
import { FamilySelect, Unavailable } from "../components/FamilySelect";
import { useNotice } from "../components/notice";
import { Reliability } from "../components/Reliability";
import { ErrorState, Loading } from "../components/States";
import { familyLabel, pct, sourceLabel } from "../lib/format";

const HORIZON_LABEL: Record<string, string> = { t0: "when the claim was made", "90": "90 days before the release", "30": "30 days before", "7": "7 days before" };

function num(v: number | null | undefined, d = 2) {
  return v === null || v === undefined ? "n/a" : v.toFixed(d);
}

/** Screen 4, Calibration (M4-06.5): how close the served values were, how often their intervals held, how reliable the probabilities are. */
export function CalibrationPage() {
  const [family, setFamily] = useState("revenue");
  const cal = useApi(`calibration:${family}`, (s) => api.calibration(family, s));
  useNotice(cal.status === "ok" ? cal.data.notice : undefined);
  const [horizon, setHorizon] = useState("t0");

  return (
    <>
      <header className="section-head">
        <h1 className="page-title">Calibration</h1>
        <p className="hint">
          How far the model's predicted values were from what companies reported, how often its intervals held, and whether its
          probabilities mean what they say, on claims whose outcomes were known when the model was tested. Development folds only; the
          held-out test is reported once, separately.
        </p>
      </header>
      <div className="card filters">
        <FamilySelect value={family} onChange={setFamily} />
      </div>
      {cal.status === "loading" && <Loading what="the calibration tables" />}
      {cal.status === "error" && <ErrorState what="the calibration tables" error={cal.error} onRetry={cal.retry} />}
      {cal.status === "ok" && (
        <>
          <section className="section" aria-labelledby="num-title">
            <div className="section-head">
              <h2 id="num-title">Predicted value against the reported value ({familyLabel(family)})</h2>
              <p className="hint">Mean absolute error of the served model next to two simple baselines, and how often its 80% interval held.</p>
            </div>
            {cal.data.numeric.table.status === "unavailable" ? <Unavailable table={cal.data.numeric.table} /> : <NumericTable rows={cal.data.numeric.rows} />}
          </section>

          <section className="section" aria-labelledby="prob-title">
            <div className="section-head">
              <h2 id="prob-title">Probability that the guidance is met</h2>
              <p className="hint">Each dot groups claims by predicted probability; on the diagonal, a 70% prediction came true 70% of the time.</p>
            </div>
            {cal.data.probability.table.status === "unavailable" ? (
              <Unavailable table={cal.data.probability.table} />
            ) : (
              <ProbabilityPanel rows={cal.data.probability.rows} horizon={horizon} onHorizon={setHorizon} />
            )}
          </section>
          <p className="small note">{cal.data.note}</p>
        </>
      )}
    </>
  );
}

function NumericTable({ rows }: { rows: NumericScore[] }) {
  const years = [...new Set(rows.map((r) => r.year))].sort((a, b) => (a === "all" ? 1 : b === "all" ? -1 : a.localeCompare(b)));
  const models = [...new Set(rows.map((r) => r.model))];
  const served = rows.find((r) => r.coverage !== null)?.model;
  const label = (m: string) => rows.find((r) => r.model === m)?.model_label ?? m;
  const unit = rows[0]?.unit === "pp" ? "percentage points" : "percent";
  if (!rows.length) return <div className="state empty">No rows for this family yet.</div>;
  return (
    <div className="card table-wrap">
      <table className="ledger">
        <caption className="sr-only">Mean absolute error by fold year</caption>
        <thead>
          <tr>
            <th scope="col">Fold year</th>
            <th scope="col">Claims</th>
            {models.map((m) => (
              <th key={m} scope="col">
                {label(m)} <span className="small block">error, {unit}</span>
              </th>
            ))}
            {served && <th scope="col">80% interval held</th>}
          </tr>
        </thead>
        <tbody>
          {years.map((y) => {
            const cell = (m: string) => rows.find((r) => r.year === y && r.model === m);
            const s = served ? cell(served) : undefined;
            const best = Math.min(...models.map((m) => cell(m)?.mae ?? Infinity));
            return (
              <tr key={y} className={y === "all" ? "total" : ""}>
                <th scope="row">{y === "all" ? "All years" : y}</th>
                <td>{cell(models[0])?.n ?? "n/a"}</td>
                {models.map((m) => (
                  <td key={m} className={cell(m)?.mae === best ? "best" : ""}>
                    {num(cell(m)?.mae)}
                  </td>
                ))}
                {served && (
                  <td>
                    {pct(s?.coverage, 1)}
                    {s?.coverage !== null && s?.coverage !== undefined && Math.abs(s.coverage - (s.level ?? 0.8)) > 0.1 && (
                      <span className="badge warn"> far from {pct(s.level ?? 0.8)}</span>
                    )}
                  </td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="small pad">Lower error is better; the lowest in each row is bold. An interval that holds about 80% of the time is well calibrated.</p>
    </div>
  );
}

function ProbabilityPanel({ rows, horizon, onHorizon }: { rows: ProbabilityScore[]; horizon: string; onHorizon: (h: string) => void }) {
  const horizons = [...new Set(rows.map((r) => r.horizon ?? "t0"))];
  const shown = rows.filter((r) => (r.horizon ?? "t0") === horizon);
  return (
    <div className="calib-grid">
      <div className="card pad-card">
        <label>
          Evaluated
          <select value={horizon} onChange={(e) => onHorizon(e.target.value)}>
            {horizons.map((h) => (
              <option key={h} value={h}>
                {HORIZON_LABEL[h] ?? h}
              </option>
            ))}
          </select>
        </label>
        <Reliability rows={shown} />
      </div>
      <div className="card table-wrap">
        <table className="ledger">
          <caption className="sr-only">Probability scores</caption>
          <thead>
            <tr>
              <th scope="col">Source</th>
              <th scope="col">Claims</th>
              <th scope="col">Brier (lower is better)</th>
              <th scope="col">Against the base rate (95%)</th>
              <th scope="col">Calibration error</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((r) => (
              <tr key={r.source}>
                <th scope="row">{sourceLabel(r.source)}</th>
                <td>{r.n}</td>
                <td>{num(r.brier, 3)}</td>
                <td>
                  {r.brier_minus_base_rate
                    ? `${r.brier_minus_base_rate.value.toFixed(3)} (${r.brier_minus_base_rate.low.toFixed(3)} to ${r.brier_minus_base_rate.high.toFixed(3)})`
                    : "reference"}
                </td>
                <td>{num(r.ece, 3)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="small pad">A negative difference means the model's Brier score is lower than the base rate's, i.e. better.</p>
      </div>
    </div>
  );
}
