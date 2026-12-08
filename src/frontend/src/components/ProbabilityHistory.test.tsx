import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { Claim, SnapshotProbability } from "../api/types";
import { publishedPoints } from "../lib/history";
import { ClaimView } from "../pages/ClaimPage";
import { makeClaim } from "../test/fixtures";
import { ProbabilityHistory } from "./ProbabilityHistory";

// an open claim as contract 1.5.0 serves it: two points earlier weekly runs published, the current one, and a recomputed history
// whose values differ (it must never be charted)
const live: SnapshotProbability = {
  status: "available", display: "shown", p_fulfilled: 0.6384, horizon: "90", as_of: "2026-12-04", expected_release: "2027-02-10",
  model: "B2p", model_version: "m4-11-b2p:m401_B2p_frozen_20261123_r1", previous: null,
  history: [{ as_of: "2026-11-05", horizon: "90", p_fulfilled: 0.11 }, { as_of: "2026-11-26", horizon: "90", p_fulfilled: 0.22 }],
  published: [
    { as_of: "2026-11-20", horizon: "90", p_fulfilled: 0.6287, model_version: "m4-11-b2p:m401_B2p_frozen_20261123_r1", serving_run: "serving_20261124_r1" },
    { as_of: "2026-11-30", horizon: "30", p_fulfilled: 0.6512, model_version: "m4-11-b2p:m401_B2p_frozen_20261123_r1", serving_run: "serving_20261130_r1" },
  ],
  reason: null,
};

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
  it("charts the published points and the current one, never the recomputed history", () => {
    render(<ProbabilityHistory it={openClaim()} />);
    const s = section();
    expect(within(s).getByRole("img")).toHaveAccessibleName(
      "Probability the guidance is met, as published each week: 63% on 2026-11-20 to 64% on 2026-12-04; issued 2026-11-05",
    );
    const rows = within(s).getAllByRole("row").slice(1).map((r) => r.textContent);
    expect(rows).toEqual([
      "2026-11-2063%90-day modelserving_20261124_r1",
      "2026-11-3065%30-day modelserving_20261130_r1",
      "2026-12-0464%90-day modelserved now",
    ]);
    expect(s).not.toHaveTextContent("11%");
    expect(s).not.toHaveTextContent("22%");
    expect(s).toHaveTextContent("issued 2026-11-05");
    expect(s).toHaveTextContent("no earlier point is recomputed");
    expect(s).toHaveTextContent("Not investment advice.");
  });

  it("shows a point's value on keyboard focus", () => {
    render(<ProbabilityHistory it={openClaim()} />);
    const dot = screen.getByRole("img").querySelectorAll("circle.dot")[1];
    fireEvent.focus(dot);
    expect(section().querySelector(".tooltip")).toHaveTextContent("65%2026-11-30 · 30-day model");
    fireEvent.blur(dot);
    expect(section().querySelector(".tooltip")).toBeNull();
  });

  it("shows a single point as a plain value, also when the API predates contract 1.5.0", () => {
    render(<ProbabilityHistory it={openClaim({ published: undefined })} />);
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
    expect(screen.getByRole("img")).toHaveAccessibleName(/; issued 2026-11-05; fulfilled 2027-02-12$/);
    expect(screen.getByRole("img").querySelector(".mark-verdict.met")).not.toBeNull();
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
