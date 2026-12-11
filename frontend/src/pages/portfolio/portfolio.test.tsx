import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { USER, apiError, mockApi, renderApp } from "../../test/utils";
import { OptimizePanel } from "./OptimizePanel";
import { BacktestPanel } from "./BacktestPanel";
import { PerformancePanel } from "./PerformancePanel";
import { PositionsPanel } from "./PositionsPanel";
import { SimulationPanel } from "./SimulationPanel";
import { StressPanel } from "./StressPanel";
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

const scenario = (name: string, custom: boolean, change_pct: number) => ({
  name, description: "d", custom, equity: -0.2, gold: 0, fx: 0, change_base: change_pct * 100000,
  change_pct, value_after_base: 100000 * (1 + change_pct), positions: [],
});

describe("StressPanel", () => {
  it("lists scenarios and posts a custom scenario as fractions", async () => {
    const bodies: unknown[] = [];
    mockApi(me, (url, init) => {
      if (!url.pathname.endsWith("/stress")) return undefined;
      const body = init.body ? JSON.parse(String(init.body)) : {};
      bodies.push(body);
      const mine = (body.scenarios ?? []).map((s: { name: string }) => scenario(s.name, true, -0.05));
      return {
        body: {
          portfolio_id: "p1", currency: "INR", total_value_base: 100000, window: 504, observations: 504,
          synthetic_data: true, notes: [],
          scenarios: [scenario("Equity sell-off", false, -0.2), ...mine],
          historical: [{ horizon_days: 1, worst_return: -0.04, change_base: -4000, start_date: "2024-03-01", end_date: "2024-03-01" }],
        },
      };
    });
    renderApp(<StressPanel portfolioId="p1" />);
    expect(await screen.findAllByText("Equity sell-off")).not.toHaveLength(0);
    expect(screen.getByText("Worst single day")).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText("Name"), "My shock");
    await userEvent.clear(screen.getByLabelText("Equities (%)"));
    await userEvent.type(screen.getByLabelText("Equities (%)"), "-12");
    await userEvent.click(screen.getByRole("button", { name: "Add scenario" }));

    expect(await screen.findByText("Yours")).toBeInTheDocument();
    const last = bodies[bodies.length - 1] as { scenarios: Array<Record<string, unknown>> };
    expect(last.scenarios[0]).toMatchObject({ name: "My shock", equity: -0.12, gold: 0, fx: 0 });
  });
});

describe("SimulationPanel", () => {
  it("requests the chosen horizon and re-runs with a new seed", async () => {
    const urls: URL[] = [];
    mockApi(me, (url) => {
      if (!url.pathname.endsWith("/simulation")) return undefined;
      urls.push(url);
      const bands = [0, 1, 2].map((day) => ({ day, p5: 90, p25: 95, p50: 100, p75: 105, p95: 110 }));
      return {
        body: {
          portfolio_id: "p1", currency: "INR", start_value_base: 100, horizon: Number(url.searchParams.get("horizon")),
          paths: 2000, method: "bootstrap", seed: Number(url.searchParams.get("seed")), window: 504, observations: 504,
          synthetic_data: true, expected_return: 0.05, probability_of_loss: 0.3, expected_shortfall_5pct: -0.2,
          terminal_value_base: { p5: 80, p50: 105, p95: 140 }, max_drawdown_median: -0.1, max_drawdown_p95: -0.3,
          bands, notes: [],
        },
      };
    });
    renderApp(<SimulationPanel portfolioId="p1" />);
    expect(await screen.findByText("Chance of ending lower")).toBeInTheDocument();
    expect(urls[0]?.searchParams.get("seed")).toBe("42");

    await userEvent.selectOptions(screen.getByLabelText("Look ahead"), "504");
    await vi.waitFor(() => expect(urls.some((u) => u.searchParams.get("horizon") === "504")).toBe(true));

    await userEvent.click(screen.getByRole("button", { name: "Run again with a new seed" }));
    await vi.waitFor(() => expect(urls.some((u) => u.searchParams.get("seed") !== "42")).toBe(true));
  });
});

describe("BacktestPanel", () => {
  it("compares strategies and passes the chosen settings", async () => {
    const urls: URL[] = [];
    const strat = (strategy: string, total_return: number) => ({
      strategy, total_return, annualized_return: 0.05, annualized_volatility: 0.1, sharpe_ratio: 0.5, max_drawdown: 0.12,
      average_turnover: 0.08, rebalances: 10, fallbacks: 0, final_weights: { A: 1 },
      curve: [{ date: "2024-01-02", value: 1 }, { date: "2024-06-03", value: 1 + total_return }],
    });
    mockApi(me, (url) => {
      if (!url.pathname.endsWith("/backtest")) return undefined;
      urls.push(url);
      return {
        body: {
          portfolio_id: "p1", currency: "INR", window: 756, lookback: 252, rebalance_every: 21, cost_bps: 10, max_weight: 1,
          start_date: "2024-01-02", end_date: "2024-06-03", synthetic_data: true, notes: ["Walk-forward."],
          strategies: [strat("equal_weight", 0.1), strat("min_variance", 0.06)],
        },
      };
    });
    renderApp(<BacktestPanel portfolioId="p1" />);
    expect(await screen.findByRole("rowheader", { name: "Equal weight" })).toBeInTheDocument();
    expect(screen.getByRole("rowheader", { name: "Minimum variance" })).toBeInTheDocument();
    expect(urls[0]?.searchParams.get("cost_bps")).toBe("10");

    await userEvent.selectOptions(screen.getByLabelText("Rebalance every"), "63");
    await vi.waitFor(() => expect(urls.some((u) => u.searchParams.get("rebalance_every") === "63")).toBe(true));
  });
});

describe("PerformancePanel", () => {
  it("shows value, money put in and time-weighted return", async () => {
    mockApi(me, (url) =>
      url.pathname.endsWith("/performance")
        ? {
            body: {
              portfolio_id: "p1", currency: "INR", start_date: "2024-01-02", end_date: "2024-12-31",
              current_value_base: 120000, net_invested_base: 100000, gain_base: 20000, twr_total: 0.18,
              twr_annualized: null, annualized_volatility: 0.12, max_drawdown: 0.07, synthetic_data: true,
              notes: ["Time-weighted return: ignores deposit timing."],
              curve: [
                { date: "2024-01-02", value_base: 100000, net_invested_base: 100000, twr_index: 1 },
                { date: "2024-12-31", value_base: 120000, net_invested_base: 100000, twr_index: 1.18 },
              ],
            },
          }
        : undefined,
    );
    renderApp(<PerformancePanel portfolioId="p1" />);
    expect(await screen.findByText("Time-weighted return")).toBeInTheDocument();
    expect(screen.getByText("18.0%")).toBeInTheDocument();
    expect(screen.getByTitle("Needs at least 60 days of history")).toBeInTheDocument();
  });
});
