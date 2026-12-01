import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { App } from "../App";
import type { Claim } from "../api/types";
import { makeClaim, mockApi, NOTICE, predictResponse, standard } from "../test/fixtures";

const open: Claim = makeClaim({
  claim_id: "5ec5dd2ac2e27a0309f1#1",
  ticker: "AMZN",
  cik: "0001018724",
  verdict: { status: "not_resolved", reason: null },
  source: { ...makeClaim().source, t0_date: "2026-07-30" },
  claim: { ...makeClaim().claim, target_period: "FY2026Q3", guidance: { op: "between", value: null, low: 197e9, high: 202e9, unit: "usd" } },
});

const search = (items: Claim[]) => ({
  body: { data_version: "d", model_version: "m", total: items.length, limit: 50, offset: 0, n: items.length, items, note: null, notice: NOTICE },
});

function renderLive(...extra: Parameters<typeof mockApi>) {
  const m = mockApi(...extra, ...standard);
  render(
    <MemoryRouter initialEntries={["/live"]}>
      <App />
    </MemoryRouter>,
  );
  return m;
}

const isSearch = (u: URL) => u.pathname === "/api/v1/claims" && u.searchParams.get("state") === "open";
const isPredict = (u: URL, init?: RequestInit) => u.pathname === "/api/v1/predict" && init?.method === "POST";

describe("Live claim", () => {
  it("answers an open claim with the probability, its interval, n and what it is based on", async () => {
    const { bodies } = renderLive(
      (u) => (isSearch(u) ? search([open]) : undefined),
      (u, init) => (isPredict(u, init) ? { body: predictResponse() } : undefined),
    );
    expect(screen.getByRole("heading", { level: 1, name: "Live claim" })).toBeInTheDocument();
    const pick = await screen.findByRole("button", { name: /AMZN · Revenue FY2026Q3/ });
    expect(pick).toHaveTextContent("guided $197.00 billion to $202.00 billion · made 2026-07-30");
    await userEvent.click(pick);
    const answer = await screen.findByRole("article");
    expect(within(answer).getByText("99%")).toBeInTheDocument();
    expect(answer).toHaveTextContent("chance the guidance is met");
    expect(answer).toHaveTextContent("95% interval 96%–100% · n = 168");
    expect(answer).toHaveTextContent("This is the base rate: of 168 revenue claims checked before 2026-07-30");
    expect(answer).toHaveTextContent("Not available: no M3-04 predictions in this deployment");
    expect(within(answer).getByRole("link", { name: /Open this claim/ })).toHaveAttribute("href", "/claims/5ec5dd2ac2e27a0309f1%231");
    expect(bodies).toEqual([{ claim_id: "5ec5dd2ac2e27a0309f1#1" }]);
    expect(pick).toHaveAttribute("aria-pressed", "true");
  });

  it("searches open claims from two characters on", async () => {
    const { calls } = renderLive((u) => (isSearch(u) ? search([open]) : undefined));
    await screen.findByRole("button", { name: /AMZN/ });
    await userEvent.type(screen.getByRole("searchbox", { name: "Search open claims" }), "am");
    await waitFor(() => expect(calls.some((c) => c.includes("state=open") && c.includes("q=am"))).toBe(true));
  });

  it("says so when there are no open claims", async () => {
    renderLive((u) => (isSearch(u) ? search([]) : undefined));
    expect(await screen.findByText("There are no open claims in this deployment.")).toBeInTheDocument();
  });

  it("sends a typed claim in the contract's units and shows the model's interval against the guidance", async () => {
    const outcome = { ...predictResponse().prediction!.outcome, status: "available" as const, value: 200e9, low: 196e9, high: 204e9, level: 0.8, unit: "usd" as const, reason: null };
    const { bodies } = renderLive((u, init) =>
      isPredict(u, init)
        ? { body: predictResponse({ claim_id: "input:abc", input: JSON.parse(String(init!.body)), prediction: { ...predictResponse().prediction!, outcome } }) }
        : undefined,
    );
    await userEvent.click(screen.getByRole("button", { name: "Type a claim" }));
    const company = await screen.findByRole("combobox", { name: "Company" });
    await userEvent.selectOptions(company, "0000320193");
    await userEvent.type(screen.getByRole("textbox", { name: "Target period" }), "fy2026q4");
    await userEvent.type(screen.getByRole("textbox", { name: "Low ($ billion)" }), "120");
    await userEvent.type(screen.getByRole("textbox", { name: "High ($ billion)" }), "125.5");
    await userEvent.click(screen.getByRole("button", { name: "Ask the model" }));
    await screen.findByText("chance the guidance is met");
    expect(bodies).toEqual([
      { cik: "0000320193", metric_family: "revenue", target_period: "FY2026Q4", comparison: "level",
        guidance: { op: "between", unit: "usd", low: 120e9, high: 125.5e9 } },
    ]);
    expect(screen.getByRole("img", { name: /^Guidance/ })).toHaveAccessibleName(/model \$196\.00 billion to \$204\.00 billion/);
    expect(screen.queryByRole("link", { name: /Open this claim/ })).not.toBeInTheDocument();   // a typed claim has no page
  });

  it("sends growth guidance in percent", async () => {
    const { bodies } = renderLive((u, init) => (isPredict(u, init) ? { body: predictResponse() } : undefined));
    await userEvent.click(screen.getByRole("button", { name: "Type a claim" }));
    await screen.findByRole("combobox", { name: "Company" });
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Guidance is" }), "yoy_pct");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Kind" }), ">=");
    await userEvent.type(screen.getByRole("textbox", { name: "Target period" }), "FY2026");
    await userEvent.type(screen.getByRole("textbox", { name: "Value (% growth)" }), "8");
    await userEvent.click(screen.getByRole("button", { name: "Ask the model" }));
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]).toMatchObject({ comparison: "yoy_pct", target_period: "FY2026", guidance: { op: ">=", value: 8, unit: "pct" } });
  });

  it("checks the form before asking", async () => {
    const { bodies } = renderLive();
    await userEvent.click(screen.getByRole("button", { name: "Type a claim" }));
    await screen.findByRole("combobox", { name: "Company" });
    await userEvent.type(screen.getByRole("textbox", { name: "Target period" }), "2026");
    await userEvent.click(screen.getByRole("button", { name: "Ask the model" }));
    expect(screen.getByRole("alert")).toHaveTextContent("FY and a year");
    await userEvent.clear(screen.getByRole("textbox", { name: "Target period" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Target period" }), "FY2026");
    await userEvent.type(screen.getByRole("textbox", { name: "Low ($ billion)" }), "5");
    await userEvent.type(screen.getByRole("textbox", { name: "High ($ billion)" }), "4");
    await userEvent.click(screen.getByRole("button", { name: "Ask the model" }));
    expect(screen.getByRole("alert")).toHaveTextContent("low below high");
    expect(bodies).toEqual([]);
  });

  it.each([
    ["withheld", "Withheld", "held-out test claim with a verdict"],
    ["insufficient_support", "Not enough support for a probability", "fewer than 30 claims in this family"],
  ] as const)("shows a %s answer with its reason", async (status, title, reason) => {
    renderLive(
      (u) => (isSearch(u) ? search([open]) : undefined),
      (u, init) => (isPredict(u, init) ? { body: predictResponse({ status, prediction: null, reason }) } : undefined),
    );
    await userEvent.click(await screen.findByRole("button", { name: /AMZN/ }));
    expect(await screen.findByText(title)).toBeInTheDocument();
    expect(screen.getByText(reason)).toBeInTheDocument();
  });

  it("shows the API's error with its request id and asks again on retry", async () => {
    let fail = true;
    const { bodies } = renderLive(
      (u) => (isSearch(u) ? search([open]) : undefined),
      (u, init) =>
        isPredict(u, init)
          ? fail
            ? { status: 422, body: { error: { status: 422, code: "invalid_parameter", message: "unknown claim", request_id: "req-9" }, data_version: "d", model_version: "m" } }
            : { body: predictResponse() }
          : undefined,
    );
    await userEvent.click(await screen.findByRole("button", { name: /AMZN/ }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Could not load the model's answer: unknown claim");
    expect(alert).toHaveTextContent("Request id: req-9");
    fail = false;
    await userEvent.click(within(alert).getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("chance the guidance is met")).toBeInTheDocument();
    expect(bodies).toHaveLength(2);
  });

  it("opens with a linked claim answered, and the claim page of an open claim links to it", async () => {
    const { bodies } = mockApi(
      (u) => (isSearch(u) ? search([open]) : undefined),
      (u, init) => (isPredict(u, init) ? { body: predictResponse() } : undefined),
      (u) => (u.pathname === "/api/v1/claims/5ec5dd2ac2e27a0309f1%231" ? { body: { data_version: "d", model_version: "m", notice: NOTICE, item: open } } : undefined),
      ...standard,
    );
    render(
      <MemoryRouter initialEntries={["/claims/5ec5dd2ac2e27a0309f1%231"]}>
        <App />
      </MemoryRouter>,
    );
    await userEvent.click(await screen.findByRole("link", { name: "Ask the model about this open claim" }));
    expect(await screen.findByText("chance the guidance is met")).toBeInTheDocument();
    expect(bodies).toEqual([{ claim_id: "5ec5dd2ac2e27a0309f1#1" }]);
  });

  it("leads with the weekly model's probability when the API marks it shown, the base rate beside it", async () => {
    const dyn = { ...predictResponse().dynamic, status: "available" as const, display: "shown" as const, p_fulfilled: 0.92, model: "B2p", as_of: "2026-11-30", horizon: "90" as const };
    renderLive(
      (u) => (isSearch(u) ? search([open]) : undefined),
      (u, init) => (isPredict(u, init) ? { body: predictResponse({ dynamic: dyn }) } : undefined),
    );
    await userEvent.click(await screen.findByRole("button", { name: /AMZN/ }));
    const answer = await screen.findByRole("article");
    expect(within(answer).getByText("92%")).toBeInTheDocument();
    expect(answer).toHaveTextContent("model B2p, from filings public by 2026-11-30 (90 days before the expected release)");
    expect(answer).toHaveTextContent("For reference, the base rate: of 168 revenue claims checked before 2026-07-30, 99% came true");
    expect(answer).not.toHaveTextContent("latest weekly estimate");          // not listed twice
  });

  it("is reachable from the header", async () => {
    mockApi(...standard);
    render(
      <MemoryRouter initialEntries={["/companies/0000320193"]}>
        <App />
      </MemoryRouter>,
    );
    expect(screen.getByRole("link", { name: "Companies" })).toHaveClass("active");
    // tests/system/test_browser.py clicks the only link whose name ends in "ledger" (the claim page's back link): keep the header clear of it
    expect(screen.getAllByRole("link").filter((a) => /ledger$/.test(a.getAttribute("aria-label") ?? a.textContent ?? ""))).toHaveLength(0);
    await userEvent.click(screen.getByRole("link", { name: "Live claim" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Live claim" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Live claim" })).toHaveClass("active");
  });
});
