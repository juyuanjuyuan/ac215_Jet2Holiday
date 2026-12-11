import { useMemo, useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import { api } from "../api/client";
import type { Claim, Company, Ledger, LedgerRow } from "../api/types";
import { useApi } from "../api/useApi";
import { CompanyPicker } from "../components/CompanyPicker";
import { useNotice } from "../components/notice";
import { RateCompare } from "../components/RateCompare";
import { Empty, ErrorState, Loading } from "../components/States";
import { familyLabel, MIN_SCORED, pct, sortCompanies, VERDICT_LABEL } from "../lib/format";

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
  const ledger = useApi(`ledger:${cik}`, (s) => api.ledger(cik, s));
  useNotice(companies.status === "ok" ? companies.data.notice : undefined);
  const company = companies.status === "ok" ? companies.data.items.find((c) => c.cik === cik) : undefined;

  return (
    <>
      <Hero
        cik={cik}
        company={company}
        ledger={ledger.status === "ok" ? ledger.data : null}
        picker={
          companies.status === "ok" ? (
            <CompanyPicker items={companies.data.items} value={cik} onChange={(c) => navigate(`/companies/${c}`)} />
          ) : companies.status === "error" ? (
            <ErrorState what="the companies" error={companies.error} onRetry={companies.retry} />
          ) : (
            <Loading what="companies" />
          )
        }
      />
      <section aria-labelledby="tr-title" className="section">
        <div className="section-head">
          <h2 id="tr-title">Track record by metric family and horizon</h2>
          <p className="hint">
            Share of scored claims that came true, next to other companies' rate for the same kind of claim. There is no single company
            score.
          </p>
        </div>
        {ledger.status === "loading" && <Loading what="the track record" />}
        {ledger.status === "error" && <ErrorState what="the track record" error={ledger.error} onRetry={ledger.retry} />}
        {ledger.status === "ok" && <TrackRecord data={ledger.data} />}
      </section>
      <ClaimsTimeline cik={cik} />
    </>
  );
}

function Hero({ cik, company, ledger, picker }: { cik: string; company?: Company; ledger: Ledger | null; picker: React.ReactNode }) {
  // Only how many claims there are and how many could be scored: outcomes summed over every metric family and horizon would read as one
  // company-level score (AGENTS.md section 5); they are shown per family x horizon below.
  const t = ledger?.rows.reduce(
    (acc, r) => ({ claims: acc.claims + r.n_claims, scored: acc.scored + r.n_scored }),
    { claims: 0, scored: 0 },
  );
  return (
    <section className="hero card" aria-label="Company">
      <div className="hero-top">
        <div className="hero-id">
          <span className="ticker-badge" aria-hidden="true">
            {company?.ticker ?? "—"}
          </span>
          <div>
            <h1 className="hero-name">{company ? `${company.ticker ?? company.cik} – ${company.name ?? "name not available"}` : cik}</h1>
            <p className="small">
              CIK {cik}
              {company ? ` · ${company.n_filings} filings` : ""}
            </p>
          </div>
        </div>
        <div className="hero-picker">{picker}</div>
      </div>
      {t && (
        <ul className="stat-row" aria-label="Claim counts">
          <li>
            <b>{t.claims}</b>
            <span>claims</span>
          </li>
          <li>
            <b>{t.scored}</b>
            <span>scored</span>
          </li>
          <li className="stat-note">
            <span>Outcomes are shown per metric family and horizon below, next to the peer base rate.</span>
          </li>
        </ul>
      )}
    </section>
  );
}

/** Rows with scored claims first (most scored first), then the rest in the API's order. */
function sortRows(rows: LedgerRow[]): LedgerRow[] {
  return rows.map((r, i) => ({ r, i })).sort((a, b) => b.r.n_scored - a.r.n_scored || a.i - b.i).map((x) => x.r);
}

function TrackRecord({ data }: { data: Ledger }) {
  const rows = sortRows(data.rows);
  const scored = rows.filter((r) => r.n_scored > 0);
  const unscored = rows.filter((r) => r.n_scored === 0);
  if (!rows.length) return <Empty>No claims of this company have a metric family and horizon yet.</Empty>;
  return (
    <>
      {scored.length === 0 ? (
        <Empty>None of this company's claims can be scored yet; the groups below say how many claims each has.</Empty>
      ) : (
        <div className="tr-grid">
          {scored.map((r) => (
            <TrackCard key={`${r.metric_family}-${r.horizon}`} r={r} />
          ))}
        </div>
      )}
      {unscored.length > 0 && (
        <details className="card unscored">
          <summary>
            {unscored.length} more group{unscored.length === 1 ? "" : "s"} with no scored claims yet (
            {unscored.reduce((s, r) => s + r.n_claims, 0)} claims)
          </summary>
          <table className="ledger">
            <thead>
              <tr>
                <th scope="col">Metric family</th>
                <th scope="col">Horizon</th>
                <th scope="col">Claims</th>
              </tr>
            </thead>
            <tbody>
              {unscored.map((r) => (
                <tr key={`${r.metric_family}-${r.horizon}`}>
                  <th scope="row">{familyLabel(r.metric_family)}</th>
                  <td>{r.horizon ?? "unknown"}</td>
                  <td>{r.n_claims}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
      {data.note && <p className="small note">{data.note}</p>}
    </>
  );
}

function TrackCard({ r }: { r: LedgerRow }) {
  const small = r.n_scored < MIN_SCORED;
  const name = `${familyLabel(r.metric_family)}, ${r.horizon ?? "unknown horizon"}`;
  return (
    <article className="card tr-card" aria-label={name}>
      <header className="tr-head">
        <h3>
          {familyLabel(r.metric_family)} <span className="muted">· {r.horizon ?? "unknown horizon"}</span>
        </h3>
        {small && <span className="badge warn">fewer than {MIN_SCORED} scored: says little</span>}
      </header>
      <div className="tr-figures">
        <div className="tr-fig">
          <span className="label-sm">This company</span>
          <span className="rate">{pct(r.fulfilled_rate)}</span>
          <span className="tr-n">n = {r.n_scored}</span>
        </div>
        <div className="tr-fig peer">
          <span className="label-sm">Peer base rate</span>
          <span className="rate peer-rate">{r.peer.n_scored > 0 ? pct(r.peer.fulfilled_rate) : "n/a"}</span>
          <span className="tr-n">{r.peer.n_scored > 0 ? `n = ${r.peer.n_scored}` : "none scored"}</span>
        </div>
      </div>
      <RateCompare
        rows={[
          { label: "This company", rate: r.fulfilled_rate, interval: r.interval, n: r.n_scored, tone: "company" },
          { label: "Peers", rate: r.peer.fulfilled_rate, interval: r.peer.interval, n: r.peer.n_scored, tone: "peer" },
        ]}
      />
      <details className="tr-more">
        <summary>Details</summary>
        <div className="table-wrap">
          <table className="tr-table">
            <caption className="sr-only">Details for {name}</caption>
            <thead>
              <tr>
                <td />
                <th scope="col">This company</th>
                <th scope="col">Peers</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">Fulfilled</th>
                <td>
                  {r.n_fulfilled} of {r.n_scored}
                </td>
                <td>{r.peer.n_scored > 0 ? `${r.peer.n_fulfilled} of ${r.peer.n_scored}` : "none scored"}</td>
              </tr>
              <tr>
                <th scope="row">95% interval</th>
                <td>{span(r.interval)}</td>
                <td>{r.peer.n_scored > 0 ? span(r.peer.interval) : "–"}</td>
              </tr>
              <tr>
                <th scope="row">Companies</th>
                <td>1</td>
                <td>{r.peer.n_scored > 0 ? r.peer.n_companies : "–"}</td>
              </tr>
              {r.n_withdrawn > 0 && (
                <tr>
                  <th scope="row">Withdrawn</th>
                  <td>{r.n_withdrawn}</td>
                  <td>–</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        <p className="small tr-total">{r.n_claims} claims in this group, scored or not.</p>
      </details>
    </article>
  );
}

/** "80%–98%", or "no interval". */
function span(i: LedgerRow["interval"]): string {
  return i ? `${pct(i.low)}–${pct(i.high)}` : "no interval";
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
      <div className="section-head">
        <h2 id="cl-title">Claims, newest first</h2>
        <p className="hint">Each chip is one claim, coloured by its verdict. Open one to see the sentence, the guidance and what was reported.</p>
      </div>
      <div className="card filters">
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
          <ul className="legend" aria-label="Counts">
            <li>
              <b>{claims.data.counts.propositions}</b> claims
            </li>
            <li>
              <b>{claims.data.counts.scored}</b> scored
            </li>
            {Object.entries(claims.data.counts.by_status).map(([k, v]) => (
              <li key={k}>
                <span className={`dot ${k}`} aria-hidden="true" />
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
                <div key={year} className="year-row">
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
        </>
      )}
    </section>
  );
}
