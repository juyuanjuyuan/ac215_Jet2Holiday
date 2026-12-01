import { useState } from "react";
import { api } from "../api/client";
import type { Estimate, LadderResponse } from "../api/types";
import { useApi } from "../api/useApi";
import { FamilySelect, Unavailable } from "../components/FamilySelect";
import { useNotice } from "../components/notice";
import { RateCompare } from "../components/RateCompare";
import { ErrorState, Loading } from "../components/States";
import { familyLabel, interval, pct } from "../lib/format";

const TIER_LABEL: Record<number, string> = {
  3: "Tier 3: a number and a period",
  2: "Tier 2: a direction, no number",
  1: "Tier 1: vague, no period",
  0: "Tier 0: nothing checkable",
};
const SOURCE_LABEL: Record<string, string> = {
  xbrl: "XBRL financial data",
  company_release: "the company's earnings release",
  sec_filing_text: "later SEC filing text",
  web: "public web sources",
};

/** Screen 5, Resolvability ladder (M4-06.5, M4-03): what can be checked, how often each tier comes true, and the corrected rates. */
export function LadderPage() {
  const [family, setFamily] = useState("revenue");
  const lad = useApi(`ladder:${family}`, (s) => api.ladder(family, s));
  useNotice(lad.status === "ok" ? lad.data.notice : undefined);
  return (
    <>
      <header className="section-head">
        <h1 className="page-title">Resolvability ladder</h1>
        <p className="hint">
          Not every claim can be checked. Specific claims are easier to check, and they may come true more often than vague ones, so the
          rate of the checked claims can overstate how often claims in general come true. This screen shows how much.
        </p>
      </header>
      <div className="card filters">
        <FamilySelect value={family} onChange={setFamily} />
      </div>
      {lad.status === "loading" && <Loading what="the ladder" />}
      {lad.status === "error" && <ErrorState what="the ladder" error={lad.error} onRetry={lad.retry} />}
      {lad.status === "ok" && <LadderView d={lad.data} />}
    </>
  );
}

function LadderView({ d }: { d: LadderResponse }) {
  const tiers = d.tiers.rows.slice().sort((a, b) => b.tier - a.tier);
  return (
    <>
      <section className="section" aria-labelledby="tier-title">
        <div className="section-head">
          <h2 id="tier-title">How often each tier came true ({familyLabel(d.metric_family)})</h2>
          <p className="hint">
            The same test for every tier: did the metric move in the direction the company said ({d.predicate}). Scored claims only.
          </p>
        </div>
        {d.tiers.table.status === "unavailable" ? (
          <Unavailable table={d.tiers.table} />
        ) : (
          <div className="ladder-grid">
            <div className="card pad-card">
              <RateCompare
                rows={tiers.map((t) => ({
                  label: `Tier ${t.tier}`,
                  rate: t.fulfilled.rate,
                  interval: t.fulfilled.interval,
                  n: t.fulfilled.n,
                  tone: t.tier === 3 ? ("company" as const) : ("peer" as const),
                }))}
              />
            </div>
            <ul className="tier-list">
              {tiers.map((t) => (
                <li key={t.tier} className="card">
                  <b>{TIER_LABEL[t.tier] ?? `Tier ${t.tier}`}</b>
                  <span className="rate">{pct(t.fulfilled.rate)}</span>
                  <span className="small block">
                    {t.fulfilled.k} of {t.fulfilled.n} scored came true · {interval(t.fulfilled.interval)}
                  </span>
                  <span className="small block">
                    {t.n_claims} claims, {pct(t.n_claims ? t.fulfilled.n / t.n_claims : null)} of them scored
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
        {d.not_falsifiable.table.status === "available" && (
          <p className="callout">
            <b>{pct(d.not_falsifiable.share.rate, 1)}</b> of forward-looking {familyLabel(d.metric_family).toLowerCase()} statements cannot be
            proved wrong by any outcome ({d.not_falsifiable.share.k} of {d.not_falsifiable.share.n}; {interval(d.not_falsifiable.share.interval)}).{" "}
            <span className="small">{d.not_falsifiable.definition}</span>
          </p>
        )}
      </section>

      <section className="section" aria-labelledby="sel-title">
        <div className="section-head">
          <h2 id="sel-title">The rate of all claims, not only the checked ones</h2>
          <p className="hint">Each method needs an assumption, written beside it. The range at the bottom needs none.</p>
        </div>
        <div className="card table-wrap">
          <table className="ledger selection">
            <caption className="sr-only">Naive and selection-corrected fulfilment rates</caption>
            <thead>
              <tr>
                <th scope="col">Method</th>
                <th scope="col">Estimate</th>
                <th scope="col">Claims</th>
                <th scope="col">Assumption</th>
              </tr>
            </thead>
            <tbody>
              {d.selection.map((e) => (
                <SelectionRow key={e.method} e={e} />
              ))}
            </tbody>
          </table>
        </div>
        <p className="small note">{d.note}</p>
      </section>

      {d.by_source.length > 0 && (
        <section className="section" aria-labelledby="src-title">
          <div className="section-head">
            <h2 id="src-title">By the source of the verdict</h2>
            <p className="hint">Rates are reported per source, because each source can check different claims.</p>
          </div>
          <div className="card table-wrap">
            <table className="ledger">
              <thead>
                <tr>
                  <th scope="col">Checked against</th>
                  <th scope="col">Scored</th>
                  <th scope="col">Fulfilled / not / withdrawn</th>
                  <th scope="col">Came true (95%)</th>
                </tr>
              </thead>
              <tbody>
                {d.by_source.map((s) => (
                  <tr key={s.verdict_source}>
                    <th scope="row">{SOURCE_LABEL[s.verdict_source] ?? s.verdict_source}</th>
                    <td>{s.n_scored}</td>
                    <td>
                      {s.n_fulfilled} / {s.n_not_fulfilled} / {s.n_withdrawn}
                    </td>
                    <td>
                      {pct(s.fulfilled_rate)} <span className="small">{interval(s.interval)}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  );
}

function SelectionRow({ e }: { e: Estimate }) {
  const bound = e.method.startsWith("bounds");
  return (
    <tr className={e.status.status === "unavailable" ? "muted-row" : ""}>
      <th scope="row">{e.label}</th>
      <td>
        {e.status.status === "unavailable" ? (
          <span className="small">not available yet: {e.status.reason ?? "no reason given"}</span>
        ) : bound ? (
          <b>
            {pct(e.low)} to {pct(e.high)}
          </b>
        ) : (
          <>
            <b>{pct(e.value)}</b>
            {e.low !== null && e.high !== null && (
              <span className="small block">
                95% interval {pct(e.low)}–{pct(e.high)}
              </span>
            )}
          </>
        )}
      </td>
      <td>{e.n ?? ""}</td>
      <td className="small">{e.assumption ?? (bound && e.method === "bounds_worst_case" ? "none" : "")}</td>
    </tr>
  );
}
