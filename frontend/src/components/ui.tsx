import type { ReactNode } from "react";

import { ApiError } from "../api/client";

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <p className="muted" role="status">
      {label}…
    </p>
  );
}

export function SyntheticBadge({ show = true }: { show?: boolean }) {
  if (!show) return null;
  return (
    <span className="badge warn" title="Prices come from a generated demo source, not a real market">
      Demo data
    </span>
  );
}

const HINTS: Record<string, string> = {
  no_price_data: "No prices are stored for this asset yet. Run the ingest command on the backend.",
  fx_rates_unavailable: "Exchange rates for this currency pair are not stored, so values cannot be converted.",
  empty_portfolio: "Add a buy transaction first; there are no open positions yet.",
  not_enough_assets: "Optimization compares allocations, so it needs at least two open positions.",
  network_error: "The API server is not reachable.",
};

export function describeError(error: unknown): string {
  if (!(error instanceof ApiError)) return "Something went wrong.";
  const details = error.details as { available?: number; required?: number } | null;
  if (error.code === "insufficient_data" && details?.required !== undefined) {
    return `Not enough history: ${details.available ?? 0} daily returns available, ${details.required} needed. Try a shorter window.`;
  }
  if (error.code === "validation_error" && Array.isArray(error.details)) {
    const first = error.details[0] as { location?: unknown[]; message?: string } | undefined;
    const field = first?.location?.slice(-1)[0];
    if (first?.message) return field ? `${String(field)}: ${first.message}` : first.message;
  }
  return HINTS[error.code] ?? error.message;
}

export function ErrorNotice({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <div className="notice error" role="alert">
      {describeError(error)}
    </div>
  );
}

export function Card({
  title,
  action,
  children,
}: {
  title?: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="card">
      {(title || action) && (
        <div className="card-head">
          {title && <h2>{title}</h2>}
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

export function Metric({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="metric" title={hint}>
      <span className="metric-label">{label}</span>
      <span className="metric-value">{value}</span>
    </div>
  );
}

export function Notes({ notes }: { notes: string[] }) {
  if (notes.length === 0) return null;
  return (
    <ul className="notes">
      {notes.map((note) => (
        <li key={note}>{note}</li>
      ))}
    </ul>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="empty">{children}</p>;
}
