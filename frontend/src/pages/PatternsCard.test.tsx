import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { USER, mockApi, renderApp } from "../test/utils";
import { PatternsCard } from "./PatternsCard";

const me = (url: URL) => (url.pathname.endsWith("/auth/me") ? { body: USER } : undefined);

describe("PatternsCard", () => {
  it("lists patterns and re-queries for another window", async () => {
    const days: string[] = [];
    mockApi(me, (url) => {
      if (!url.pathname.endsWith("/patterns")) return undefined;
      days.push(url.searchParams.get("days") ?? "");
      return {
        body: {
          asset_id: "a1", symbol: "AAPL", as_of: "2024-12-31", days: 90, counts: { golden_cross: 1 }, synthetic_data: true,
          notes: ["Not a forecast."],
          patterns: [
            { date: "2024-12-20", pattern: "golden_cross", label: "Golden cross", kind: "trend", direction: "bullish", description: "50-day over 200-day.", close: 190 },
          ],
        },
      };
    });
    renderApp(<PatternsCard assetId="a1" />);
    expect(await screen.findByRole("rowheader", { name: "Golden cross" })).toBeInTheDocument();
    expect(screen.getByText("bullish")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Look back"), "250");
    await vi.waitFor(() => expect(days).toContain("250"));
  });
});
