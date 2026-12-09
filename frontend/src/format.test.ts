import { describe, expect, it } from "vitest";

import { formatDate, formatMoney, formatNumber, formatPercent, trimDecimal } from "./format";

describe("formatting", () => {
  it("formats fractions as percentages and shows a dash for missing values", () => {
    expect(formatPercent(0.1234)).toBe("12.34%");
    expect(formatPercent(0.1234, 0)).toBe("12%");
    expect(formatPercent(null)).toBe("—");
    expect(formatPercent(Number.NaN)).toBe("—");
  });

  it("formats numbers with fixed digits", () => {
    expect(formatNumber(1234.5)).toBe("1,234.50");
    expect(formatNumber(undefined)).toBe("—");
  });

  it("formats money in the right currency and survives bad codes", () => {
    expect(formatMoney(1234.5, "USD")).toBe("$1,234.50");
    expect(formatMoney("1234567.5", "INR")).toContain("12,34,567.50");
    expect(formatMoney(null, "USD")).toBe("—");
    expect(formatMoney(5, "NOPE!")).toBe("5.00 NOPE!");
  });

  it("trims trailing zeros without touching the digits that matter", () => {
    expect(trimDecimal("10.00000000")).toBe("10");
    expect(trimDecimal("0.15000")).toBe("0.15");
    expect(trimDecimal("100")).toBe("100");
    expect(trimDecimal("100.5")).toBe("100.5");
  });

  it("formats ISO dates without time zone shifts", () => {
    expect(formatDate("2024-03-01")).toBe("1 Mar 2024");
    expect(formatDate(null)).toBe("—");
  });
});
