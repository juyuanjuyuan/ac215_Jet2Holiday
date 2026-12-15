import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { Claim, DynamicEvent, SnapshotProbability } from "../api/types";
import { eventMarks, publishedPoints, replayPoints } from "../lib/history";
import { ClaimView } from "../pages/ClaimPage";
import { makeClaim } from "../test/fixtures";
import { ProbabilityHistory } from "./ProbabilityHistory";

// an open claim as contract 1.5.0 serves it: two points earlier weekly runs published, the current one, and the replay (history)
// that the current model recomputes, charted as its own labelled series (ADR-0051, amended 2026-12-15)
const live: SnapshotProbability = {
  status: "available", display: "shown", p_fulfilled: 0.6384, horizon: "90", as_of: "2026-12-04", expected_release: "2027-02-10",
  model: "B2p", model_version: "m4-11-b2p:m401_B2p_frozen_20261123_r1", previous: null,
  history: [
    { as_of: "2026-11-05", horizon: "t0", p_fulfilled: 0.11 }, { as_of: "2026-11-12", horizon: "90", p_fulfilled: 0.3 },
    { as_of: "2026-11-26", horizon: "90", p_fulfilled: 0.22 }, { as_of: "2026-12-03", horizon: "30", p_fulfilled: 0.5 },
  ],
  published: [
    { as_of: "2026-11-20", horizon: "90", p_fulfilled: 0.6287, model_version: "m4-11-b2p:m401_B2p_frozen_20261123_r1", serving_run: "serving_20261124_r1" },
    { as_of: "2026-11-30", horizon: "30", p_fulfilled: 0.6512, model_version: "m4-11-b2p:m401_B2p_frozen_20261123_r1", serving_run: "serving_20261130_r1" },
  ],
  reason: null,
};

// contract 1.6.0 (ADR-0052): a 10-Q and an 8-K that repeats the guidance on one day, and an 8-K that changes it later
const SEC = "https://www.sec.gov/Archives/edgar/data/11/";
const events: DynamicEvent[] = [
  { date: "2026-11-24", kind: "quarter_reported", source_id: "0000000011-26-000101", filing_url: `${SEC}000000001126000101/`, form: "10-Q",
    fiscal_period: "Q3" },
  { date: "2026-11-24", kind: "guidance_reaffirmed", source_id: "c2#1", filing_url: `${SEC}000000001126000100/`, form: "8-K",
    fiscal_period: null },
  { date: "2026-11-29", kind: "guidance_updated", source_id: "c3#1", filing_url: null, form: null, fiscal_period: null },
];

function openClaim(dynamic: Partial<SnapshotProbability> = {}): Claim {
  const c = makeClaim();
  return makeClaim({
    source: { ...c.source, t0_date: "2026-11-05" },
    verdict: { status: "indeterminate", reason: "not_yet_reported", resolved_at: null },
    actual: { ...c.actual, status: "not_available", value: null, reported_on: null, reason: "not reported yet" },
    dynamic: { ...live, ...dynamic },
  });
}

function section() {
  return screen.getByRole("region", { name: "Probability over time" });
}

describe("Probability over time", () => {
  it("charts the replay and the published points, each labelled as what it is", () => {
    render(<ProbabilityHistory it={openClaim()} />);
    const s = section();
    const img = within(s).getByRole("img");
    expect(img).toHaveAccessibleName(
      "Probability the guidance is met. Replayed weekly by the current model: 11% on 2026-11-05 to 50% on 2026-12-03. " +
        "Published: 63% on 2026-11-20 to 64% on 2026-12-04. Issued 2026-11-05",
    );
    expect(within(s).getByRole("list", { name: "Series" })).toHaveTextContent(
      "Replayed: the current model, from the filings public each week (recomputed by every weekly run; not shown at the time)" +
        "Published: the value the app showed that week",
    );
    // the replay is broken where the model horizon changes; the claim-date point stands alone
    expect([...img.querySelectorAll("path.replay-line")].map((p) => p.getAttribute("data-horizon"))).toEqual(["90", "30"]);
    expect(img.querySelectorAll("circle.replay-t0")).toHaveLength(1);
    expect(img.querySelectorAll("circle.dot")).toHaveLength(3);
    const [published, replayed] = within(s).getAllByRole("table");
    expect(within(published).getAllByRole("row").slice(1).map((r) => r.textContent)).toEqual([
      "2026-11-2063%90-day modelserving_20261124_r1",
      "2026-11-3065%30-day modelserving_20261130_r1",
      "2026-12-0464%90-day modelserved now",
    ]);
    expect(within(replayed).getAllByRole("row").slice(1).map((r) => r.textContent)).toEqual([
      "2026-11-0511%model at issue", "2026-11-1230%90-day model", "2026-11-2622%90-day model", "2026-12-0350%30-day model",
    ]);
    expect(s).toHaveTextContent("The 4 replayed values (recomputed, not shown at the time)");
    expect(s).toHaveTextContent("these values were not shown at the time");
    expect(s).toHaveTextContent("they are never recomputed");
    expect(s).toHaveTextContent("issued 2026-11-05");
    expect(s).toHaveTextContent("Not investment advice.");
  });

  it("charts the replay when only the current value has been published", () => {
    render(<ProbabilityHistory it={openClaim({ published: [] })} />);
    const img = within(section()).getByRole("img");
    expect(img).toHaveAccessibleName(/Published: 64% on 2026-12-04 to 64% on 2026-12-04\./);
    expect(img.querySelectorAll("circle.dot")).toHaveLength(1);
    expect(img.querySelector("path.series")).toBeNull();
  });

  it("shows a point's value on keyboard focus", () => {
    render(<ProbabilityHistory it={openClaim()} />);
    const dot = screen.getByRole("img").querySelectorAll("circle.dot")[1];
    fireEvent.focus(dot);
    expect(section().querySelector(".tooltip")).toHaveTextContent("2026-11-30Published: 65% · 30-day modelReplayed: none that week");
    fireEvent.blur(dot);
    expect(section().querySelector(".tooltip")).toBeNull();
  });

  it("shows a single point as a plain value, also when the API predates contract 1.5.0", () => {
    render(<ProbabilityHistory it={openClaim({ published: undefined, history: [] })} />);
    const s = section();
    expect(within(s).queryByRole("img")).toBeNull();
    expect(s).toHaveTextContent("64%as of 2026-12-04, 90-day model. Only one weekly value has been published");
    expect(s).toHaveTextContent("Issued 2026-11-05.");
  });

  it("reveals no prediction for a held-out claim", () => {
    const withheld: SnapshotProbability = {
      ...live, status: "withheld", display: null, p_fulfilled: null, horizon: null, as_of: null, model: null, model_version: null,
      history: [], published: [], reason: "held-out claim (ADR-0025): predictions are withheld",
    };
    const c = makeClaim({ source: { ...makeClaim().source, t0_date: "2025-03-04" }, dynamic: withheld,
                          verdict: { status: "fulfilled", reason: null, resolved_at: "2025-07-30" } });
    render(<ProbabilityHistory it={c} />);
    const s = section();
    expect(within(s).queryByRole("img")).toBeNull();
    expect(within(s).queryByRole("table")).toBeNull();
    expect(s).toHaveTextContent("Withheld: held-out claim (ADR-0025): predictions are withheld.");
    expect(s).toHaveTextContent("Issued 2025-03-04; resolved 2025-07-30, fulfilled.");
    expect(s.textContent).not.toMatch(/\d%/);
  });

  it("gives a resolved claim without weekly probabilities its issue and verdict dates", () => {
    const c = makeClaim({ verdict: { status: "not_fulfilled", reason: "below the range", resolved_at: "2016-04-26" } });
    render(<ProbabilityHistory it={c} />);
    const s = section();
    expect(within(s).queryByRole("img")).toBeNull();
    expect(s).toHaveTextContent("No weekly probability was published for this claim: not a live claim.");
    expect(s).toHaveTextContent("Issued 2016-01-26; resolved 2016-04-26, not fulfilled.");
  });

  it("marks the verdict and its date when a charted claim is resolved", () => {
    const c = openClaim();
    render(<ProbabilityHistory it={{ ...c, verdict: { status: "fulfilled", reason: null, resolved_at: "2027-02-12" } }} />);
    expect(screen.getByRole("img")).toHaveAccessibleName(/ Issued 2026-11-05; fulfilled 2027-02-12$/);
    expect(screen.getByRole("img").querySelector(".mark-verdict.met")).not.toBeNull();
  });

  it("marks what the company filed since the claim date, as filings and not as causes", () => {
    render(<ProbabilityHistory it={openClaim({ events })} />);
    const s = section();
    const img = within(s).getByRole("img");
    expect(img).toHaveAccessibleName(
      /Issued 2026-11-05\. Filed since: Q3 report and guidance reaffirmed 2026-11-24; guidance updated 2026-11-29$/,
    );
    expect([...img.querySelectorAll("line.event-line")].map((l) => [l.getAttribute("data-date"), l.classList.contains("report")]))
      .toEqual([["2026-11-24", true], ["2026-11-29", false]]);
    expect([...img.querySelectorAll("text.event-text")].map((t) => t.textContent)).toContain("Q3 report");
    expect(within(s).getByRole("list", { name: "Series" })).toHaveTextContent("Filed: the company's quarterly reports and later "
      + "statements of this guidance (when filed, not what moved the line)");
    expect(s).toHaveTextContent("They say when something was filed, not that it moved the probability");
    const table = within(s).getAllByRole("table")[0];
    expect(within(table).getAllByRole("row").slice(1).map((r) => r.textContent)).toEqual([
      "2026-11-24Q3 report (10-Q)SEC filing", "2026-11-24guidance reaffirmed (8-K)SEC filing", "2026-11-29guidance updatedc3#1",
    ]);
    expect(within(table).getAllByRole("link")[0]).toHaveAttribute("href", `${SEC}000000001126000101/`);
    expect(s).toHaveTextContent("The 3 filings marked on the chart");
  });

  it("names the filings since the previous point in the hover readout", () => {
    render(<ProbabilityHistory it={openClaim({ events })} />);
    const dot = screen.getByRole("img").querySelectorAll("circle.dot")[1];   // 2026-11-30; the previous charted date is 2026-11-26
    fireEvent.focus(dot);
    expect(section().querySelector(".tooltip")).toHaveTextContent(
      "2026-11-30Published: 65% · 30-day modelReplayed: none that weekFiled since the previous point:guidance updated",
    );
  });

  it("says when the served filings hold no event, and says nothing when the API predates contract 1.6.0", () => {
    const { unmount } = render(<ProbabilityHistory it={openClaim({ events: [] })} />);
    expect(section()).toHaveTextContent(
      "No report or later statement of this guidance by the company between 2026-11-05 and 2026-12-04 is in the filings this site serves",
    );
    expect(screen.getByRole("img").querySelector("line.event-line")).toBeNull();
    unmount();
    render(<ProbabilityHistory it={openClaim()} />);
    expect(section()).not.toHaveTextContent("No report or later statement");
  });

  it("appears on the claim page", () => {
    render(
      <MemoryRouter>
        <ClaimView it={openClaim()} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("heading", { name: "Probability over time" })).toBeInTheDocument();
  });
});

describe("publishedPoints", () => {
  it("orders by date and lets the probability served now win its own date", () => {
    const c = openClaim({ published: [...(live.published ?? []), { ...live.published![0], as_of: "2026-12-04", p_fulfilled: 0.5, serving_run: "x" }] });
    expect(publishedPoints(c).map((p) => [p.as_of, p.p, p.run])).toEqual([
      ["2026-11-20", 0.6287, "serving_20261124_r1"], ["2026-11-30", 0.6512, "serving_20261130_r1"], ["2026-12-04", 0.6384, null]]);
  });

  it("is empty unless the dynamic probability is available", () => {
    expect(publishedPoints(openClaim({ status: "withheld", p_fulfilled: null }))).toEqual([]);
  });
});

describe("replayPoints", () => {
  it("returns the history oldest first, and nothing unless the dynamic probability is available", () => {
    const c = openClaim({ history: [...live.history].reverse() });
    expect(replayPoints(c).map((r) => [r.as_of, r.horizon, r.p])).toEqual([
      ["2026-11-05", "t0", 0.11], ["2026-11-12", "90", 0.3], ["2026-11-26", "90", 0.22], ["2026-12-03", "30", 0.5]]);
    expect(replayPoints(openClaim({ status: "withheld", p_fulfilled: null }))).toEqual([]);
  });
});

describe("eventMarks", () => {
  it("groups a day's events into one marker, the report first, and is empty unless the probability is available", () => {
    const c = openClaim({ events: [...events].reverse() });
    expect(eventMarks(c).map((m) => [m.date, m.report, m.guidance, m.events.length])).toEqual([
      ["2026-11-24", "Q3 report", "guidance reaffirmed", 2], ["2026-11-29", null, "guidance updated", 1]]);
    expect(eventMarks(openClaim({ status: "withheld", p_fulfilled: null, events }))).toEqual([]);
    expect(eventMarks(openClaim({ events: undefined }))).toEqual([]);
  });
});
