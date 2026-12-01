import { useMemo, useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import { api } from "../api/client";
import type { Claim, LedgerRow } from "../api/types";
import { useApi } from "../api/useApi";
import { useNotice } from "../components/notice";
import { Empty, ErrorState, Loading } from "../components/States";
import { companyLabel, familyLabel, interval, MIN_SCORED, pct, sortCompanies, VERDICT_LABEL } from "../lib/format";

const DEFAULT_TICKER = "AAPL";

/** `/`: open the default company (AAPL when served, else the first by ticker). */
export function HomeRedirect() {
  const companies = useApi("companies", (s) => api.companies(s));
  useNotice(companies.status === "ok" ? companies.data.notice : undefined);
  if (companies.status === "loading") return <Loading what="companies" />;
  if (companies.status === "error") return <ErrorState what="the companies" error={companies.error} onRetry={companies.retry} />;
  const items = sortCompanies(companies.data.items);
  if (!items.length) return <Empty>The API serves no companies yet.</Empty>;
  const first = items.find((c) => c.ticker === DEFAULT_TICKER) ?? items[0];
  return <Navigate to={`/companies/${first.cik}`} replace />;
}

export function LedgerPage() {
  const { cik = "" } = useParams();
  const navigate = useNavigate();
  const companies = useApi("companies", (s) => api.companies(s));
  useNotice(companies.status === "ok" ? companies.data.notice : undefined);
  const company = companies.status === "ok" ? companies.data.items.find((c) => c.cik === cik) : undefined;

  return (
    <>
      <section className="card controls" aria-label="Choose a company">
        <label>
          Company
          {companies.status === "ok" ? (
            <select value={cik} onChange={(e) => navigate(`/companies/${e.target.value}`)}>
              {!company && <option value={cik}>{cik}</option>}
              {sortCompanies(companies.data.items).map((c) => (
                <option key={c.cik} value={c.cik}>
                  {companyLabel(c)} ({c.n_claims} claims)
                </option>
              ))}
            </select>
          ) : (
            <select disabled>
              <option>{companies.status === "loading" ? "Loading…" : "not available"}</option>
            </select>
          )}
        </label>
        {companies.status === "error" && <ErrorState what="the companies" error={companies.error} onRetry={companies.retry} />}
      </section>

      <h1 className="page-title">{company ? companyLabel(company) : cik}</h1>
      <TrackRecord cik={cik} />
      <ClaimsTimeline cik={cik} />
    </>
  );
}

function RateCell({ rate, n, iv, what }: { rate: number | null; n: number; iv: LedgerRow["interval"]; what: string }) {
  if (n === 0 || rate === null) return <td className="muted">no scored claims</td>;
  return (
    <td>
      <span className="rate">{pct(rate)}</span>
      <span className="small block">
        n = {n} {what}; {interval(iv)}
      </span>
      {n < MIN_SCORED && <span className="small block warn">fewer than {MIN_SCORED} scored: says little</span>}
    </td>
  );
}

/** Rows with scored claims first (most scored first), then the rest in the API's order. */
function sortRows(rows: LedgerRow[]): LedgerRow[] {
  return rows.map((r, i) => ({ r, i })).sort((a, b) => b.r.n_scored - a.r.n_scored || a.i - b.i).map((x) => x.r);
}

function TrackRecord({ cik }: { cik: string }) {
  const ledger = useApi(`ledger:${cik}`, (s) => api.ledger(cik, s));
  return (
    <section aria-labelledby="tr-title" className="section">
      <h2 id="tr-title">Track record by metric family and horizon</h2>
      <p className="hint">
        Share of scored claims that were fulfilled, next to other companies' rate for the same metric family and horizon. There is no
        single company score.
      </p>
      {ledger.status === "loading" && <Loading what="the track record" />}
      {ledger.status === "error" && <ErrorState what="the track record" error={ledger.error} onRetry={ledger.retry} />}
      {ledger.status === "ok" &&
        (ledger.data.rows.length === 0 ? (
          <Empty>No claims of this company have a metric family and horizon yet.</Empty>
        ) : (
          <div className="card table-wrap">
            <table className="ledger">
              <thead>
                <tr>
                  <th scope="col">Metric family</th>
                  <th scope="col">Horizon</th>
                  <th scope="col">Claims</th>
                  <th scope="col">Fulfilled / not / withdrawn</th>
                  <th scope="col">This company</th>
                  <th scope="col">Peer base rate</th>
                </tr>
              </thead>
              <tbody>
                {sortRows(ledger.data.rows).map((r) => (
                  <tr key={`${r.metric_family}-${r.horizon}`}>
                    <th scope="row">{familyLabel(r.metric_family)}</th>
                    <td>{r.horizon ?? "unknown"}</td>
                    <td>{r.n_claims}</td>
                    <td>
                      {r.n_fulfilled} / {r.n_not_fulfilled} / {r.n_withdrawn}
                    </td>
                    <RateCell rate={r.fulfilled_rate} n={r.n_scored} iv={r.interval} what="scored" />
                    <RateCell rate={r.peer.fulfilled_rate} n={r.peer.n_scored} iv={r.peer.interval} what={`scored, ${r.peer.n_companies} companies`} />
                  </tr>
                ))}
              </tbody>
            </table>
            {ledger.data.note && <p className="small pad">{ledger.data.note}</p>}
          </div>
        ))}
    </section>
  );
}

function groupByYear(items: Claim[]): [string, Claim[]][] {
  const sorted = items.slice().sort((a, b) => (b.source.t0_date ?? "").localeCompare(a.source.t0_date ?? ""));
  const groups = new Map<string, Claim[]>();
  for (const c of sorted) {
    const y = c.source.t0_date?.slice(0, 4) ?? "date unknown";
    groups.set(y, [...(groups.get(y) ?? []), c]);
  }
  return [...groups.entries()];
}

function ClaimsTimeline({ cik }: { cik: string }) {
  const [metric, setMetric] = useState("");
  const [horizon, setHorizon] = useState("");
  const [scoredOnly, setScoredOnly] = useState(true);
  const key = `claims:${cik}:${metric}:${horizon}:${scoredOnly}`;
  const claims = useApi(key, (s) => api.claims(cik, { metric, horizon, scored: scoredOnly ? true : undefined }, s));
  const groups = useMemo(() => (claims.status === "ok" ? groupByYear(claims.data.items) : []), [claims]);

  return (
    <section aria-labelledby="cl-title" className="section">
      <h2 id="cl-title">Claims, newest first</h2>
      <div className="card controls">
        <label>
          Metric family
          <select value={metric} onChange={(e) => setMetric(e.target.value)}>
            <option value="">all</option>
            <option value="revenue">revenue</option>
            <option value="gross_margin">gross margin</option>
            <option value="capex">capex</option>
            <option value="other">other</option>
            <option value="none">none</option>
          </select>
        </label>
        <label>
          Horizon
          <select value={horizon} onChange={(e) => setHorizon(e.target.value)}>
            <option value="">all</option>
            <option value="quarter">quarter</option>
            <option value="half">half</option>
            <option value="year">year</option>
          </select>
        </label>
        <label className="check">
          <input type="checkbox" checked={scoredOnly} onChange={(e) => setScoredOnly(e.target.checked)} /> Scored claims only
        </label>
      </div>
      {claims.status === "loading" && <Loading what="claims" />}
      {claims.status === "error" && <ErrorState what="the claims" error={claims.error} onRetry={claims.retry} />}
      {claims.status === "ok" && (
        <>
          <ul className="counts" aria-label="Counts">
            <li>
              <b>{claims.data.counts.propositions}</b> claims
            </li>
            <li>
              <b>{claims.data.counts.scored}</b> scored
            </li>
            {Object.entries(claims.data.counts.by_status).map(([k, v]) => (
              <li key={k} className={k}>
                <b>{v}</b> {VERDICT_LABEL[k as keyof typeof VERDICT_LABEL] ?? k}
              </li>
            ))}
          </ul>
          {claims.data.items.length === 0 ? (
            <Empty>{claims.data.note ?? "No claims for this company and filter."}</Empty>
          ) : (
            <div className="card timeline">
              {claims.data.total > claims.data.n && (
                <p className="small pad">
                  Showing {claims.data.n} of {claims.data.total} claims.
                </p>
              )}
              {groups.map(([year, items]) => (
                <div key={year}>
                  <h3 className="year">{year}</h3>
                  <ul className="chips">
                    {items.map((c) => (
                      <li key={c.claim_id}>
                        <Link
                          to={`/claims/${encodeURIComponent(c.claim_id)}`}
                          className={`chip ${c.verdict.status}`}
                          title={`${VERDICT_LABEL[c.verdict.status]}, made public ${c.source.t0_date ?? "date unknown"}`}
                          aria-label={`${familyLabel(c.claim.metric_family)} ${c.claim.target_period ?? ""}: ${VERDICT_LABEL[c.verdict.status]}, made public ${c.source.t0_date ?? "date unknown"}`}
                        >
                          {familyLabel(c.claim.metric_family)} {c.claim.target_period ?? ""}
                        </Link>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          )}
          <p className="small legend">
            <span className="dot fulfilled" /> fulfilled <span className="dot not_fulfilled" /> not fulfilled{" "}
            <span className="dot withdrawn" /> withdrawn <span className="dot indeterminate" /> indeterminate or not scored
          </p>
        </>
      )}
    </section>
  );
}
