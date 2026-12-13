import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { RequireAuth } from "../components/RequireAuth";
import { USER, apiError, mockApi, renderApp } from "../test/utils";
import { LoginPage } from "./LoginPage";

function app() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<RequireAuth />}>
        <Route path="/portfolios" element={<h1>Your portfolios</h1>} />
        <Route path="/dashboard" element={<h1>Your portfolios</h1>} />
      </Route>
    </Routes>
  );
}

describe("authentication flow", () => {
  it("sends anonymous visitors to the login page", () => {
    mockApi();
    renderApp(app(), { route: "/portfolios", signedIn: false });
    expect(screen.getByRole("button", { name: "Sign in" })).toBeInTheDocument();
  });

  it("signs in and lands on the page that was asked for", async () => {
    const { calls } = mockApi(
      (url) => (url.pathname.endsWith("/auth/login") ? { body: { access_token: "tok", token_type: "bearer" } } : undefined),
      (url) => (url.pathname.endsWith("/auth/me") ? { body: USER } : undefined),
    );
    renderApp(app(), { route: "/portfolios", signedIn: false });
    await userEvent.type(screen.getByLabelText("Email"), "kj@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("heading", { name: "Your portfolios" })).toBeInTheDocument();
    const login = calls.find((c) => c.url.pathname.endsWith("/auth/login"));
    expect(String(login?.init.body)).toBe("username=kj%40example.com&password=correct-horse");
  });

  it("shows the server's message when the password is wrong", async () => {
    mockApi(() => apiError(401, "invalid_credentials", "Incorrect email or password"));
    renderApp(app(), { route: "/login", signedIn: false });
    await userEvent.type(screen.getByLabelText("Email"), "kj@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "wrong-password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect email or password");
  });

  it("registers a new account and then signs in", async () => {
    const { calls } = mockApi(
      (url) => (url.pathname.endsWith("/auth/register") ? { status: 201, body: USER } : undefined),
      (url) => (url.pathname.endsWith("/auth/login") ? { body: { access_token: "tok" } } : undefined),
      (url) => (url.pathname.endsWith("/auth/me") ? { body: USER } : undefined),
    );
    renderApp(app(), { route: "/login", signedIn: false });
    await userEvent.click(screen.getByRole("button", { name: "Create an account" }));
    await userEvent.type(screen.getByLabelText(/^Email/), "new@example.com");
    await userEvent.type(screen.getByLabelText(/^Password/), "long-enough-password");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    await waitFor(() => expect(screen.getByRole("heading", { name: "Your portfolios" })).toBeInTheDocument());
    expect(calls.map((c) => c.url.pathname.split("/").pop())).toEqual(["register", "login", "me"]);
  });

  it("drops an invalid stored session", async () => {
    mockApi(() => apiError(401, "not_authenticated", "Could not validate credentials"));
    renderApp(app(), { route: "/portfolios", signedIn: true });
    expect(await screen.findByRole("button", { name: "Sign in" })).toBeInTheDocument();
  });
});
