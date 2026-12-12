import type {
  ApiErrorBody, Calibration, ClaimDetail, ClaimList, ClaimSearch, CompanyList, ExplanationResponse, Ledger, LadderResponse, PredictClaimInput,
  PredictResponse, Version,
} from "./types";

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

export async function getJson<T>(path: string, signal?: AbortSignal, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(API_BASE + path, { ...init, signal, headers: { Accept: "application/json", ...(init?.headers ?? {}) } });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError("The API is not reachable.", 0, null);
  }
  let body: unknown = null;
  try {
    body = await response.json();
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e; // cancelled while the body was arriving: not an empty answer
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
  /** Open claims across companies (contract 1.4.0); `q` matches ticker, company name or metric text (2 characters or more). */
  openClaims: (q: string, signal?: AbortSignal) => {
    const p = new URLSearchParams({ state: "open", limit: "50" });
    if (q.trim().length >= 2) p.set("q", q.trim());
    return getJson<ClaimSearch>(`/v1/claims?${p.toString()}`, signal);
  },
  calibration: (metric: string, signal?: AbortSignal) => getJson<Calibration>(`/v1/calibration?metric=${enc(metric)}&set=development`, signal),
  ladder: (metric: string, signal?: AbortSignal) => getJson<LadderResponse>(`/v1/ladder?metric=${enc(metric)}`, signal),
  explanation: (id: string, signal?: AbortSignal) => getJson<ExplanationResponse>(`/v1/claims/${enc(id)}/explanation`, signal),
  /** POST /v1/predict with a served claim's id or a typed claim (contract 1.4.0). */
  predict: (body: { claim_id: string } | PredictClaimInput, signal?: AbortSignal) =>
    getJson<PredictResponse>("/v1/predict", signal, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
};
