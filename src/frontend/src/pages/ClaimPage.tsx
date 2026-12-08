import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";
import type { Claim, FamilyProbability, SnapshotProbability } from "../api/types";
import { useApi } from "../api/useApi";
import { useNotice } from "../components/notice";
import { ExplanationPanel } from "../components/ExplanationPanel";
import { OutcomeChart } from "../components/OutcomeChart";
import { ProbabilityHistory } from "../components/ProbabilityHistory";
import { ErrorState, Loading } from "../components/States";
import { VerdictTag } from "../components/VerdictTag";
import { familyLabel, guidance, interval, money, pct } from "../lib/format";

function Row({ k, children }: { k: string; children: React.ReactNode }) {
  return (
    <>
      <dt>{k}</dt>
      <dd>{children === null || children === undefined || children === "" ? "not available" : children}</dd>
    </>
  );
}

function ExternalLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  );
}

export function ClaimPage() {
  const { id = "" } = useParams();
  const claim = useApi(`claim:${id}`, (s) => api.claim(id, s));
  useNotice(claim.status === "ok" ? claim.data.notice : undefined);

  if (claim.status === "loading") return <Loading what="the claim" />;
  if (claim.status === "error") {
    return (
      <>
        <ErrorState what="this claim" error={claim.error} onRetry={claim.retry} />
        <p>
          <Link to="/">Back to the companies</Link>
        </p>
      </>
    );
  }
  return <ClaimView it={claim.data.item} />;
}

export function ClaimView({ it }: { it: Claim }) {
  const { claim: c, source: s, verdict: v, actual: a, prediction: p } = it;
  const m = p.model;
  // an open claim: the label store marks it indeterminate with reason not_yet_reported (the sample data uses not_resolved)
  const open = v.status === "not_resolved" || v.reason === "not_yet_reported";
  return (
    <article className="detail">
      <p className="crumbs">
        <Link to={`/companies/${it.cik}`}>← {it.ticker ?? it.cik} ledger</Link>
      </p>
      <header className={`verdict-banner ${v.status}`}>
        <div>
          <p className="eyebrow">
            Claim made {s.t0_date ?? "on an unknown date"} · {s.form ?? "filing"}
          </p>
          <h1 className="page-title">
            {it.ticker ?? it.cik}: {familyLabel(c.metric_family)} {c.target_period ?? ""}
          </h1>
          <p className="guided">Guided {guidance(c.guidance)}</p>
          {open ? (
            <p className="why">Open: the outcome is not reported yet.</p>
          ) : (
            v.reason && <p className="why">Why: {v.reason}</p>
          )}
        </div>
        <div className="verdict-side">
          <span className="small">Verdict</span>
          <VerdictTag status={v.status} />
        </div>
      </header>

      <OutcomeChart it={it} />

      <div className="two-col">
        <section className="section">
        <h2>What was said</h2>
        <blockquote>{s.text ?? "Source sentence not available."}</blockquote>
        <dl>
          <Row k="Filing">
            {s.form ?? "filing"}, made public {s.t0_date ?? "date not available"}
          </Row>
          {s.filing_url && (
            <Row k="Source">
              <ExternalLink href={s.filing_url}>Open the filing on sec.gov</ExternalLink>
            </Row>
          )}
        </dl>
      </section>

      <section className="section">
        <h2>The claim, as extracted</h2>
        <dl>
          <Row k="Metric">
            {familyLabel(c.metric_family)}
            {c.metric_text ? ` (${c.metric_text})` : ""}, {c.basis ?? "basis not stated"}
          </Row>
          <Row k="Target period">
            {c.target_period ?? "not stated"}
            {c.horizon ? ` (${c.horizon})` : ""}
          </Row>
          <Row k="Comparison">
            {c.comparison ?? "not stated"}
            {c.base_period ? ` vs ${c.base_period}` : ""}
          </Row>
          <Row k="Guidance">{guidance(c.guidance)}</Row>
          <Row k="Conditions">{c.conditionality}</Row>
        </dl>
      </section>

      </div>

      <section className="section">
        <h2>Later outcome and model</h2>
        <p className="hint">The model's estimate is shown apart from the reported figure and never merged with it.</p>
        <div className="pair">
          <div className={`box ${a.status === "available" ? "" : "na"}`}>
            <h3>Reported (first-reported XBRL)</h3>
            {a.status === "available" ? (
              <>
                <div className="big">{money(a.value, a.unit)}</div>
                <dl>
                  <Row k="First public">{a.reported_on}</Row>
                  {a.filing_url && (
                    <Row k="Reported in">
                      <ExternalLink href={a.filing_url}>Open the filing</ExternalLink>
                    </Row>
                  )}
                </dl>
              </>
            ) : (
              <p className="why">Not available: {a.reason ?? "no reason given"}</p>
            )}
          </div>

          <div className={`box ${m.status === "available" ? "" : "na"}`}>
            <h3>Model estimate{m.model_version ? ` (${m.model_version})` : ""}</h3>
            {m.status === "available" ? (
              <>
                <div className="big">{money(m.value, m.unit)}</div>
                <dl>
                  <Row k={`${Math.round((m.level ?? 0) * 100)}% interval`}>
                    {money(m.low, m.unit)} to {money(m.high, m.unit)}
                  </Row>
                  <Row k="Made as of">{m.as_of}</Row>
                  {m.note && <Row k="Model">{m.note}</Row>}
                </dl>
              </>
            ) : (
              <p className="why">
                {m.status === "withheld" ? "Withheld" : "Not available"}: {m.reason ?? "no reason given"}
              </p>
            )}
          </div>
        </div>
      </section>

      <Probabilities it={it} />
      <ProbabilityHistory it={it} />
      {it.explanation?.status === "available" && <ExplanationPanel claimId={it.claim_id} />}

      {open && (
        <p>
          <Link className="btn primary" to={`/live?claim=${encodeURIComponent(it.claim_id)}`}>
            Ask the model about this open claim
          </Link>
        </p>
      )}
      <p className="small">
        Claim id {it.claim_id}; resolver {it.resolver_version ?? "unknown"}.
      </p>
    </article>
  );
}

function snapshotLine(label: string, sp: SnapshotProbability) {
  if (sp.status === "available" && sp.p_fulfilled !== null) {
    return (
      <li key={label}>
        <b>{pct(sp.p_fulfilled)}</b> {label}
        <span className="small block">
          as of {sp.as_of ?? "unknown"}
          {sp.model ? `, model ${sp.model}` : ""}
          {sp.display === "reported_only" ? " (reported only)" : ""}
        </span>
      </li>
    );
  }
  if (sp.status === "withheld") return <li key={label}>{label}: withheld ({sp.reason ?? "held-out claim"})</li>;
  return null;
}

function familyLine(fp: FamilyProbability) {
  if (fp.status === "withheld") return <li key="family">Family model: withheld ({fp.reason ?? "held-out claim"})</li>;
  if (fp.status !== "available") return null;
  const br = fp.base_rate;
  return (
    <li key="family">
      {fp.display === "shown" && fp.p_fulfilled !== null ? (
        <>
          <b>{pct(fp.p_fulfilled)}</b> from the {familyLabel(fp.family)} model, as of {fp.as_of ?? "the claim's date"}
        </>
      ) : (
        <>The {familyLabel(fp.family)} model does not beat its base rate, so the base rate is the estimate.</>
      )}
      {br && (
        <span className="small block">
          Base rate {pct(br.p_fulfilled)}, n = {br.n}, {interval(br.interval)}
        </span>
      )}
    </li>
  );
}

/** Probabilities that the guidance is met (open claims; contract 1.2.0 and 1.3.0). Nothing is shown when none applies. */
function Probabilities({ it }: { it: Claim }) {
  const lines = [
    familyLine(it.family_probability),
    snapshotLine("latest weekly estimate from SEC filings", it.dynamic),
    snapshotLine("with analyst consensus", it.analyst_probability),
    snapshotLine("combined model", it.combined_probability),
  ].filter(Boolean);
  if (!lines.length) return null;
  return (
    <section className="section">
      <h2>Probability the guidance is met</h2>
      <ul className="probs">{lines}</ul>
    </section>
  );
}
