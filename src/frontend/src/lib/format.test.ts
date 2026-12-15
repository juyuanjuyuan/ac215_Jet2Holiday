import { describe, expect, it } from "vitest";
import { guidance, interval, money, pct, verdictClass, verdictLabel } from "./format";

describe("format", () => {
  it("formats rates and Wilson intervals", () => {
    expect(pct(0.8823)).toBe("88%");
    expect(pct(null)).toBe("n/a");
    expect(interval({ low: 0.66, high: 0.97, level: 0.95, method: "wilson" })).toBe("95% interval 66%–97%");
    expect(interval(null)).toBe("no interval");
  });

  it("formats amounts in their unit", () => {
    expect(money(50.56e9, "usd")).toBe("$50.56 billion");
    expect(money(325e6, "usd")).toBe("$325.0 million");
    expect(money(39.25, "pct")).toBe("39.3%");
    expect(money(null, "usd")).toBe("not available");
  });

  it("states guidance as a range or a bound", () => {
    expect(guidance({ op: "range", value: null, low: 50e9, high: 53e9, unit: "usd" })).toBe("$50.00 billion to $53.00 billion");
    expect(guidance({ op: ">=", value: 10, low: null, high: null, unit: "pct" })).toBe("at least 10.0%");
    expect(guidance({ op: null, value: null, low: null, high: null, unit: null })).toBe("not stated");
  });

  it("labels an open claim as open, and keeps indeterminate for a claim that cannot be decided", () => {
    const open = { status: "indeterminate" as const, reason: "not_yet_reported" };
    expect(verdictLabel(open)).toBe("open · not yet reported");
    expect(verdictClass(open)).toBe("open");
    expect(verdictLabel({ status: "not_resolved" })).toBe("open · not yet reported");
    for (const reason of ["fact_missing", "company_stopped_reporting", null]) {
      expect(verdictLabel({ status: "indeterminate", reason })).toBe("indeterminate");
      expect(verdictClass({ status: "indeterminate", reason })).toBe("indeterminate");
    }
    expect(verdictLabel({ status: "not_fulfilled", reason: "not_yet_reported" })).toBe("not fulfilled");
    expect(verdictClass({ status: "fulfilled", reason: null })).toBe("fulfilled");
  });
});
