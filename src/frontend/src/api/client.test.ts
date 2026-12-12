import { afterEach, describe, expect, it, vi } from "vitest";
import { getJson } from "./client";

afterEach(() => vi.unstubAllGlobals());

describe("getJson", () => {
  it("rejects with the AbortError when the call is cancelled while the body arrives (never resolves to null)", async () => {
    const abort = Object.assign(new Error("The operation was aborted."), { name: "AbortError" });
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, status: 200, json: () => Promise.reject(abort) })));
    await expect(getJson("/v1/companies")).rejects.toMatchObject({ name: "AbortError" });
  });

  it("still turns a non-JSON error page into the API's error", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: false, status: 502, json: () => Promise.reject(new SyntaxError("not JSON")) })));
    await expect(getJson("/v1/companies")).rejects.toMatchObject({ name: "ApiError", message: "The API is not reachable.", status: 502 });
  });
});
