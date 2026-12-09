import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiError, mockApi } from "../test/utils";
import { ApiError, buildUrl, request, setToken, setUnauthorizedHandler } from "./client";

beforeEach(() => {
  setToken(null);
  setUnauthorizedHandler(null);
});

describe("buildUrl", () => {
  it("prefixes the API path and drops empty query values", () => {
    expect(buildUrl("/assets")).toBe("/api/v1/assets");
    expect(buildUrl("/x", { a: 1, b: "", c: undefined, d: null, e: false })).toBe("/api/v1/x?a=1&e=false");
  });
});

describe("request", () => {
  it("sends the bearer token and parses JSON", async () => {
    setToken("abc");
    const { calls } = mockApi(() => ({ body: { ok: true } }));
    await expect(request("/ping")).resolves.toEqual({ ok: true });
    expect((calls[0]?.init.headers as Record<string, string>).Authorization).toBe("Bearer abc");
  });

  it("turns the error envelope into an ApiError", async () => {
    mockApi(() => apiError(422, "insufficient_data", "Not enough", { available: 10, required: 250 }));
    const error = await request("/x").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 422, code: "insufficient_data", details: { required: 250 } });
  });

  it("reports an unreachable server distinctly", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("down")));
    await expect(request("/x")).rejects.toMatchObject({ code: "network_error", status: 0 });
  });

  it("tells the app when a signed-in session is rejected", async () => {
    setToken("expired");
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    mockApi(() => apiError(401, "not_authenticated", "Could not validate credentials"));
    await expect(request("/portfolios")).rejects.toBeInstanceOf(ApiError);
    expect(handler).toHaveBeenCalledTimes(1);
  });

  it("does not treat a failed login as an expired session", async () => {
    setToken("old");
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    mockApi(() => apiError(401, "invalid_credentials", "Incorrect email or password"));
    await expect(request("/auth/login", { method: "POST", skipAuthRedirect: true })).rejects.toBeDefined();
    expect(handler).not.toHaveBeenCalled();
  });

  it("sends form bodies url-encoded and handles 204", async () => {
    const { calls } = mockApi(() => ({ status: 204 }));
    await expect(request("/x", { method: "POST", form: { username: "a@b.c", password: "p w" } })).resolves.toBeUndefined();
    expect(String(calls[0]?.init.body)).toBe("username=a%40b.c&password=p+w");
  });
});
