import { useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { api } from "../api/client";
import { useApi } from "../api/useApi";
import { DISCLAIMER, NoticeContext } from "./notice";

export function Layout() {
  const [notice, setNotice] = useState<string | null>(null);
  const version = useApi("version", (s) => api.version(s));
  const { pathname } = useLocation();
  // the data version line's own profile field (docs/data-versioning.md), not the wording of the notice
  const profile = version.status === "ok" ? /\bprofile=(\S+)/.exec(version.data.data_version)?.[1] : undefined;

  return (
    <NoticeContext.Provider value={setNotice}>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <header className="top">
        <div className="wrap">
          <Link to="/" className="brand">
            <svg className="logo" viewBox="0 0 32 32" aria-hidden="true">
              <rect x="3" y="4" width="26" height="24" rx="5" className="logo-page" />
              <path d="M9 12h9M9 17h14M9 22h7" className="logo-lines" />
              <circle cx="24" cy="11" r="3.2" className="logo-dot" />
            </svg>
            Claim Ledger
          </Link>
          <p className="tagline">What companies said they expected, and what they reported later.</p>
          <nav className="nav" aria-label="Screens">
            <NavLink to="/" end className={({ isActive }) => (isActive || pathname.startsWith("/companies") ? "active" : "")}>
              Companies
            </NavLink>
            <NavLink to="/live">Live claim</NavLink>
            <NavLink to="/calibration">Calibration</NavLink>
            <NavLink to="/ladder">Ladder</NavLink>
          </nav>
          {profile === "sample" && <span className="scope-pill">Sample data</span>}
        </div>
      </header>
      <main id="main" className="wrap">
        <Outlet />
      </main>
      <footer className="wrap foot">
        <p>{notice ?? DISCLAIMER}</p>
        {notice && !notice.includes("Not investment advice") && <p>{DISCLAIMER}</p>}
        <p>
          Claims were extracted from SEC filings by an LLM and not checked by a person; verdicts compare them with the first-reported
          XBRL figures. Rates are counts with their sample size and interval, not a score of the company.
        </p>
        <p className="small" data-testid="attribution">
          Built with PriorLabs-TabPFN: the dynamic and metric-family probabilities come from TabPFN models (
          <a href="https://huggingface.co/Prior-Labs/TabPFN-v2-clf">Prior Labs License</a>).
        </p>
        <p className="small" data-testid="versions">
          {version.status === "ok"
            ? `Versions: code ${version.data.code_commit}; data ${version.data.data_version}; model ${version.data.model_version}; contract ${version.data.contract_version}`
            : version.status === "error"
              ? "Versions: not available"
              : "Versions: loading…"}
        </p>
      </footer>
    </NoticeContext.Provider>
  );
}
