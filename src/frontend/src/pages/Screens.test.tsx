import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { App } from "../App";
import type { Calibration, ExplanationResponse, LadderResponse, TableStatus } from "../api/types";
import { makeClaim, mockApi, NOTICE, standard } from "../test/fixtures";

const ok: TableStatus = { status: "available", reason: null, producer: "test", computed_at: null };
const off = (reason: string): TableStatus => ({ status: "unavailable", reason, producer: "M4-03: src/selection", computed_at: null });
const wilson = (low: number, high: number) => ({ low, high, level: 0.95, method: "wilson" as const });

const calibration: Calibration = {
  data_version: "d", model_version: "m", metric_family: "revenue", set: "development", notice: NOTICE,
  note: "Development folds only; not the held-out test.",
  numeric: {
    table: ok,
    rows: [
      { model: "A0", model_label: "A0 quantile model", year: "2020", n: 382, unit: "pp", mae: 8.02, pinball: 3.5, coverage: 0.492, mean_width: 9.4, level: 0.8 },
      { model: "B3", model_label: "B3 guidance midpoint", year: "2020", n: 382, unit: "pp", mae: 8.65, pinball: null, coverage: null, mean_width: null, level: null },
      { model: "A0", model_label: "A0 quantile model", year: "all", n: 2603, unit: "pp", mae: 4.46, pinball: 1.9, coverage: 0.796, mean_width: 13.4, level: 0.8 },
      { model: "B3", model_label: "B3 guidance midpoint", year: "all", n: 2603, unit: "pp", mae: 4.72, pinball: null, coverage: null, mean_width: null, level: null },
    ],
  },
  probability: {
    table: ok,
    rows: [
      { source: "base_rate", horizon: "t0", n: 2603, brier: 0.1697, brier_minus_base_rate: null, ece: 0.047, bins: [{ low: 0.7, high: 0.8, n: 1043, mean_p: 0.79, observed: 0.83 }] },
      { source: "dynamic_B2p", horizon: "t0", n: 2603, brier: 0.1432, brier_minus_base_rate: { value: -0.0264, low: -0.0344, high: -0.0193 }, ece: 0.052,
        bins: [{ low: 0.4, high: 0.5, n: 85, mean_p: 0.45, observed: 0.29 }, { low: 0.9, high: 1, n: 900, mean_p: 0.95, observed: 0.93 }] },
      { source: "dynamic_B2p", horizon: "90", n: 2029, brier: 0.0822, brier_minus_base_rate: { value: -0.0795, low: -0.094, high: -0.065 }, ece: 0.026, bins: [] },
    ],
  },
};

const ladder: LadderResponse = {
  data_version: "d", model_version: "m", metric_family: "revenue", predicate: "direction_v1", set: "development", notice: NOTICE,
  note: "Checked claims overstate how often claims in general come true.",
  tiers: {
    table: ok,
    rows: [
      { tier: 3, n_claims: 10436, fulfilled: { n: 6458, k: 5734, rate: 0.8879, interval: wilson(0.88, 0.8954) } },
      { tier: 1, n_claims: 408, fulfilled: { n: 194, k: 140, rate: 0.7216, interval: wilson(0.6547, 0.7799) } },
    ],
  },
  not_falsifiable: { table: ok, share: { n: 12714, k: 727, rate: 0.0572, interval: wilson(0.0533, 0.0614) }, definition: "Tier 0: nothing checkable." },
  selection: [
    { method: "naive", label: "Naive: the checked claims", value: 0.8699, low: 0.862, high: 0.8774, n: 7294, assumption: "selection is ignored", status: ok },
    { method: "ipw", label: "Inverse-probability weighted rate", value: null, low: null, high: null, n: null, assumption: null, status: off("M4-03 has not published its estimates yet") },
    { method: "bounds_worst_case", label: "Worst-case bounds", value: null, low: 0.545, high: 0.92, n: 11564, assumption: "none", status: ok },
  ],
  by_source: [{ verdict_source: "xbrl", n_scored: 6809, n_fulfilled: 5427, n_not_fulfilled: 1382, n_withdrawn: 0, fulfilled_rate: 0.797, interval: wilson(0.787, 0.807) }],
};

const explanation: ExplanationResponse = {
  data_version: "d", model_version: "m", claim_id: "fe492c7cf376a3d7a511#1", status: "available", reason: null, notice: NOTICE,
  explanation: {
    kind: "template", text: "Probability that the guidance is met: 92%, from the frozen B2p model's weekly estimate.",
    probability: { p_fulfilled: 0.92, interval: null, source: "dynamic", as_of: "2026-11-30" },
    threshold: { op: "=", value: 6, low: null, high: null, unit: "pct" }, drivers: [{ feature: "q", label: "a quarter reported above plan", sign: "raises" }],
    track_record: { company: { n: 97, k: 82, rate: 0.845, interval: wilson(0.76, 0.904) }, peer: { n: 5626, k: 4094, rate: 0.728, interval: wilson(0.716, 0.739) } },
    citations: [{ accession: "0001018840-26-000052", sent_id: "s", text: "Net sales growth around 6%", filing_url: "https://www.sec.gov/x" }],
    caveats: ["Rates count propositions."], notice: "n", versions: {},
  },
};

function renderAt(path: string, ...handlers: Parameters<typeof mockApi>) {
  const m = mockApi(...handlers, ...standard);
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
  return m;
}

describe("Calibration", () => {
  it("shows error by year against the baselines, interval coverage, and the probability scores", async () => {
    const { calls } = renderAt("/calibration", (u) => (u.pathname === "/api/v1/calibration" ? { body: calibration } : undefined));
    const table = await screen.findByRole("table", { name: "Mean absolute error by fold year" });
    const y2020 = within(table).getByRole("row", { name: /^2020/ });
    expect(y2020).toHaveTextContent("8.02");
    expect(y2020).toHaveTextContent("49.2%");
    expect(y2020).toHaveTextContent("far from 80%");
    expect(within(table).getByRole("row", { name: /All years/ })).not.toHaveTextContent("far from");
    expect(calls).toContain("/api/v1/calibration?metric=revenue&set=development");
    const probs = screen.getByRole("table", { name: "Probability scores" });
    expect(within(probs).getByRole("row", { name: /Filings-only model/ })).toHaveTextContent("-0.026 (-0.034 to -0.019)");
    expect(within(probs).getByRole("row", { name: /Base rate/ })).toHaveTextContent("reference");
    expect(screen.getByRole("img", { name: /Reliability diagram/ })).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Evaluated" }), "90");
    expect(within(screen.getByRole("table", { name: "Probability scores" })).getAllByRole("row")).toHaveLength(2);   // header + B2p
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Metric family" }), "capex");
    await waitFor(() => expect(calls).toContain("/api/v1/calibration?metric=capex&set=development"));
  });

  it("shows an unavailable table's reason and no number", async () => {
    renderAt("/calibration", (u) =>
      u.pathname === "/api/v1/calibration"
        ? { body: { ...calibration, numeric: { table: off("no serving bundle in this deployment (sample mode)"), rows: [] } } }
        : undefined,
    );
    expect(await screen.findByText(/Not available yet: no serving bundle/)).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "Mean absolute error by fold year" })).not.toBeInTheDocument();
  });
});

describe("Resolvability ladder", () => {
  it("shows fulfilment by tier, the share that cannot be falsified, and each estimate with its assumption or why it is missing", async () => {
    renderAt("/ladder", (u) => (u.pathname === "/api/v1/ladder" ? { body: ladder } : undefined));
    expect(await screen.findByText("Tier 3: a number and a period")).toBeInTheDocument();
    expect(screen.getByText("5734 of 6458 scored came true · 95% interval 88%–90%")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Tier 3: 89% (n = 6458); Tier 1: 72% (n = 194)" })).toBeInTheDocument();
    expect(screen.getByText(/of forward-looking revenue statements cannot be/)).toHaveTextContent("5.7%");
    const sel = screen.getByRole("table", { name: "Naive and selection-corrected fulfilment rates" });
    expect(within(sel).getByRole("row", { name: /Naive/ })).toHaveTextContent("87%95% interval 86%–88%7294selection is ignored");
    expect(within(sel).getByRole("row", { name: /Inverse-probability/ })).toHaveTextContent("not available yet: M4-03 has not published its estimates yet");
    expect(within(sel).getByRole("row", { name: /Worst-case/ })).toHaveTextContent("55% to 92%");
    expect(screen.getByRole("row", { name: /XBRL financial data/ })).toHaveTextContent("6809");
  });

  it("shows the tiers' reason when the deployment has no tables", async () => {
    renderAt("/ladder", (u) =>
      u.pathname === "/api/v1/ladder"
        ? { body: { ...ladder, tiers: { table: off("no serving bundle in this deployment"), rows: [] }, not_falsifiable: { ...ladder.not_falsifiable, table: off("x") }, by_source: [] } }
        : undefined,
    );
    expect(await screen.findByText(/Not available yet: no serving bundle in this deployment/)).toBeInTheDocument();
    expect(screen.queryByText(/cannot be proved wrong/)).not.toBeInTheDocument();
  });
});

describe("Explanation panel", () => {
  const openClaim = makeClaim({
    claim_id: "fe492c7cf376a3d7a511#1",
    verdict: { status: "indeterminate", reason: "not_yet_reported" },
    explanation: { status: "available", kind: "template", href: "/v1/claims/fe492c7cf376a3d7a511%231/explanation" },
  });
  const claimRoute = (u: URL) =>
    u.pathname === "/api/v1/claims/fe492c7cf376a3d7a511%231" ? { body: { data_version: "d", model_version: "m", notice: NOTICE, item: openClaim } } : undefined;

  it("explains an open claim's probability with its sources, and says the claim is open", async () => {
    renderAt("/claims/fe492c7cf376a3d7a511%231", claimRoute, (u) =>
      u.pathname === "/api/v1/claims/fe492c7cf376a3d7a511%231/explanation" ? { body: explanation } : undefined,
    );
    const panel = (await screen.findByRole("heading", { name: "Why this probability" })).closest("section")!;
    expect(await within(panel).findByText("Template explanation, written by code from the served values")).toBeInTheDocument();
    expect(panel).toHaveTextContent("from the frozen B2p model's weekly estimate");
    expect(panel).toHaveTextContent("82 of 97 came true (85%; 95% interval 76%–90%)");
    expect(panel).toHaveTextContent("▲ a quarter reported above plan");
    expect(within(panel).getByRole("link", { name: "filing 0001018840-26-000052" })).toHaveAttribute("href", "https://www.sec.gov/x");
    expect(panel).toHaveTextContent("does not change it. Not investment advice.");
    expect(screen.getByText("Open: the outcome is not reported yet.")).toBeInTheDocument();
    const tag = screen.getByText("open · not yet reported");
    expect(tag).toHaveClass("tag", "open");
    expect(screen.queryByText("indeterminate")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ask the model about this open claim" })).toHaveAttribute("href", "/live?claim=fe492c7cf376a3d7a511%231");
  });

  it("says why there is no explanation", async () => {
    renderAt("/claims/fe492c7cf376a3d7a511%231", claimRoute, (u) =>
      u.pathname.endsWith("/explanation") ? { body: { ...explanation, status: "unavailable", explanation: null, reason: "the probability is not shown for this claim" } } : undefined,
    );
    expect(await screen.findByText("No explanation: the probability is not shown for this claim.")).toBeInTheDocument();
  });

  it("is not requested for a claim without one", async () => {
    const { calls } = renderAt("/claims/003282994f52de5a4694%231");
    await screen.findByRole("heading", { name: "What was said" });
    expect(calls.some((c) => c.endsWith("/explanation"))).toBe(false);
  });
});

describe("Claim detail: how the verdict was checked", () => {
  it("shows the tier, the verdict's source, its evidence and the direction test", async () => {
    const c = makeClaim({
      verdict: {
        status: "not_fulfilled", reason: "below the range", source: "xbrl", resolved_at: "2016-04-26",
        evidence: [
          { kind: "xbrl_fact", accession: "0001628280-16-013124", sent_id: null, quote: null, url: null, filing_url: "https://www.sec.gov/f", retrieved_at: null, content_hash: null },
          { kind: "web_page", accession: null, sent_id: null, quote: "Revenue was $50.6 billion", url: "https://example.org/p", filing_url: null, retrieved_at: "2026-11-20", content_hash: "abc" },
        ],
        directional: { status: "fulfilled", reason: null, direction: "increase" },
      },
    });
    c.claim.resolvability_tier = 3;
    renderAt("/claims/x", (u) => (u.pathname.startsWith("/api/v1/claims/") ? { body: { data_version: "d", model_version: "m", notice: NOTICE, item: c } } : undefined));
    const sec = (await screen.findByRole("heading", { name: "How the verdict was checked" })).closest("section")!;
    expect(screen.getByText("tier 3: a number and a period")).toBeInTheDocument();
    expect(sec).toHaveTextContent("the first-reported XBRL financial data");
    expect(sec).toHaveTextContent("2016-04-26");
    expect(sec).toHaveTextContent("did it move as stated (increase)? fulfilled");
    expect(sec).toHaveTextContent("XBRL fact in 0001628280-16-013124");
    expect(sec).toHaveTextContent("Revenue was $50.6 billion");
    expect(sec).toHaveTextContent("retrieved 2026-11-20");
    expect(within(sec).getAllByRole("link", { name: "open" }).map((a) => a.getAttribute("href"))).toEqual(["https://www.sec.gov/f", "https://example.org/p"]);
  });

  it("is left out for a claim the API gives no verdict source for", async () => {
    renderAt("/claims/003282994f52de5a4694%231");
    await screen.findByRole("heading", { name: "What was said" });
    expect(screen.queryByRole("heading", { name: "How the verdict was checked" })).not.toBeInTheDocument();
  });
});

describe("Navigation", () => {
  it("reaches all four sections from the header", async () => {
    renderAt("/ladder", (u) => (u.pathname === "/api/v1/ladder" ? { body: ladder } : undefined), (u) => (u.pathname === "/api/v1/calibration" ? { body: calibration } : undefined));
    const nav = screen.getByRole("navigation", { name: "Screens" });
    expect(within(nav).getAllByRole("link").map((a) => a.textContent)).toEqual(["Companies", "Live claim", "Calibration", "Ladder"]);
    await userEvent.click(within(nav).getByRole("link", { name: "Calibration" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Calibration" })).toBeInTheDocument();
  });
});
