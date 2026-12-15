import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { claimList, companies, makeClaim, mockApi, NOTICE, standard, version } from "./test/fixtures";

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

describe("Company ledger", () => {
  it("opens AAPL from /companies and shows the track record next to the peer base rate, with n and interval", async () => {
    mockApi(...standard);
    renderAt("/companies");
    const revenue = await screen.findByRole("article", { name: "Revenue, quarter" });
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("AAPL – Apple Inc");
    expect(revenue).toHaveTextContent("88%");                // 15 of 17
    expect(revenue).toHaveTextContent("n = 17");
    expect(revenue).toHaveTextContent("87%");                // peers: 780 of 900
    const details = within(revenue).getByRole("table");      // in the closed "Details" toggle
    expect(within(details).getByRole("row", { name: /Fulfilled/ })).toHaveTextContent("15 of 17780 of 900");
    expect(within(details).getByRole("row", { name: /95% interval/ })).toHaveTextContent("66%–97%");
    expect(within(details).getByRole("row", { name: /Companies/ })).toHaveTextContent("140");
    expect(within(revenue).getByRole("img")).toHaveAccessibleName("This company: 88% (n = 17); Peers: 87% (n = 900)");
    const gm = screen.getByRole("article", { name: "Gross margin, quarter" });
    expect(within(gm).getByRole("img", { name: /^Fewer than 5 of this company's claims in this group are scored/ })).toHaveTextContent("!");
    expect(gm).toHaveTextContent("none scored");
    const counts = screen.getByRole("list", { name: "Claim counts" });
    expect(counts).toHaveTextContent("35claims");                  // 30 + 5 over the two rows
    expect(counts).toHaveTextContent("20scored");
    expect(counts).not.toHaveTextContent(/fulfilled/);             // no company-wide outcome totals (AGENTS.md section 5)
  });

  it("narrows the company list with the search box", async () => {
    mockApi(...standard);
    renderAt("/companies/0000320193");
    const select = await screen.findByRole("combobox", { name: "Company" });
    expect(within(select).getAllByRole("option")).toHaveLength(2);
    await userEvent.type(screen.getByRole("searchbox", { name: "Search" }), "micro");
    const names = within(select).getAllByRole("option").map((o) => o.textContent);
    expect(names).toEqual(["AAPL – Apple Inc (296 claims)", "MSFT – Microsoft Corp (40 claims)"]);   // the open company stays
    await userEvent.clear(screen.getByRole("searchbox", { name: "Search" }));
    await userEvent.type(screen.getByRole("searchbox", { name: "Search" }), "zzz");
    expect(within(select).getAllByRole("option")).toHaveLength(1);
  });

  it("never shows a single company score", async () => {
    mockApi(...standard);
    renderAt("/companies/0000320193");
    await screen.findByRole("article", { name: "Revenue, quarter" });
    expect(document.body.textContent?.toLowerCase()).not.toMatch(/trust score|company score:|overall score/);
  });

  it("lists claims coloured by verdict, each linking to its detail page", async () => {
    mockApi(...standard);
    renderAt("/companies/0000320193");
    const link = await screen.findByRole("link", { name: /Revenue FY2016Q2: not fulfilled/ });
    expect(link).toHaveClass("chip", "not_fulfilled");
    expect(link).toHaveAttribute("href", "/claims/003282994f52de5a4694%231");
  });

  it("labels an open claim's chip as open and keeps indeterminate for a claim that cannot be decided", async () => {
    const open = makeClaim({ claim_id: "aaaa#1", verdict: { status: "indeterminate", reason: "not_yet_reported" } });
    open.claim.target_period = "FY2027";
    const undecidable = makeClaim({ claim_id: "bbbb#1", verdict: { status: "indeterminate", reason: "fact_missing" } });
    undecidable.claim.target_period = "FY2019";
    mockApi((u) => (u.pathname.endsWith("/claims") ? { body: claimList([open, undecidable]) } : undefined), ...standard);
    renderAt("/companies/0000320193");
    const openChip = await screen.findByRole("link", { name: /Revenue FY2027: open · not yet reported/ });
    expect(openChip).toHaveClass("chip", "open");
    const missing = screen.getByRole("link", { name: /Revenue FY2019: indeterminate/ });
    expect(missing).toHaveClass("chip", "indeterminate");
  });

  it("asks the API again with the metric filter", async () => {
    const { calls } = mockApi(...standard);
    renderAt("/companies/0000320193");
    await screen.findByRole("link", { name: /FY2016Q2/ });
    await userEvent.selectOptions(screen.getByLabelText("Metric family"), "revenue");
    await waitFor(() => expect(calls.some((c) => c.includes("/claims?") && c.includes("metric=revenue") && c.includes("scored=true"))).toBe(true));
  });

  it("shows an empty state when the filter leaves no claims", async () => {
    mockApi(
      (u) => (u.pathname.endsWith("/claims") ? { body: { ...(standard[3](u)!.body as object), items: [], n: 0, total: 0, note: null } } : undefined),
      ...standard,
    );
    renderAt("/companies/0000320193");
    expect(await screen.findByText("No claims for this company and filter.")).toBeInTheDocument();
  });

  it("shows an error with the request id and retries", async () => {
    let failing = true;
    mockApi(
      (u) =>
        u.pathname.endsWith("/ledger") && failing
          ? { status: 500, body: { error: { status: 500, code: "internal_error", message: "boom", request_id: "req-123" }, data_version: "d", model_version: "m" } }
          : undefined,
      ...standard,
    );
    renderAt("/companies/0000320193");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Could not load the track record: boom");
    expect(alert).toHaveTextContent("Request id: req-123");
    failing = false;
    await userEvent.click(within(alert).getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("article", { name: "Revenue, quarter" })).toBeInTheDocument();
  });

  it("says the API is not reachable when the proxy answers 502 without JSON", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("<html>Bad Gateway</html>", { status: 502 })));
    renderAt("/");
    expect(await screen.findByRole("alert")).toHaveTextContent("The API is not reachable.");
  });
});

describe("Claim detail", () => {
  it("shows the source sentence, filing link, claim, verdict, and the actual apart from the model estimate", async () => {
    mockApi(...standard);
    renderAt("/claims/003282994f52de5a4694%231");
    expect(await screen.findByText("We expect revenue to be between $50 billion and $53 billion.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open the filing on sec.gov" })).toHaveAttribute("href", "https://www.sec.gov/Archives/x.htm");
    expect(screen.getByText("not fulfilled")).toHaveClass("tag", "not_fulfilled");
    expect(screen.getByText(/below the low end/)).toBeInTheDocument();
    expect(screen.getByText("$50.00 billion to $53.00 billion")).toBeInTheDocument();
    expect(screen.getByText("$50.56 billion")).toBeInTheDocument();          // reported
    expect(screen.getByText("$51.20 billion")).toBeInTheDocument();          // model median
    expect(screen.getByText("$49.00 billion to $54.00 billion")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /AAPL ledger/ })).toHaveAttribute("href", "/companies/0000320193");
    expect(screen.getByRole("img", { name: /^Guidance/ })).toHaveAccessibleName(
      "Guidance $50.00 billion to $53.00 billion; reported $50.56 billion; model $49.00 billion to $54.00 billion",
    );
  });

  it("says why the model estimate is withheld for a held-out claim", async () => {
    const held = makeClaim();
    held.prediction.model = { ...held.prediction.model, status: "withheld", value: null, low: null, high: null, reason: "held-out test claim with a verdict" };
    mockApi((u) => (u.pathname.startsWith("/api/v1/claims/") ? { body: { data_version: "d", model_version: "m", notice: NOTICE, item: held } } : undefined), ...standard);
    renderAt("/claims/003282994f52de5a4694%231");
    expect(await screen.findByText("Withheld: held-out test claim with a verdict")).toBeInTheDocument();
  });

  it("shows the family base rate with n and interval for a live claim", async () => {
    const live = makeClaim({
      verdict: { status: "not_resolved", reason: null },
      family_probability: {
        status: "available", display: "reported_only", family: "revenue", p_fulfilled: null, as_of: "2026-11-01", model_version: "f",
        base_rate: { p_fulfilled: 0.86, n: 1200, interval: { low: 0.84, high: 0.88, level: 0.95, method: "wilson" } }, reason: null,
      },
    });
    mockApi((u) => (u.pathname.startsWith("/api/v1/claims/") ? { body: { data_version: "d", model_version: "m", notice: NOTICE, item: live } } : undefined), ...standard);
    renderAt("/claims/x");
    expect(await screen.findByText("Probability the guidance is met")).toBeInTheDocument();
    expect(screen.getByText(/Base rate 86%, n = 1200, 95% interval 84%–88%/)).toBeInTheDocument();
  });

  it("shows the API's 404 message for an unknown claim", async () => {
    mockApi(...standard);
    renderAt("/claims/nope");
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load this claim: no route /api/v1/claims/nope");
  });
});

describe("Outcome chart", () => {
  const withVerdict = (status: "fulfilled" | "not_fulfilled" | "not_scored" | "withdrawn") => {
    const it = makeClaim({ verdict: { status, reason: null } });
    mockApi((u) => (u.pathname.startsWith("/api/v1/claims/") ? { body: { data_version: "d", model_version: "m", notice: NOTICE, item: it } } : undefined), ...standard);
    renderAt("/claims/x");
  };

  it.each([
    ["fulfilled", "met"],
    ["not_fulfilled", "missed"],
    ["not_scored", "neutral"],
    ["withdrawn", "neutral"],
  ] as const)("colours the reported figure of a %s claim as %s", async (status, tone) => {
    withVerdict(status);
    await screen.findByRole("img", { name: /^Guidance/ });
    expect(document.querySelector("g.actual")).toHaveClass(tone);
  });
});

describe("Layout", () => {
  it("labels sample data from the data version's profile, not from the notice's wording", async () => {
    mockApi((u) => (u.pathname === "/api/v1/version" ? { body: { ...version, data_version: "DATA_VERSION container=api profile=sample reads=x" } } : undefined), ...standard);
    renderAt("/companies/0000320193");
    expect(await screen.findByText("Sample data")).toHaveClass("scope-pill");
  });

  it("shows no sample label for the published label store", async () => {
    mockApi((u) => (u.pathname === "/api/v1/version" ? { body: { ...version, data_version: "DATA_VERSION container=api profile=label_store" } } : undefined), ...standard);
    renderAt("/companies/0000320193");
    await screen.findByTestId("versions");
    await screen.findByText(/profile=label_store/);
    expect(screen.queryByText("Sample data")).not.toBeInTheDocument();
  });

  it("shows the disclaimer, the API's notice and the versions in the footer", async () => {
    mockApi(...standard);
    renderAt("/companies/0000320193");
    expect(await screen.findByTestId("versions")).toHaveTextContent(`code ${version.code_commit}`);
    expect(screen.getByText(companies.notice)).toBeInTheDocument();
    expect(screen.getByTestId("attribution")).toHaveTextContent("Built with PriorLabs-TabPFN");   // Prior Labs License 1.1 section 10
  });

  it("has a 404 page", async () => {
    mockApi(...standard);
    renderAt("/no/such/page");
    expect(screen.getByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    expect(screen.getByText(/Not investment advice/)).toBeInTheDocument();
  });
});

describe("Home", () => {
  it("shows the ledger's size, finds a company and links every screen", async () => {
    mockApi(...standard);
    renderAt("/");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Did companies deliver on their guidance?");
    expect(await screen.findByRole("list", { name: "The ledger" })).toHaveTextContent(/[\d,]+companies[\d,]+claims/);
    const cards = screen.getByRole("navigation", { name: "Explore" });
    await userEvent.type(screen.getByRole("searchbox", { name: "Find a company" }), "aap");
    const match = await screen.findByRole("link", { name: /^AAPL/ });
    expect(match).toHaveAttribute("href", "/companies/0000320193");
    for (const [name, href] of [["Companies", "/companies"], ["Live claim", "/live"], ["Calibration", "/calibration"], ["Ladder", "/ladder"]]) {
      expect(within(cards).getByRole("link", { name: new RegExp(`^${name}`) })).toHaveAttribute("href", href);
    }
  });
});
