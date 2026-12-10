import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { USER, apiError, mockApi, renderApp } from "../../test/utils";
import { OptimizePanel } from "./OptimizePanel";
import { PositionsPanel } from "./PositionsPanel";
import { TransactionsPanel } from "./TransactionsPanel";

const ASSETS = [
  { id: "a1", symbol: "RELIANCE", name: "Reliance", asset_class: "EQUITY", exchange: "NSE", currency: "INR", price_unit: "SHARE" },
  { id: "a2", symbol: "AAPL", name: "Apple", asset_class: "EQUITY", exchange: "NASDAQ", currency: "USD", price_unit: "SHARE" },
];
const me = (url: URL) => (url.pathname.endsWith("/auth/me") ? { body: USER } : undefined);
const assets = (url: URL) => (url.pathname.endsWith("/assets") ? { body: ASSETS } : undefined);

describe("TransactionsPanel", () => {
  it("submits decimals as strings and shows the ledger", async () => {
    const ledger: unknown[] = [];
    const { calls } = mockApi(me, assets, (url, init) => {
      if (!url.pathname.endsWith("/transactions")) return undefined;
      if (init.method === "POST") {
        ledger.push({ id: "t1", ...JSON.parse(String(init.body)) });
        return { status: 201, body: ledger[0] };
      }
      return { body: ledger };
    });
    renderApp(<TransactionsPanel portfolioId="p1" />);

    await screen.findByRole("option", { name: /AAPL/ });
    await userEvent.selectOptions(screen.getByLabelText("Asset"), "a2");
    await userEvent.type(screen.getByLabelText("Quantity"), "1.50");
    await userEvent.type(screen.getByLabelText(/^Price/), "190.25");
    await userEvent.click(screen.getByRole("button", { name: "Add transaction" }));

    const table = await screen.findByRole("table");
    expect(within(table).getByText("AAPL")).toBeInTheDocument();
    expect(within(table).getByText("1.5")).toBeInTheDocument();
    const post = calls.find((c) => c.init.method === "POST");
    expect(JSON.parse(String(post?.init.body))).toMatchObject({
      asset_id: "a2", side: "BUY", quantity: "1.50", price: "190.25", fees: "0",
    });
    expect(screen.getByLabelText("Quantity")).toHaveValue("");
  });

  it("explains a rejected oversell", async () => {
    mockApi(me, assets, (url, init) => {
      if (!url.pathname.endsWith("/transactions")) return undefined;
      return init.method === "POST"
        ? apiError(422, "insufficient_position", "Selling 6 but only 5 held on 2024-02-01")
        : { body: [] };
    });
    renderApp(<TransactionsPanel portfolioId="p1" />);
    await screen.findByRole("option", { name: /RELIANCE/ });
    await userEvent.selectOptions(screen.getByLabelText("Asset"), "a1");
    await userEvent.selectOptions(screen.getByLabelText("Side"), "SELL");
    await userEvent.type(screen.getByLabelText("Quantity"), "6");
    await userEvent.type(screen.getByLabelText(/^Price/), "10");
    await userEvent.click(screen.getByRole("button", { name: "Add transaction" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("only 5 held");
  });
});

describe("PositionsPanel", () => {
  it("shows values, P&L colouring and the demo-data badge", async () => {
    mockApi(me, (url) =>
      url.pathname.endsWith("/positions")
        ? {
            body: {
              portfolio_id: "p1", base_currency: "INR", total_market_value_base: 200000, notes: ["Average cost method."],
              total_cost_basis_base: 190000, total_unrealized_pnl_base: 10000, total_realized_pnl_base: -120,
              positions: [
                {
                  asset_id: "a1", symbol: "RELIANCE", currency: "INR", quantity: "10.00000000", average_cost: "2500.000000",
                  cost_basis: "25000.000000", realized_pnl: "-120.000000", last_price: 2600, last_price_date: "2024-12-31",
                  market_value: 26000, unrealized_pnl: 1000, market_value_base: 26000, cost_basis_base: 25000,
                  unrealized_pnl_base: 1000, realized_pnl_base: -120, weight: 1, synthetic_data: true,
                },
              ],
            },
          }
        : undefined,
    );
    renderApp(<PositionsPanel portfolioId="p1" />);
    expect(await screen.findByText("RELIANCE")).toBeInTheDocument();
    expect(screen.getByText("Demo data")).toBeInTheDocument();
    expect(screen.getByText("100.0%")).toBeInTheDocument();
    const row = screen.getByRole("row", { name: /RELIANCE/ });
    expect(within(row).getByText("10")).toBeInTheDocument(); // trailing zeros trimmed
    expect(within(row).getByText("4.0%")).toBeInTheDocument(); // return on cost: 1,000 / 25,000
    expect(row.querySelector(".pos")).not.toBeNull();
    expect(screen.getByText(/Realized P&L/).parentElement?.querySelector(".neg")).not.toBeNull();
  });

  it("guides the user when there is nothing yet", async () => {
    mockApi(me, (url) =>
      url.pathname.endsWith("/positions")
        ? { body: { portfolio_id: "p1", base_currency: "INR", total_market_value_base: 0, positions: [], notes: [], total_cost_basis_base: 0, total_unrealized_pnl_base: 0, total_realized_pnl_base: 0 } }
        : undefined,
    );
    renderApp(<PositionsPanel portfolioId="p1" />);
    expect(await screen.findByText(/No open positions/)).toBeInTheDocument();
  });
});

describe("OptimizePanel", () => {
  const result = {
    portfolio_id: "p1", objective: "min_variance", currency: "INR", window: 252, observations: 252, max_weight: 0.6,
    risk_free_rate: 0, converged: true, synthetic_data: true, notes: [],
    allocations: [
      { asset_id: "a1", symbol: "RELIANCE", current_weight: 0.7, target_weight: 0.4 },
      { asset_id: "a2", symbol: "AAPL", current_weight: 0.3, target_weight: 0.6 },
    ],
    current: { annualized_return: 0.1, annualized_volatility: 0.2, sharpe_ratio: 0.5 },
    target: { annualized_return: 0.09, annualized_volatility: 0.15, sharpe_ratio: 0.6 },
  };

  it("asks for the chosen objective and cap, and warns the result is in-sample", async () => {
    const { calls } = mockApi(me, (url) => (url.pathname.endsWith("/optimization") ? { body: result } : undefined));
    renderApp(<OptimizePanel portfolioId="p1" />);
    expect(await screen.findByText(/measured on the same history/)).toBeInTheDocument();
    expect(screen.getByRole("row", { name: /Suggested/ })).toHaveTextContent("15.00%");

    await userEvent.selectOptions(screen.getByLabelText("Objective"), "risk_parity");
    await screen.findByText(/Spreads risk/);
    const last = calls.filter((c) => c.url.pathname.endsWith("/optimization")).at(-1);
    expect(last?.url.searchParams.get("objective")).toBe("risk_parity");
    expect(last?.url.searchParams.get("max_weight")).toBe("0.6");
  });

  it("shows why optimization is not possible", async () => {
    mockApi(me, (url) =>
      url.pathname.endsWith("/optimization") ? apiError(422, "not_enough_assets", "Optimization needs at least two open positions") : undefined,
    );
    renderApp(<OptimizePanel portfolioId="p1" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("at least two open positions");
  });
});
