import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { USER, mockApi, renderApp } from "../test/utils";
import { ForecastCard } from "./ForecastCard";

const me = (url: URL) => (url.pathname.endsWith("/auth/me") ? { body: USER } : undefined);

describe("ForecastCard", () => {
  it("shows the range, past accuracy and re-queries on change", async () => {
    const queries: string[] = [];
    mockApi(me, (url) => {
      if (!url.pathname.endsWith("/forecast")) return undefined;
      queries.push(`${url.searchParams.get("horizon")}/${url.searchParams.get("drift")}`);
      const cone = [1, 21].map((day) => ({ day, p5: 90 - day / 10, p25: 95, p50: 100, p75: 105, p95: 110 + day / 10 }));
      return {
        body: {
          asset_id: "a1", symbol: "AAPL", currency: "USD", as_of: "2024-12-31", last_price: 100, horizon: 21, drift: "zero",
          daily_volatility: 0.01, annualized_volatility: 0.16, historical_annualized_volatility: 0.15, cone,
          calibration: { forecasts: 120, coverage_90: 0.88, coverage_50: 0.5, median_abs_error: 0.04 },
          synthetic_data: true, notes: ["A range, not a prediction."],
        },
      };
    });
    renderApp(<ForecastCard assetId="a1" />);
    expect(await screen.findByText("Past accuracy of the 90% range")).toBeInTheDocument();
    expect(screen.getByText("88%")).toBeInTheDocument();
    expect(screen.getByText("A range, not a prediction.")).toBeInTheDocument();
    expect(queries[0]).toBe("21/zero");

    await userEvent.selectOptions(screen.getByLabelText("Assumed drift"), "historical");
    await vi.waitFor(() => expect(queries).toContain("21/historical"));
  });
});
