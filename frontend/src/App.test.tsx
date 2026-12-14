import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { App } from "./App";
import { USER, mockApi, renderApp } from "./test/utils";

const session = (url: URL) =>
  url.pathname.endsWith("/auth/login")
    ? { body: { access_token: "tok", token_type: "bearer" } }
    : url.pathname.endsWith("/auth/me")
      ? { body: USER }
      : undefined;
const empty = (url: URL) =>
  url.pathname.endsWith("/portfolios") || url.pathname.endsWith("/assets") ? { body: [] } : undefined;

describe("landing page and access", () => {
  it("shows what FinRisk is and every feature to visitors, with login and sign-up", () => {
    mockApi();
    renderApp(<App />, { route: "/", signedIn: false });
    expect(screen.getByRole("heading", { name: /Understand the risk before you invest/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Log in" })).toHaveAttribute("href", "/login");
    expect(screen.getByRole("link", { name: "Sign up" })).toHaveAttribute("href", "/login?mode=signup");
    for (const name of ["Test an idea", "Plan my investment", "Backtesting", "Optimization", "Outlook score"]) {
      expect(screen.getByRole("link", { name: new RegExp(name) })).toBeInTheDocument();
    }
  });

  it("sends a visitor who clicks a feature to the login page, then on to that feature", async () => {
    mockApi(session, empty);
    renderApp(<App />, { route: "/", signedIn: false });
    await userEvent.click(screen.getByRole("link", { name: /Test an idea/ }));
    expect(screen.getByRole("button", { name: "Sign in" })).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText("Email"), "kj@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Test my idea" })).toBeInTheDocument();
  });

  it("opens the sign-up form from the sign-up link", () => {
    mockApi();
    renderApp(<App />, { route: "/login?mode=signup", signedIn: false });
    expect(screen.getByRole("button", { name: "Create account" })).toBeInTheDocument();
  });

  it("does not let anonymous visitors into a feature page directly", () => {
    mockApi();
    renderApp(<App />, { route: "/portfolios", signedIn: false });
    expect(screen.getByRole("button", { name: "Sign in" })).toBeInTheDocument();
  });

  it("opens the dashboard from the brand, which is not a separate menu item", async () => {
    mockApi(session, empty);
    renderApp(<App />, { route: "/", signedIn: true });
    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Dashboard" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "FinRisk dashboard" })).toHaveAttribute("href", "/dashboard");
  });
});

describe("signing out", () => {
  it("returns to the landing page", async () => {
    mockApi(session, empty);
    renderApp(<App />, { route: "/dashboard", signedIn: true });
    await userEvent.click(await screen.findByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("heading", { name: /Understand the risk before you invest/ })).toBeInTheDocument();
  });
});

describe("same sections for visitors and members", () => {
  const FEATURES = ["Test an idea", "Plan my investment", "Market data", "Outlook score", "Forecast and patterns", "Risk metrics", "Portfolio tracking", "Optimization", "Stress tests and simulation", "Backtesting"];

  it("shows every feature, About and Contact on the landing page", () => {
    mockApi();
    renderApp(<App />, { route: "/", signedIn: false });
    for (const name of FEATURES) expect(screen.getByRole("heading", { name })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "About FinRisk" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Contact" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Report an issue/ })).toHaveAttribute("href", expect.stringContaining("github.com"));
  });

  it("shows the same features, About and Contact on the dashboard, with the features open", async () => {
    mockApi(session, empty);
    renderApp(<App />, { route: "/dashboard", signedIn: true });
    await screen.findByRole("heading", { name: "Dashboard" });
    for (const name of FEATURES) expect(screen.getByRole("heading", { name })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "About FinRisk" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Contact" })).toBeInTheDocument();
    expect(screen.queryByText("Sign in to open")).not.toBeInTheDocument();
  });
});
