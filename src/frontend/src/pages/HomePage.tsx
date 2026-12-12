import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useApi } from "../api/useApi";
import { useNotice } from "../components/notice";
import { ErrorState } from "../components/States";
import { companyLabel, sortCompanies } from "../lib/format";

const SCREENS = [
  { to: "/companies", title: "Companies", text: "Each company's record by metric and horizon, next to its peers.", icon: "M5 19V9m5 10V5m5 14v-7m5 7V8" },
  { to: "/live", title: "Live claim", text: "The chance that guidance not yet reported will be met.", icon: "M4 15l5-5 4 4 7-7M15 7h5v5" },
  { to: "/calibration", title: "Calibration", text: "How close the model's estimates came, against simple baselines.", icon: "M5 19L19 5M5 5h.01M9 9h.01M14 12h.01M17 17h.01" },
  { to: "/ladder", title: "Ladder", text: "How much the claims we can check overstate the rest.", icon: "M7 4v16M17 4v16M7 8h10M7 13h10M7 18h10" },
];

/** `/`: the landing page. A company search, the size of the ledger, and one card per screen. */
export function HomePage() {
  const companies = useApi("companies", (s) => api.companies(s));
  const open = useApi("open-claims:", (s) => api.openClaims("", s));
  useNotice(companies.status === "ok" ? companies.data.notice : undefined);
  const navigate = useNavigate();
  const [q, setQ] = useState("");

  const items = useMemo(() => (companies.status === "ok" ? sortCompanies(companies.data.items) : []), [companies]);
  const matches = useMemo(() => {
    const s = q.trim().toLowerCase();
    if (!s) return [];
    const starts = items.filter((c) => (c.ticker ?? "").toLowerCase().startsWith(s));
    const rest = items.filter((c) => !starts.includes(c) && `${c.ticker ?? ""} ${c.name ?? ""}`.toLowerCase().includes(s));
    return [...starts, ...rest].slice(0, 6);
  }, [items, q]);
  const nClaims = items.reduce((n, c) => n + c.n_claims, 0);

  return (
    <div className="home">
      <section className="home-hero" aria-labelledby="home-title">
        <h1 id="home-title" className="home-title">
          Did companies deliver on their <span className="gold">guidance</span>?
        </h1>
        <p className="home-sub">Forward-looking claims from SEC filings, checked against what was reported later.</p>
        <form
          className="home-search"
          role="search"
          onSubmit={(e) => {
            e.preventDefault();
            if (matches[0]) navigate(`/companies/${matches[0].cik}`);
          }}
        >
          <label className="sr-only" htmlFor="home-q">
            Find a company
          </label>
          <input id="home-q" type="search" placeholder="Find a company: ticker or name" value={q} onChange={(e) => setQ(e.target.value)}
            autoComplete="off" />
          {matches.length > 0 && (
            <ul className="home-matches" aria-label="Matching companies">
              {matches.map((c) => (
                <li key={c.cik}>
                  <Link to={`/companies/${c.cik}`}>
                    {companyLabel(c)} <span className="muted">{c.n_claims} claims</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
          {q.trim() && companies.status === "ok" && matches.length === 0 && <p className="small">No company matches.</p>}
        </form>
      </section>

      {companies.status === "error" ? (
        <ErrorState what="the companies" error={companies.error} onRetry={companies.retry} />
      ) : (
        <ul className="stat-row home-stats" aria-label="The ledger">
          <li>
            <b>{companies.status === "ok" ? companies.data.n.toLocaleString("en-US") : "…"}</b>
            <span>companies</span>
          </li>
          <li>
            <b>{companies.status === "ok" ? nClaims.toLocaleString("en-US") : "…"}</b>
            <span>claims</span>
          </li>
          <li>
            <b>{open.status === "ok" ? open.data.total.toLocaleString("en-US") : "…"}</b>
            <span>open claims</span>
          </li>
        </ul>
      )}

      <nav className="home-cards" aria-label="Explore">
        {SCREENS.map((s) => (
          <Link key={s.to} to={s.to} className="card home-card">
            <svg viewBox="0 0 24 24" aria-hidden="true" className="home-icon">
              <path d={s.icon} />
            </svg>
            <span className="home-card-title">{s.title}</span>
            <span className="home-card-text">{s.text}</span>
            <span className="home-arrow" aria-hidden="true">
              →
            </span>
          </Link>
        ))}
      </nav>
    </div>
  );
}
