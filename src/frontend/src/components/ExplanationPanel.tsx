import { api } from "../api/client";
import { useApi } from "../api/useApi";
import { interval, pct } from "../lib/format";
import { Loading } from "./States";

export const LLM_NOTICE =
  "Written by an LLM from the cited sources. It explains the model's probability and does not change it. Not investment advice.";

/** M4-06.10: the explanation of a claim's served probability (M4-10 via M4-05.9): text, drivers, track record with n, citations. */
export function ExplanationPanel({ claimId }: { claimId: string }) {
  const res = useApi(`explanation:${claimId}`, (s) => api.explanation(claimId, s));
  return (
    <section className="section explanation" aria-labelledby="expl-title">
      <h2 id="expl-title">Why this probability</h2>
      {res.status === "loading" && <Loading what="the explanation" />}
      {res.status === "error" && <p className="why">The explanation could not be loaded: {res.error.message}</p>}
      {res.status === "ok" &&
        (res.data.status !== "available" || !res.data.explanation ? (
          <p className="why">No explanation: {res.data.reason ?? "none is served for this claim"}.</p>
        ) : (
          <ExplanationBody e={res.data.explanation} />
        ))}
    </section>
  );
}

function ExplanationBody({ e }: { e: NonNullable<import("../api/types").ExplanationResponse["explanation"]> }) {
  const tr = e.track_record;
  return (
    <div className="card pad-card expl-card">
      <p className="expl-kind">
        {e.kind === "template" ? (
          <span className="badge">Template explanation, written by code from the served values</span>
        ) : (
          <span className="badge">LLM explanation</span>
        )}
      </p>
      <p className="expl-text">{e.text}</p>
      <dl>
        <dt>Probability</dt>
        <dd>
          {pct(e.probability.p_fulfilled)} {e.probability.interval ? `(${interval(e.probability.interval)})` : ""} · as of {e.probability.as_of}
        </dd>
        <dt>This company</dt>
        <dd>
          {tr.company.k} of {tr.company.n} came true ({pct(tr.company.rate)}; {interval(tr.company.interval)})
        </dd>
        <dt>Other companies</dt>
        <dd>
          {tr.peer.k} of {tr.peer.n} came true ({pct(tr.peer.rate)}; {interval(tr.peer.interval)})
        </dd>
      </dl>
      {e.drivers.length > 0 && (
        <>
          <h3>What moved the probability</h3>
          <ul className="drivers">
            {e.drivers.map((d) => (
              <li key={d.feature} className={d.sign}>
                {d.sign === "raises" ? "▲" : "▼"} {d.label}
              </li>
            ))}
          </ul>
        </>
      )}
      {e.citations.length > 0 && (
        <>
          <h3>Sources</h3>
          <ol className="citations">
            {e.citations.map((c) => (
              <li key={`${c.accession}-${c.sent_id}`}>
                <q>{c.text}</q>{" "}
                {c.filing_url ? (
                  <a href={c.filing_url} target="_blank" rel="noopener noreferrer">
                    filing {c.accession}
                  </a>
                ) : (
                  <span className="small">filing {c.accession}</span>
                )}
              </li>
            ))}
          </ol>
        </>
      )}
      {e.caveats.length > 0 && (
        <ul className="small caveats">
          {e.caveats.map((c) => (
            <li key={c}>{c}</li>
          ))}
        </ul>
      )}
      <p className="small">{e.kind === "llm" ? LLM_NOTICE : "It explains the model's probability and does not change it. Not investment advice."}</p>
    </div>
  );
}
