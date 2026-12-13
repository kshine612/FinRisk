import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { USER, apiError, mockApi, renderApp } from "../test/utils";
import { PlanInvestment } from "./PlanInvestment";

const me = (url: URL) => (url.pathname.endsWith("/auth/me") ? { body: USER } : undefined);

const projection = (median: number) => ({
  horizon_days: 756, paths: 2000, expected_return: 0.3, probability_of_loss: 0.12,
  expected_shortfall_5pct: 0.15, max_drawdown_median: 0.1,
  terminal_value: { p5: 90000, p25: 110000, p50: median, p75: 150000, p95: 190000 },
  bands: [
    { day: 0, p5: 100000, p25: 100000, p50: 100000, p75: 100000, p95: 100000 },
    { day: 756, p5: 90000, p25: 110000, p50: median, p75: 150000, p95: 190000 },
  ],
});

const allocation = (symbol: string, weight: number) => ({
  asset_id: symbol, symbol, name: `${symbol} Corp`, asset_class: "EQUITY", weight,
  amount: weight * 100000, price: 100, units: (weight * 100000) / 100, outlook_score: 70, outlook_label: "Strong",
});

const profile = (risk: string, title: string, median: number) => ({
  risk, title, description: `${title} description`, objective: "min_variance", converged: true,
  historical_return: 0.1, historical_volatility: 0.2, historical_sharpe: 0.5,
  allocations: [allocation("AAPL", 0.6), allocation("TCS", 0.4)],
  projection: projection(median),
});

const BODY = {
  amount: 100000, currency: "INR", horizon_years: 3, risk: "balanced", window: 504, observations: 504,
  synthetic_data: true,
  recommended: profile("balanced", "Balanced", 130000),
  profiles: [
    profile("conservative", "Conservative", 120000),
    profile("balanced", "Balanced", 130000),
    profile("aggressive", "Growth", 140000),
  ],
  ranking: [
    { rank: 1, asset_id: "AAPL", symbol: "AAPL", name: "Apple", asset_class: "EQUITY", rank_score: 80, outlook_score: 70,
      outlook_label: "Strong", annual_return: 0.2, annual_volatility: 0.25, sharpe: 0.9 },
  ],
  notes: ["Not financial advice."],
};

describe("PlanInvestment", () => {
  it("asks for an amount, then shows the split, projection and comparison", async () => {
    let query: URLSearchParams | undefined;
    mockApi(me, (url) => {
      if (!url.pathname.endsWith("/advisor/recommendation")) return undefined;
      query = url.searchParams;
      return { body: BODY };
    });
    renderApp(<PlanInvestment />);
    const amount = await screen.findByLabelText("Amount");
    await userEvent.clear(amount);
    await userEvent.type(amount, "250000");
    await userEvent.click(screen.getByRole("button", { name: "Get recommendation" }));

    expect(await screen.findByText("Best single pick right now")).toBeInTheDocument();
    expect(query?.get("amount")).toBe("250000");
    expect(query?.get("risk")).toBe("balanced");
    expect(query?.get("horizon_years")).toBe("3");
    expect(screen.getByText("Balanced description")).toBeInTheDocument();
    expect(screen.getByText("Not financial advice.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Growth" }));
    expect(screen.getByText("Growth description")).toBeInTheDocument();
  });

  it("shows the API's explanation when no recommendation can be made", async () => {
    mockApi(me, (url) =>
      url.pathname.endsWith("/advisor/recommendation")
        ? apiError(422, "not_enough_market_data", "At least 3 assets with enough history are needed")
        : undefined,
    );
    renderApp(<PlanInvestment />, { route: "/invest?mode=plan&amount=5000" });
    expect(await screen.findByRole("alert")).toHaveTextContent("At least 3 assets");
  });
});
