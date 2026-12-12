import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { formatDuration } from "../format";
import { USER, mockApi, renderApp } from "../test/utils";
import { JobsPage } from "./JobsPage";

const ADMIN = { ...USER, is_admin: true };
const me = (url: URL) => (url.pathname.endsWith("/auth/me") ? { body: ADMIN } : undefined);

const run = (id: string, status: string, extra: object = {}) => ({
  id, name: "daily_ingestion", status, attempt: 1, started_at: "2026-12-10T22:00:00Z",
  finished_at: "2026-12-10T22:01:05Z", result: null, error: null, ...extra,
});

describe("JobsPage", () => {
  it("lists runs with status, duration and details", async () => {
    mockApi(me, (url) =>
      url.pathname.endsWith("/jobs")
        ? {
            body: [
              run("1", "succeeded", { result: { rows_written: 120, failures: {} } }),
              run("2", "failed", { error: "RuntimeError: boom", attempt: 2 }),
            ],
          }
        : undefined,
    );
    renderApp(<JobsPage />);
    expect(await screen.findByText("succeeded")).toBeInTheDocument();
    expect(screen.getByText("failed")).toBeInTheDocument();
    expect(screen.getByText("rows written: 120")).toBeInTheDocument();
    expect(screen.getByText("RuntimeError: boom")).toBeInTheDocument();
    expect(screen.getAllByText("1 min 5 s")).toHaveLength(2);
  });

  it("filters by job name and explains an empty history", async () => {
    const names: string[] = [];
    mockApi(me, (url) => {
      if (!url.pathname.endsWith("/jobs")) return undefined;
      names.push(url.searchParams.get("name") ?? "");
      return { body: [] };
    });
    renderApp(<JobsPage />);
    expect(await screen.findByText(/No runs yet/)).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Job"), "daily_ingestion");
    await vi.waitFor(() => expect(names).toContain("daily_ingestion"));
  });

  it("tells other users that the page is for administrators", async () => {
    mockApi((url) => (url.pathname.endsWith("/auth/me") ? { body: USER } : undefined));
    renderApp(<JobsPage />);
    expect(await screen.findByText("Administrators only")).toBeInTheDocument();
  });

  it("formats durations", () => {
    expect(formatDuration("2026-01-01T00:00:00Z", "2026-01-01T00:00:42Z")).toBe("42 s");
    expect(formatDuration("2026-01-01T00:00:00Z", "2026-01-01T01:05:00Z")).toBe("1 h 5 min");
    expect(formatDuration("2026-01-01T00:00:00Z", null)).toBe("—");
  });
});
