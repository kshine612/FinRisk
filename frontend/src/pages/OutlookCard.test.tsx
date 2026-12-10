import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { USER, apiError, mockApi, renderApp } from "../test/utils";
import { OutlookCard } from "./OutlookCard";

const me = (url: URL) => (url.pathname.endsWith("/auth/me") ? { body: USER } : undefined);

describe("OutlookCard", () => {
  it("shows the score, label and every factor", async () => {
    mockApi(me, (url) =>
      url.pathname.endsWith("/outlook")
        ? {
            body: {
              asset_id: "a1", symbol: "AAPL", as_of: "2024-12-31", score: 63.4, label: "Positive", synthetic_data: true,
              notes: ["Not advice."],
              factors: [
                { name: "momentum", weight: 0.3, score: 70, value: 0.1, explanation: "+10.0% over the last 126 trading days" },
                { name: "trend", weight: 0.25, score: 100, value: 3, explanation: "3 of 3 trend signals are positive" },
              ],
            },
          }
        : undefined,
    );
    renderApp(<OutlookCard assetId="a1" />);
    expect(await screen.findByText("Positive")).toBeInTheDocument();
    expect(screen.getByLabelText("Outlook score")).toHaveTextContent("63");
    expect(screen.getByText("Momentum")).toBeInTheDocument();
    expect(screen.getByText("30%")).toBeInTheDocument();
    expect(screen.getByText("Not advice.")).toBeInTheDocument();
  });

  it("explains when there is too little history", async () => {
    mockApi(me, (url) =>
      url.pathname.endsWith("/outlook") ? apiError(422, "insufficient_data", "Not enough history: 99 daily returns, 250 needed") : undefined,
    );
    renderApp(<OutlookCard assetId="a1" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Not enough history");
  });
});
