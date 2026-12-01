import type { ApiErrorBody, ClaimDetail, ClaimList, CompanyList, Ledger, Version } from "./types";

// The page calls the API on its own origin: nginx (nginx.conf.template) and the Vite dev server proxy /api to the API, so no CORS is
// needed. VITE_API_BASE overrides it at build time (for example a full Cloud Run URL).
export const API_BASE: string = import.meta.env.VITE_API_BASE ?? "/api";

export class ApiError extends Error {
  readonly status: number;
  readonly requestId: string | null;

  constructor(message: string, status: number, requestId: string | null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.requestId = requestId;
  }
}

export async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(API_BASE + path, { headers: { Accept: "application/json" }, signal });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError("The API is not reachable.", 0, null);
  }
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    // a proxy error page (502 from nginx when the API is down) is not JSON
  }
  if (!response.ok) {
    const err = (body as ApiErrorBody | null)?.error;
    const message = err?.message ?? (response.status >= 500 ? "The API is not reachable." : `HTTP ${response.status}`);
    throw new ApiError(message, response.status, err?.request_id ?? null);
  }
  return body as T;
}

const enc = encodeURIComponent;

export interface ClaimFilters {
  metric?: string;
  horizon?: string;
  scored?: boolean;
}

export const api = {
  version: (signal?: AbortSignal) => getJson<Version>("/v1/version", signal),
  companies: (signal?: AbortSignal) => getJson<CompanyList>("/v1/companies", signal),
  ledger: (cik: string, signal?: AbortSignal) => getJson<Ledger>(`/v1/companies/${enc(cik)}/ledger`, signal),
  claims: (cik: string, f: ClaimFilters, signal?: AbortSignal) => {
    const q = new URLSearchParams({ limit: "500" });
    if (f.metric) q.set("metric", f.metric);
    if (f.horizon) q.set("horizon", f.horizon);
    if (f.scored !== undefined) q.set("scored", String(f.scored));
    return getJson<ClaimList>(`/v1/companies/${enc(cik)}/claims?${q.toString()}`, signal);
  },
  // claim ids contain "#": percent-encoded in the path (openapi.yaml)
  claim: (id: string, signal?: AbortSignal) => getJson<ClaimDetail>(`/v1/claims/${enc(id)}`, signal),
};
