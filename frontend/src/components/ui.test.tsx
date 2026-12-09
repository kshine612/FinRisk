import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ApiError } from "../api/client";
import { ErrorNotice, describeError } from "./ui";

describe("describeError", () => {
  it("explains missing history with the numbers", () => {
    const error = new ApiError(422, "insufficient_data", "x", { available: 80, required: 250 });
    expect(describeError(error)).toContain("80 daily returns available, 250 needed");
  });

  it("points validation errors at the field", () => {
    const error = new ApiError(422, "validation_error", "Request validation failed", [
      { location: ["body", "quantity"], message: "Input should be greater than 0", type: "x" },
    ]);
    expect(describeError(error)).toBe("quantity: Input should be greater than 0");
  });

  it("falls back to the server message and hides unknown errors", () => {
    expect(describeError(new ApiError(409, "portfolio_exists", "You already have a portfolio with this name"))).toBe(
      "You already have a portfolio with this name",
    );
    expect(describeError(new Error("stack trace here"))).toBe("Something went wrong.");
  });

  it("renders nothing without an error and an alert with one", () => {
    const { rerender } = render(<ErrorNotice error={null} />);
    expect(screen.queryByRole("alert")).toBeNull();
    rerender(<ErrorNotice error={new ApiError(404, "no_price_data", "x")} />);
    expect(screen.getByRole("alert")).toHaveTextContent("ingest");
  });
});
