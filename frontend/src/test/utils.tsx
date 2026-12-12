import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";

import { setToken } from "../api/client";
import { AuthProvider } from "../auth/AuthContext";

type Handler = (url: URL, init: RequestInit) => { status?: number; body?: unknown } | undefined;

/** Replaces fetch. Handlers are tried in order; the first to return a value answers. */
export function mockApi(...handlers: Handler[]) {
  const calls: Array<{ url: URL; init: RequestInit }> = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const url = new URL(String(input), "http://localhost");
    calls.push({ url, init });
    for (const handler of handlers) {
      const result = handler(url, init);
      if (result) {
        const status = result.status ?? 200;
        return new Response(status === 204 ? null : JSON.stringify(result.body ?? {}), {
          status,
          headers: { "Content-Type": "application/json" },
        });
      }
    }
    return new Response(JSON.stringify({ error: { code: "not_found", message: "unmocked" } }), { status: 404 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, fetchMock };
}

export const apiError = (status: number, code: string, message: string, details: unknown = null) => ({
  status,
  body: { error: { code, message, details } },
});

export function renderApp(ui: ReactElement, { route = "/", signedIn = true } = {}) {
  setToken(signedIn ? "test-token" : null);
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[route]}>
        <AuthProvider>{ui}</AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

export const USER = { id: "u1", email: "kj@example.com", is_active: true, is_admin: false, created_at: "2026-01-01T00:00:00Z" };
