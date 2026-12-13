import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { USER, mockApi, renderApp } from "../test/utils";
import { InvestPage } from "./InvestPage";

const me = (url: URL) => (url.pathname.endsWith("/auth/me") ? { body: USER } : undefined);
const ASSETS = [
  { id: "a1", symbol: "AAPL", name: "Apple", asset_class: "EQUITY", instrument_type: "STOCK", exchange: "NASDAQ", country: "US", currency: "USD", price_unit: "share", timezone: "UTC", is_active: true },
  { id: "a2", symbol: "TCS", name: "Tata Consultancy", asset_class: "EQUITY", instrument_type: "STOCK", exchange: "NSE", country: "IN", currency: "INR", price_unit: "share", timezone: "UTC", is_active: true },
];
const ASSESSMENT = {
  capital: 100000, currency: "INR", horizon_years: 3, risk: "balanced", max_loss_accepted: 0.2,
  verdict: "viable", headline: "Invest about INR 60,000.", invest_amount: 60000, keep_amount: 40000,
  invested_share: 0.6, worst_case_loss_total: 0.2, synthetic_data: true, observations: 504,
  assets: [
    { asset_id: "a1", symbol: "AAPL", name: "Apple", asset_class: "EQUITY", verdict: "viable", reasons: ["Outlook score 80/100 is positive."],
      outlook_score: 80, outlook_label: "Strong", annual_return: 0.2, annual_volatility: 0.25, sharpe: 0.8, weight: 1, amount: 60000, price: 100, units: 600 },
    { asset_id: "a2", symbol: "TCS", name: "Tata Consultancy", asset_class: "EQUITY", verdict: "avoid", reasons: ["It lost money for its risk."],
      outlook_score: 30, outlook_label: "Weak", annual_return: -0.1, annual_volatility: 0.25, sharpe: -0.4, weight: 0, amount: 0, price: 100, units: 0 },
  ],
  projection: {
    horizon_days: 756, paths: 500, expected_return: 0.3, probability_of_loss: 0.1, expected_shortfall_5pct: 0.1, max_drawdown_median: 0.1,
    terminal_value: { p5: 50000, p25: 60000, p50: 75000, p75: 90000, p95: 110000 },
    bands: [{ day: 0, p5: 60000, p25: 60000, p50: 60000, p75: 60000, p95: 60000 }, { day: 756, p5: 50000, p25: 60000, p50: 75000, p75: 90000, p95: 110000 }],
  },
  notes: ["Not financial advice."],
};

function app() {
  return (
    <Routes>
      <Route path="/invest" element={<InvestPage />} />
    </Routes>
  );
}

describe("Invest chooser", () => {
  it("offers the two options", async () => {
    mockApi(me);
    renderApp(app(), { route: "/invest" });
    expect(await screen.findByRole("heading", { name: "Test or invest your money" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Test my idea/ })).toHaveAttribute("href", "/invest?mode=test");
    expect(screen.getByRole("link", { name: /Plan my investment/ })).toHaveAttribute("href", "/invest?mode=plan");
  });

  it("tests chosen assets and explains the verdict for each", async () => {
    let query: URLSearchParams | undefined;
    mockApi(me, (url) => {
      if (url.pathname.endsWith("/assets")) return { body: ASSETS };
      if (url.pathname.endsWith("/advisor/assessment")) {
        query = url.searchParams;
        return { body: ASSESSMENT };
      }
      return undefined;
    });
    renderApp(app(), { route: "/invest?mode=test" });
    const button = await screen.findByRole("button", { name: "Is it viable?" });
    expect(button).toBeDisabled(); // nothing chosen yet
    await userEvent.click(await screen.findByRole("checkbox", { name: /AAPL/ }));
    await userEvent.click(screen.getByRole("checkbox", { name: /TCS/ }));
    await userEvent.click(button);

    expect(await screen.findByText(/Invest about INR 60,000/)).toBeInTheDocument();
    expect(query?.getAll("asset_ids")).toEqual(["a1", "a2"]);
    expect(query?.get("capital")).toBe("100000");
    expect(screen.getByText("Outlook score 80/100 is positive.")).toBeInTheDocument();
    expect(screen.getByText("It lost money for its risk.")).toBeInTheDocument();
    expect(screen.getByText("Not recommended")).toBeInTheDocument();
    expect(screen.getByText("Not financial advice.")).toBeInTheDocument();
  });
});
