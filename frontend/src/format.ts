const DASH = "—";

export function formatPercent(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return DASH;
  return `${(value * 100).toFixed(digits)}%`;
}

export function formatNumber(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return DASH;
  return value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function formatMoney(value: number | string | null | undefined, currency: string): string {
  if (value === null || value === undefined || value === "") return DASH;
  const amount = typeof value === "string" ? Number(value) : value;
  if (Number.isNaN(amount)) return DASH;
  try {
    return new Intl.NumberFormat(currency === "INR" ? "en-IN" : "en-US", {
      style: "currency",
      currency,
      maximumFractionDigits: 2,
    }).format(amount);
  } catch {
    return `${formatNumber(amount)} ${currency}`; // not a valid ISO currency code
  }
}

/** "10.00000000" -> "10", "0.1500" -> "0.15". Keeps the exact digits, only trims zeros. */
export function trimDecimal(value: string): string {
  if (!value.includes(".")) return value;
  return value.replace(/0+$/, "").replace(/\.$/, "");
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return DASH;
  const [year, month, day] = iso.split("-");
  if (!year || !month || !day) return iso;
  const names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return `${Number(day)} ${names[Number(month) - 1] ?? month} ${year}`;
}

export function todayIso(): string {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

export const OBJECTIVE_LABELS = {
  min_variance: "Minimum variance",
  max_sharpe: "Maximum Sharpe",
  risk_parity: "Risk parity",
} as const;

/** "11 Dec 2026, 16:45" in the viewer's time zone. */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return DASH;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const pad = (n: number) => String(n).padStart(2, "0");
  const day = formatDate(`${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`);
  return `${day}, ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

/** Elapsed time between two ISO timestamps, such as "42 s" or "3 min 5 s". */
export function formatDuration(startIso: string, endIso: string | null | undefined): string {
  if (!endIso) return DASH;
  const seconds = Math.max(0, Math.round((new Date(endIso).getTime() - new Date(startIso).getTime()) / 1000));
  if (seconds < 60) return `${seconds} s`;
  const minutes = Math.floor(seconds / 60);
  return minutes < 60 ? `${minutes} min ${seconds % 60} s` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}
