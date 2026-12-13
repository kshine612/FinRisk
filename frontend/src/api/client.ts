// Same-origin by default (dev proxy / nginx). Set VITE_API_URL at build time when the API lives on
// another origin (for example a separate Render service); the API must then allow that origin
// through CORS_ORIGINS.
const API_ORIGIN = ((import.meta.env.VITE_API_URL as string | undefined) ?? "").replace(/\/+$/, "");
const API_PREFIX = `${API_ORIGIN}/api/v1`;
const TOKEN_KEY = "finrisk.token";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

let token: string | null = null;
let onUnauthorized: (() => void) | null = null;

function readStoredToken(): string | null {
  try {
    return sessionStorage.getItem(TOKEN_KEY);
  } catch {
    return null; // storage can be blocked; the session then lasts until the page reloads
  }
}

export function getToken(): string | null {
  token ??= readStoredToken();
  return token;
}

export function setToken(value: string | null): void {
  token = value;
  try {
    if (value) sessionStorage.setItem(TOKEN_KEY, value);
    else sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage unavailable */
  }
}

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorized = handler;
}

type Scalar = string | number | boolean | undefined | null;
type Query = Record<string, Scalar | Scalar[]>;

export interface RequestOptions {
  method?: "GET" | "POST" | "DELETE";
  query?: Query;
  json?: unknown;
  form?: Record<string, string>;
  /** Do not treat a 401 as an expired session (used by the login call itself). */
  skipAuthRedirect?: boolean;
}

export function buildUrl(path: string, query?: Query): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (Array.isArray(value)) value.forEach((item) => params.append(key, String(item)));
    else if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const qs = params.toString();
  return `${API_PREFIX}${path}${qs ? `?${qs}` : ""}`;
}

async function toApiError(response: Response): Promise<ApiError> {
  try {
    const body = (await response.json()) as {
      error?: { code?: string; message?: string; details?: unknown };
    };
    if (body.error) {
      return new ApiError(
        response.status,
        body.error.code ?? "error",
        body.error.message ?? response.statusText,
        body.error.details,
      );
    }
  } catch {
    /* not JSON */
  }
  return new ApiError(response.status, "http_error", response.statusText || "Request failed");
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  const current = getToken();
  if (current) headers.Authorization = `Bearer ${current}`;

  let body: BodyInit | undefined;
  if (options.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.json);
  } else if (options.form) {
    body = new URLSearchParams(options.form);
  }

  let response: Response;
  try {
    response = await fetch(buildUrl(path, options.query), {
      method: options.method ?? "GET",
      headers,
      body,
    });
  } catch {
    throw new ApiError(0, "network_error", "Cannot reach the server. Check your connection.");
  }

  if (!response.ok) {
    if (response.status === 401 && !options.skipAuthRedirect && current) onUnauthorized?.();
    throw await toApiError(response);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
