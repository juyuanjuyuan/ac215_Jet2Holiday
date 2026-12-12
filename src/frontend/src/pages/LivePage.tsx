import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import type { Claim, PredictClaimInput, PredictResponse, SnapshotProbability } from "../api/types";
import { useApi } from "../api/useApi";
import { useNotice } from "../components/notice";
import { ExplanationPanel } from "../components/ExplanationPanel";
import { NumberLine } from "../components/OutcomeChart";
import { Empty, ErrorState, Loading } from "../components/States";
import { companyLabel, familyLabel, guidance, interval, pct, sortCompanies } from "../lib/format";

type Request = { claim_id: string; label: string } | { input: PredictClaimInput; label: string };
const PERIOD = /^FY[0-9]{4}(Q[1-4])?$/;

/** Screen 3, Live claim (M4-06.4): pick an open claim or type one; POST /v1/predict answers. */
export function LivePage() {
  // `/live?claim=<id>` opens with that claim answered (the claim page links here for open claims); `?mode=typed` opens the form
  const [params] = useSearchParams();
  const linked = params.get("claim");
  const [mode, setMode] = useState<"open" | "typed">(params.get("mode") === "typed" ? "typed" : "open");
  const [request, setRequest] = useState<Request | null>(linked ? { claim_id: linked, label: linked } : null);
  const toTool = () => document.getElementById("live-tool")?.scrollIntoView?.({ behavior: "smooth", block: "start" });

  return (
    <>
      {/* a link to one claim (`?claim=`) comes for the answer: the introduction shrinks to its title */}
      <section className={linked ? "intro intro-compact" : "intro"} aria-labelledby="live-title">
        <p className="intro-kicker">Guidance not reported yet</p>
        <h1 id="live-title" className="intro-title">
          Live claim
        </h1>
        <p className="intro-lead">Ask the model about guidance whose outcome is not known yet.</p>
        {!linked && (
          <>
            <ol className="intro-steps">
              <li>
                <b>Choose</b> an open claim from a filing, or type your own.
              </li>
              <li>
                <b>Get</b> the probability that the guidance is met, with its interval.
              </li>
              <li>
                <b>See why</b>: what moves the estimate, and the filing sentences behind it.
              </li>
            </ol>
            <button type="button" className="intro-next" onClick={toTool}>
              Try it <span aria-hidden="true">↓</span>
            </button>
          </>
        )}
      </section>
      <div id="live-tool" className="tool">
        <div className="tabs" role="group" aria-label="How to choose a claim">
          <button type="button" className="tab" aria-pressed={mode === "open"} onClick={() => setMode("open")}>
            Pick an open claim
          </button>
          <button type="button" className="tab" aria-pressed={mode === "typed"} onClick={() => setMode("typed")}>
            Type a claim
          </button>
        </div>
        <div className="live-grid">
          <section className="card live-input" aria-label={mode === "open" ? "Open claims" : "Type a claim"}>
            {mode === "open" ? (
              <OpenClaims onPick={(c) => setRequest({ claim_id: c.claim_id, label: claimLabel(c) })} selected={request && "claim_id" in request ? request.claim_id : null} />
            ) : (
              <TypedClaim onSubmit={(input, label) => setRequest({ input, label })} />
            )}
          </section>
          <section className="live-result" aria-live="polite" aria-label="Answer">
            {request ? <Answer request={request} /> : <Empty>Choose a claim to see the model's answer.</Empty>}
          </section>
        </div>
      </div>
    </>
  );
}

function claimLabel(c: Claim): string {
  return `${c.ticker ?? c.cik} · ${familyLabel(c.claim.metric_family)} ${c.claim.target_period ?? ""}`;
}

function OpenClaims({ onPick, selected }: { onPick: (c: Claim) => void; selected: string | null }) {
  const [q, setQ] = useState("");
  const key = q.trim().length >= 2 ? q.trim().toLowerCase() : "";
  const claims = useApi(`open:${key}`, (s) => api.openClaims(key, s));
  useNotice(claims.status === "ok" ? claims.data.notice : undefined);
  return (
    <>
      <label>
        Search open claims
        <input type="search" placeholder="Ticker, company or metric" value={q} onChange={(e) => setQ(e.target.value)} />
      </label>
      {claims.status === "loading" && <Loading what="open claims" />}
      {claims.status === "error" && <ErrorState what="the open claims" error={claims.error} onRetry={claims.retry} />}
      {claims.status === "ok" &&
        (claims.data.items.length === 0 ? (
          <Empty>{claims.data.note ?? (key ? "No open claim matches this search." : "There are no open claims in this deployment.")}</Empty>
        ) : (
          <>
            <p className="small">
              {claims.data.total} open claim{claims.data.total === 1 ? "" : "s"}
              {claims.data.total > claims.data.n ? `, showing ${claims.data.n}` : ""}. Newest first.
            </p>
            <ul className="pick-list">
              {claims.data.items.map((c) => (
                <li key={c.claim_id}>
                  <button type="button" className="pick" aria-pressed={selected === c.claim_id} onClick={() => onPick(c)}>
                    <b>{claimLabel(c)}</b>
                    <span className="small block">
                      guided {guidance(c.claim.guidance)} · made {c.source.t0_date ?? "date unknown"}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </>
        ))}
    </>
  );
}

function TypedClaim({ onSubmit }: { onSubmit: (input: PredictClaimInput, label: string) => void }) {
  const companies = useApi("companies", (s) => api.companies(s));
  const [cik, setCik] = useState("");
  const [family, setFamily] = useState<PredictClaimInput["metric_family"]>("revenue");
  const [period, setPeriod] = useState("");
  const [comparison, setComparison] = useState<PredictClaimInput["comparison"]>("level");
  const [op, setOp] = useState<PredictClaimInput["guidance"]["op"]>("between");
  const [value, setValue] = useState("");
  const [low, setLow] = useState("");
  const [high, setHigh] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  const unit: "usd" | "pct" = comparison === "level" ? "usd" : "pct";
  const scale = unit === "usd" ? 1e9 : 1;                         // amounts are typed in billions of dollars, growth in percent
  const unitText = unit === "usd" ? "$ billion" : "% growth";

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const items = companies.status === "ok" ? companies.data.items : [];
    const chosen = cik || sortCompanies(items)[0]?.cik || "";
    const per = period.trim().toUpperCase();
    const num = (s: string) => (s.trim() === "" ? NaN : Number(s));
    if (!chosen) return setProblem("Choose a company.");
    if (!PERIOD.test(per)) return setProblem("Target period: FY and a year, optionally a quarter, for example FY2026 or FY2026Q4.");
    const g: PredictClaimInput["guidance"] = { op, unit };
    if (op === "between") {
      const lo = num(low);
      const hi = num(high);
      if (!Number.isFinite(lo) || !Number.isFinite(hi) || lo >= hi) return setProblem("Enter a low and a high value, low below high.");
      g.low = lo * scale;
      g.high = hi * scale;
    } else {
      const v = num(value);
      if (!Number.isFinite(v)) return setProblem("Enter a value.");
      g.value = v * scale;
    }
    setProblem(null);
    const c = items.find((x) => x.cik === chosen);
    onSubmit({ cik: chosen, metric_family: family, target_period: per, comparison, guidance: g }, `${c?.ticker ?? chosen} · ${familyLabel(family)} ${per} (typed)`);
  };

  if (companies.status === "loading") return <Loading what="companies" />;
  if (companies.status === "error") return <ErrorState what="the companies" error={companies.error} onRetry={companies.retry} />;
  return (
    <form className="typed-form" onSubmit={submit} noValidate>
      <label>
        Company
        <select value={cik || sortCompanies(companies.data.items)[0]?.cik || ""} onChange={(e) => setCik(e.target.value)}>
          {sortCompanies(companies.data.items).map((c) => (
            <option key={c.cik} value={c.cik}>
              {companyLabel(c)}
            </option>
          ))}
        </select>
      </label>
      <div className="form-row">
        <label>
          Metric family
          <select value={family} onChange={(e) => setFamily(e.target.value as PredictClaimInput["metric_family"])}>
            <option value="revenue">revenue</option>
            <option value="gross_margin">gross margin</option>
            <option value="capex">capex</option>
          </select>
        </label>
        <label>
          Target period
          <input type="text" placeholder="FY2026Q4" value={period} onChange={(e) => setPeriod(e.target.value)} />
        </label>
      </div>
      <div className="form-row">
        <label>
          Guidance is
          <select value={comparison} onChange={(e) => setComparison(e.target.value as PredictClaimInput["comparison"])}>
            <option value="level">an amount</option>
            <option value="yoy_pct">growth on the year before</option>
          </select>
        </label>
        <label>
          Kind
          <select value={op} onChange={(e) => setOp(e.target.value as PredictClaimInput["guidance"]["op"])}>
            <option value="between">a range</option>
            <option value=">=">at least</option>
            <option value="<=">at most</option>
            <option value="=">about</option>
          </select>
        </label>
      </div>
      {op === "between" ? (
        <div className="form-row">
          <label>
            Low ({unitText})
            <input type="text" inputMode="decimal" value={low} onChange={(e) => setLow(e.target.value)} />
          </label>
          <label>
            High ({unitText})
            <input type="text" inputMode="decimal" value={high} onChange={(e) => setHigh(e.target.value)} />
          </label>
        </div>
      ) : (
        <label>
          Value ({unitText})
          <input type="text" inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} />
        </label>
      )}
      {problem && (
        <p className="form-problem" role="alert">
          {problem}
        </p>
      )}
      <button type="submit" className="btn primary">
        Ask the model
      </button>
    </form>
  );
}

function Answer({ request }: { request: Request }) {
  const key = "claim_id" in request ? `id:${request.claim_id}` : `in:${JSON.stringify(request.input)}`;
  const res = useApi(key, (s) => api.predict("claim_id" in request ? { claim_id: request.claim_id } : request.input, s));
  if (res.status === "loading") return <Loading what="the model's answer" />;
  if (res.status === "error") return <ErrorState what="the model's answer" error={res.error} onRetry={res.retry} />;
  return <AnswerView r={res.data} label={request.label} />;
}

function snapshot(label: string, sp: SnapshotProbability | undefined) {
  if (!sp || sp.status !== "available" || sp.p_fulfilled === null) return null;
  return (
    <li key={label}>
      <b>{pct(sp.p_fulfilled)}</b> {label}
      <span className="small block">
        as of {sp.as_of ?? "unknown"}
        {sp.model ? `, model ${sp.model}` : ""}
      </span>
    </li>
  );
}

export function AnswerView({ r, label }: { r: PredictResponse; label: string }) {
  const p = r.prediction;
  const typed = r.input !== null;
  const baseRate = p?.method.startsWith("baseline") ?? false;
  const fam = familyLabel(r.target.metric_family);
  // The claim's probability is the weekly model's when the API marks it `shown` (contract 1.2.0, ADR-0041 addendum); otherwise the
  // answer's own probability (today the family's base rate). The other served probabilities are listed below it.
  const headline = r.dynamic?.status === "available" && r.dynamic.display === "shown" && r.dynamic.p_fulfilled !== null ? r.dynamic : null;
  const others = [
    headline ? null : snapshot("latest weekly estimate from SEC filings", r.dynamic),
    snapshot("with analyst consensus", r.analyst_probability),
    snapshot("combined model", r.combined_probability),
  ].filter(Boolean);
  return (
    <article className="card answer">
      <p className="eyebrow">{label === r.claim_id ? `${fam} ${r.target.target_period ?? ""} · made ${r.target.t0_date ?? "date unknown"}` : label}</p>
      <p className="guided">
        Guided {guidance(r.threshold)}
        {r.target.target_period ? ` for ${r.target.target_period}` : ""}
      </p>
      {r.status === "available" && p ? (
        <>
          {headline ? (
            <>
              <div className="answer-figure">
                <span className="rate">{pct(headline.p_fulfilled)}</span>
                <span>chance the guidance is met</span>
              </div>
              <p className="small">
                {headline.model ? `model ${headline.model}` : "model"}, from filings public by {headline.as_of ?? "then"}
                {headline.horizon && headline.horizon !== "t0" ? ` (${headline.horizon} days before the expected release)` : ""}
              </p>
              <p className="answer-basis">
                For reference, the base rate: of {p.n} {fam.toLowerCase()} claims checked before {p.as_of}, {pct(p.p_fulfilled)} came true (
                {interval(p.interval)}).
              </p>
            </>
          ) : (
            <>
              <div className="answer-figure">
                <span className="rate">{pct(p.p_fulfilled)}</span>
                <span>chance the guidance is met</span>
              </div>
              <p className="small">
                {interval(p.interval)} · n = {p.n} · as of {p.as_of}
              </p>
              <p className="answer-basis">
                {baseRate
                  ? `This is the base rate: of ${p.n} ${fam.toLowerCase()} claims checked before ${p.as_of}, ${pct(p.p_fulfilled)} came true. It is the same for every ${fam.toLowerCase()} claim and says nothing specific about this company or this number.`
                  : `From the model (${p.method}).`}
              </p>
            </>
          )}
          <h2 className="sub">The predicted value against the guidance</h2>
          {p.outcome.status === "available" ? (
            <NumberLine guidance={r.threshold} model={p.outcome} />
          ) : (
            <p className="why">
              {p.outcome.status === "withheld" ? "Withheld" : "Not available"}: {p.outcome.reason ?? "no reason given"}
            </p>
          )}
          {others.length > 0 && (
            <>
              <h2 className="sub">Other probabilities served for this claim</h2>
              <ul className="probs">{others}</ul>
            </>
          )}
        </>
      ) : (
        <div className="state empty">
          <p>
            <b>{r.status === "withheld" ? "Withheld" : "Not enough support for a probability"}</b>
          </p>
          <p>{r.reason ?? "No reason given."}</p>
        </div>
      )}
      {!typed && r.explanation?.status === "available" && <ExplanationPanel claimId={r.claim_id} />}
      {!typed && (
        <p className="small">
          <Link to={`/claims/${encodeURIComponent(r.claim_id)}`}>Open this claim: its sentence and filing</Link>
        </p>
      )}
      <p className="small">A probability, not a promise. Not investment advice.</p>
    </article>
  );
}
